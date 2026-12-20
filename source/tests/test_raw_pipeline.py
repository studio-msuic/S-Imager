import hashlib
import os

import pytest

from simager.engine import reader
from simager.engine.formats.raw import RawWriter
from simager.engine.pipeline import Pipeline, PipelineConfig


def _run(src, writer, **cfg):
    writer.open()
    p = Pipeline(src, writer, PipelineConfig(**cfg))
    res = p.run()
    if res.completed:
        writer.finalize(res.hashes, src.errors)
        writer.commit()
    else:
        writer.abort()
    src.close()
    return res


def _concat_md5(paths):
    h = hashlib.md5()
    for p in paths:
        with open(p, "rb") as f:
            while b := f.read(1 << 20):
                h.update(b)
    return h.hexdigest()


@pytest.mark.parametrize("size", [48 << 20, (48 << 20) + 512 * 7])
@pytest.mark.parametrize("qd,block", [(1, 1 << 20), (8, 4 << 20)])
def test_raw_copy_identical(image_file, tmp_path, size, qd, block):
    img = image_file(size)
    src = reader.open_image_files([img["path"]])
    w = RawWriter(str(tmp_path / "out" / "ev"))
    res = _run(src, w, block_size=block, queue_depth=qd, buffer_mb=16)
    assert res.completed and res.status == "COMPLETE"
    assert res.hashes["md5"] == img["md5"] and res.hashes["sha256"] == img["sha256"]
    out = str(tmp_path / "out" / "ev.dd")
    assert os.path.getsize(out) == size
    assert _concat_md5([out]) == img["md5"]
    assert not os.path.exists(out + ".partial")


def test_raw_segmented_and_multisegment_source(image_file, tmp_path):
    img = image_file(40 << 20)
    w = RawWriter(str(tmp_path / "seg" / "ev"), segment_size=7 << 20)
    res = _run(reader.open_image_files([img["path"]]), w, block_size=2 << 20, buffer_mb=8)
    segs = w.outputs.final_paths
    assert len(segs) == 6 and segs[0].endswith(".001")
    assert _concat_md5(segs) == img["md5"]
    # read the segmented image back as a source (.001 ... .006)
    names = reader.default_image_segments(segs[0])
    assert names == segs
    w2 = RawWriter(str(tmp_path / "again" / "ev"))
    res2 = _run(reader.open_image_files(names), w2, block_size=4 << 20, buffer_mb=16)
    assert res2.hashes["md5"] == img["md5"]


def test_output_never_overwrites(image_file, tmp_path):
    img = image_file(1 << 20)
    os.makedirs(tmp_path / "o")
    (tmp_path / "o" / "ev.dd").write_bytes(b"existing")
    w = RawWriter(str(tmp_path / "o" / "ev"))
    with pytest.raises(FileExistsError):
        w.open()
    assert (tmp_path / "o" / "ev.dd").read_bytes() == b"existing"


def test_a_buffer_is_not_reused_while_it_is_compressed(image_file, tmp_path):
    import threading
    import time
    img = image_file(16 << 20)
    src = reader.open_image_files([img["path"]])
    busy, early, lock = set(), [], threading.Lock()

    class SlowWriter:
        def prepare(self, blk):
            with lock:
                busy.add(blk.buf.addr)
            time.sleep(0.3)
            with lock:
                busy.discard(blk.buf.addr)
            return b""

        def write(self, blk, payload):
            raise OSError(28, "disk full")

    p = Pipeline(src, SlowWriter(), PipelineConfig(block_size=1 << 20, workers=4, queue_depth=4, buffer_mb=8,
                                                   hashes=("md5",)))
    put = p.pool.put

    def watched(buf, *a, **k):
        with lock:
            if buf.addr in busy:
                early.append(buf.addr)
        return put(buf, *a, **k)
    p.pool.put = watched
    res = p.run()
    src.close()
    assert res.status == "INCOMPLETE" and "disk full" in res.message
    assert early == []


def test_settle_cancels_a_pending_task_and_waits_for_a_running_one():
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor
    from simager.engine.pipeline import settle
    gate = threading.Event()
    with ThreadPoolExecutor(max_workers=1) as ex:
        running = ex.submit(lambda: (gate.wait(5), time.sleep(0.2)))
        pending = ex.submit(lambda: 1)
        time.sleep(0.05)
        settle(pending)
        assert pending.cancelled()
        gate.set()
        settle(running)
        assert running.done() and not running.cancelled()
