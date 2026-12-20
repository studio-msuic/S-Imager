"""Read errors, source disconnect, destination failures, cancellation (chapter 16 / 20.2)."""
import hashlib
import os
import threading

import pytest

from simager.engine import reader
from simager.engine.formats.raw import RawWriter
from simager.engine.pipeline import Pipeline, PipelineConfig


class FaultySource(reader.Source):
    """Real file source whose reads fail inside given byte ranges."""

    def __init__(self, base: reader.Source, bad=(), disconnect_at=None, err=23):
        super().__init__(base.info, base.handles, retries=1)
        self.bad = list(bad)
        self.disconnect_at = disconnect_at
        self.err = err

    def _hit(self, off, n):
        if self.disconnect_at is not None and off <= self.disconnect_at < off + n:
            return 1167
        for b0, b1 in self.bad:
            if off < b1 and b0 < off + n:
                return self.err
        return 0

    def _start(self, slot, h, foff, addr, n):
        e = self._hit(foff, n)
        return e or super()._start(slot, h, foff, addr, n)

    def read_sync(self, offset, addr, length, slot):
        e = self._hit(offset, length)
        return e or super().read_sync(offset, addr, length, slot)


def run(src, writer, **cfg):
    writer.open()
    res = Pipeline(src, writer, PipelineConfig(**cfg)).run()
    if res.completed:
        writer.finalize(res.hashes, src.errors)
        writer.commit()
    else:
        writer.abort()
    src.close()
    return res


def test_read_errors_zero_filled_and_recorded(tmp_path):
    data = os.urandom(16 << 20)
    img = {"path": str(tmp_path / "src.raw"), "md5": hashlib.md5(data).hexdigest()}
    open(img["path"], "wb").write(data)
    bad = [(5 * 512 + (3 << 20), 9 * 512 + (3 << 20)), ((10 << 20), (10 << 20) + 512)]
    src = FaultySource(reader.open_image_files([img["path"]]), bad=bad)
    w = RawWriter(str(tmp_path / "ev"))
    res = run(src, w, block_size=1 << 20, buffer_mb=8)
    assert res.completed and res.status == "COMPLETE_WITH_ERRORS"
    assert [(e.offset, e.sectors) for e in src.errors] == [(bad[0][0], 4), (bad[1][0], 1)]
    assert all(e.error_code == 23 and "ゼロ埋め" in e.result for e in src.errors)
    # the image must hold zeros exactly in the bad ranges and original data elsewhere
    orig = open(img["path"], "rb").read()
    got = open(str(tmp_path / "ev.dd"), "rb").read()
    expect = bytearray(orig)
    for b0, b1 in bad:
        expect[b0:b1] = bytes(b1 - b0)
    assert got == bytes(expect)
    # acquisition hash is of the acquired (zero-filled) stream, never claimed as the original's
    assert res.hashes["md5"] == hashlib.md5(expect).hexdigest() != img["md5"]


def test_source_disconnect_aborts_without_zero_fill(image_file, tmp_path):
    img = image_file(16 << 20)
    src = FaultySource(reader.open_image_files([img["path"]]), disconnect_at=9 << 20)
    w = RawWriter(str(tmp_path / "ev"))
    res = run(src, w, block_size=1 << 20, buffer_mb=8)
    assert not res.completed and res.status == "INCOMPLETE"
    assert "切断" in res.message
    assert not os.path.exists(tmp_path / "ev.dd")          # never presented as finished
    assert os.path.exists(str(tmp_path / "ev.dd") + ".partial")
    assert res.hashes == {}
    assert res.acquired_ranges and res.acquired_ranges[0][1] <= 9 << 20


class FullDiskWriter(RawWriter):
    def __init__(self, *a, limit, **kw):
        super().__init__(*a, **kw)
        self.limit, self.n = limit, 0

    def write(self, block, payload):
        if self.n + block.length > self.limit:
            raise OSError(28, "No space left on device (simulated ERROR_DISK_FULL)")
        self.n += block.length
        return super().write(block, payload)


def test_destination_full_aborts(image_file, tmp_path):
    img = image_file(16 << 20)
    w = FullDiskWriter(str(tmp_path / "ev"), limit=6 << 20)
    res = run(reader.open_image_files([img["path"]]), w, block_size=1 << 20, buffer_mb=8)
    assert res.status == "INCOMPLETE" and "space" in res.message
    assert not os.path.exists(tmp_path / "ev.dd")


def test_destination_disconnect_aborts(image_file, tmp_path):
    img = image_file(8 << 20)
    w = RawWriter(str(tmp_path / "ev"))
    orig = w.write

    def gone(block, payload):
        if block.offset >= 3 << 20:
            raise OSError(64, "The specified network name is no longer available (simulated)")
        return orig(block, payload)
    w.write = gone
    res = run(reader.open_image_files([img["path"]]), w, block_size=1 << 20, buffer_mb=8)
    assert res.status == "INCOMPLETE"


def test_cancel_midway(image_file, tmp_path):
    img = image_file(32 << 20)
    cancel = threading.Event()
    w = RawWriter(str(tmp_path / "ev"))
    orig = w.write

    def slow(block, payload):
        if block.offset >= 4 << 20:
            cancel.set()
        return orig(block, payload)
    w.write = slow
    w.open()
    src = reader.open_image_files([img["path"]])
    res = Pipeline(src, w, PipelineConfig(block_size=1 << 20, buffer_mb=8), cancel=cancel).run()
    w.abort()
    src.close()
    assert res.status == "CANCELLED" and not res.completed


def test_buffer_pool_bounds_memory(image_file, tmp_path):
    img = image_file(24 << 20)
    w = RawWriter(str(tmp_path / "ev"))
    seen = []
    orig = w.write

    def slow(block, payload):
        import time
        time.sleep(0.01)
        return orig(block, payload)
    w.write = slow
    w.open()
    src = reader.open_image_files([img["path"]])
    p = Pipeline(src, w, PipelineConfig(block_size=1 << 20, queue_depth=4, buffer_mb=6),
                 progress=lambda s: seen.append(s["buffers_in_use"]))
    res = p.run()
    src.close()
    assert res.completed
    assert p.n_bufs == 6 and max(seen) <= 6


def test_unknown_error_with_missing_medium_is_disconnect_not_zero_fill(image_file, tmp_path):
    img = image_file(8 << 20)
    src = FaultySource(reader.open_image_files([img["path"]]), bad=[(3 << 20, (3 << 20) + 4096)], err=1234)

    def gone():
        raise OSError(1167, "device not connected")
    src.presence_check = gone
    w = RawWriter(str(tmp_path / "ev"))
    res = run(src, w, block_size=1 << 20, buffer_mb=8)
    assert res.status == "INCOMPLETE" and "切断" in res.message
    assert src.errors == []
