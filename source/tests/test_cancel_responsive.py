"""Point 3: an abort must reach the in-flight read, not wait for it to return.

A read that is stuck on failing media used to block until the driver gave up,
because the completion was awaited with ``GetOverlappedResult(bWait=True)``.
The reader now polls the slot's event and, on cancel, issues ``CancelIoEx`` and
drains the aborted request.  An aborted read is never zero-filled and never
counted as a successful acquisition.
"""
import os
import threading
import time

from simager.engine import reader
from simager.engine.formats.raw import RawWriter
from simager.engine.pipeline import Pipeline, PipelineConfig
from simager.winapi import kernel as k


def _bare_source():
    info = reader.SourceInfo("x", 1 << 20, 512, "image", [reader.Extent(1, 0, 1 << 20, "x")])
    return reader.Source(info, [1])


def test_await_is_interruptible_and_cancels_io(monkeypatch):
    """``_await`` keeps polling a stuck read and cancels it the moment abort is set."""
    src = _bare_source()
    src.cancel = threading.Event()
    seen = {"cancel": 0}

    # Simulate a read that never completes: the event stays unsignalled.
    monkeypatch.setattr(k, "WaitForSingleObject", lambda ev, ms: k.WAIT_TIMEOUT)

    def cancel_io(h, ov):
        seen["cancel"] += 1
        return 1
    monkeypatch.setattr(k, "CancelIoEx", cancel_io)
    monkeypatch.setattr(k, "GetOverlappedResult", lambda h, ov, got, wait: 1)

    out = {}

    def run():
        slot = reader._Slot()
        try:
            out["res"] = src._await(slot, 123)
        finally:
            k.close(slot.event)
    t = threading.Thread(target=run)
    t.start()
    time.sleep(0.4)
    assert "res" not in out                      # still waiting: not blocked on one syscall, and not spinning off
    assert seen["cancel"] == 0                    # nothing cancelled while the user has not asked
    src.cancel.set()
    t.join(2)
    assert not t.is_alive()
    assert out["res"][0] == k.ERROR_OPERATION_ABORTED
    assert seen["cancel"] == 1                     # exactly the in-flight request was cancelled


class _StuckUntilCancel(reader.Source):
    """A real file source whose completions only return once abort is requested."""

    def __init__(self, base):
        super().__init__(base.info, base.handles, retries=1)

    def _await(self, slot, h):
        while self.cancel is None or not self.cancel.is_set():
            time.sleep(0.005)
        slot.pending = False
        return k.ERROR_OPERATION_ABORTED, 0


class _CancelDuringIsolate(reader.Source):
    """A block fails; the abort arrives while its sectors are being re-read one by one."""

    def __init__(self, base, bad, cancel):
        super().__init__(base.info, base.handles, retries=1)
        self.bad, self.abort = bad, cancel

    def _hit(self, off, n):
        return off < self.bad[1] and self.bad[0] < off + n

    def _start(self, slot, h, foff, addr, n):
        return 23 if self._hit(foff, n) else super()._start(slot, h, foff, addr, n)

    def read_sync(self, offset, addr, length, slot):
        if self._hit(offset, length):
            if length == self.sector_size:
                self.abort.set()           # the user aborts during the sector-by-sector re-read
            return 23
        return super().read_sync(offset, addr, length, slot)


def test_pipeline_cancel_during_error_reread_is_not_zero_filled(image_file, tmp_path):
    img = image_file(8 << 20)
    cancel = threading.Event()
    src = _CancelDuringIsolate(reader.open_image_files([img["path"]]), (3 << 20, (3 << 20) + 4096), cancel)
    w = RawWriter(str(tmp_path / "ev"))
    w.open()
    res = Pipeline(src, w, PipelineConfig(block_size=1 << 20, buffer_mb=8), cancel=cancel).run()
    w.abort()
    src.close()
    assert res.status == "CANCELLED" and not res.completed
    assert src.errors == []                       # no sector was zero-filled because of the abort
    assert not os.path.exists(tmp_path / "ev.dd")


def test_pipeline_cancel_during_inflight_read(image_file, tmp_path):
    img = image_file(16 << 20)
    src = _StuckUntilCancel(reader.open_image_files([img["path"]]))
    w = RawWriter(str(tmp_path / "ev"))
    w.open()
    cancel = threading.Event()
    pipe = Pipeline(src, w, PipelineConfig(block_size=1 << 20, buffer_mb=8), cancel=cancel)

    def fire():
        time.sleep(0.3)
        cancel.set()
    t = threading.Thread(target=fire)
    t.start()
    res = pipe.run()
    t.join()
    w.abort()
    src.close()

    assert res.status == "CANCELLED" and not res.completed
    assert res.hashes == {}                       # never presented as a finished acquisition
    assert src.errors == []                       # the aborted read is not a zero-filled bad sector
    assert not os.path.exists(tmp_path / "ev.dd")  # only the .partial remains
    assert os.path.exists(str(tmp_path / "ev.dd") + ".partial")
