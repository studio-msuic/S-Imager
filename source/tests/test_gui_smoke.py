"""GUI end-to-end on an offscreen display: select RAW image -> settings -> safety -> start -> result."""
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")


@pytest.fixture(scope="module")
def qapp():
    app = QtW.QApplication.instance() or QtW.QApplication([])
    yield app


def wait(app, cond, timeout=120):
    t = time.time()
    while not cond():
        app.processEvents()
        time.sleep(0.02)
        if time.time() - t > timeout:
            raise TimeoutError
    app.processEvents()


def test_gui_acquire_image_to_e01(qapp, image_file, tmp_path, monkeypatch):
    from simager.gui import main_window as mwmod
    from simager.engine.reader import default_image_segments
    img = image_file(8 << 20)
    monkeypatch.setattr(mwmod.QMessageBox, "question", lambda *a, **k: mwmod.QMessageBox.StandardButton.Yes)
    w = mwmod.MainWindow()
    wait(qapp, lambda: w.btn_refresh.isEnabled())
    assert w.disk_table.rowCount() >= 1 and w.vol_table.rowCount() >= 1
    w.use_image_source(img["path"])
    assert w.source["kind"] == "image"
    w.cb_format.setCurrentText("E01")
    w.ed_dest.setText(str(tmp_path / "dest"))
    w.ed_work.setText(str(tmp_path / "work"))
    w.ed_log.setText(str(tmp_path / "logs"))
    w.ed_base.setText("GUI01")
    w.run_safety()
    assert w.report.can_start, w.report.text()
    assert not w.btn_start.isEnabled()          # needs the explicit confirmation tick
    assert w.ck_confirm.isEnabled()             # the user must be able to tick it
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    w.tabs.setCurrentIndex(2)
    w.show()
    from PySide6.QtCore import QPoint
    QTest.mouseClick(w.ck_confirm, Qt.MouseButton.LeftButton, pos=QPoint(8, w.ck_confirm.height() // 2))
    assert w.ck_confirm.isChecked()
    assert w.btn_start.isEnabled()
    QTest.mouseClick(w.btn_start, Qt.MouseButton.LeftButton)
    wait(qapp, lambda: w.proc is None and w.result is not None, 180)
    assert w.result["status"] == "COMPLETE"
    assert w.result["verification"]["status"] == "PASS"
    assert "PASS" in w.result_view.toPlainText()
    assert os.path.exists(tmp_path / "dest" / "GUI01.E01")


def test_gui_blocks_disk_source_when_exe_on_same_disk(qapp, tmp_path, monkeypatch):
    from simager.gui import main_window as mwmod
    w = mwmod.MainWindow()
    wait(qapp, lambda: w.btn_refresh.isEnabled())
    sysrow = next(i for i, d in enumerate(w.disks) if d.is_system)
    w.disk_table.selectRow(sysrow)
    assert w.source["kind"] == "disk"
    w.ed_dest.setText(str(tmp_path / "dest"))
    w.ed_base.setText("X")
    w.run_safety()
    assert not w.report.can_start
    bad = [i for i in w.report.items if i.status == "UNSAFE"]
    assert any(i.category == "実行ファイル" for i in bad)
    w.ck_confirm.setChecked(True)
    assert not w.btn_start.isEnabled()


def test_gui_benchmark_shows_progress(qapp, image_file, tmp_path, monkeypatch):
    from simager.gui import main_window as mwmod
    img = image_file(64 << 20)
    w = mwmod.MainWindow()
    wait(qapp, lambda: w.btn_refresh.isEnabled())
    w.use_image_source(img["path"])
    w.ed_dest.setText(str(tmp_path / "dest"))
    w.ed_work.setText(str(tmp_path / "work"))
    w.ed_log.setText(str(tmp_path / "logs"))
    b = w.bench
    b.sp_limit.setValue(64)
    b.ed_workers.setText("1,2")
    seen_status, seen_run = set(), []
    orig = b.on_event

    def spy(ev):
        orig(ev)
        seen_status.add(b.lbl_status.text().split(":")[0])
        if ev.get("type") == "bench_progress":
            seen_run.append(b.bar_run.value())
    b.start()
    b.mw._on_event_cb = spy
    assert not b.btn.isEnabled() and b.btn_cancel.isEnabled()
    wait(qapp, lambda: w.proc is None, 300)
    plan = b._plan([1, 2])
    assert b.bar_all.value() == b.bar_all.maximum() == len(plan)
    assert all(b.table.item(r, 0).text() == "COMPLETE" for r in range(len(plan)))
    assert any(s.startswith("測定中") for s in seen_status)
    assert b.lbl_status.text().startswith("完了")
    assert b.btn.isEnabled() and not b.btn_cancel.isEnabled()
    assert b.btn_csv.isEnabled()
    out_csv = str(tmp_path / "saved" / "bench.csv")
    os.makedirs(os.path.dirname(out_csv))
    monkeypatch.setattr(QtW.QFileDialog, "getSaveFileName", lambda *a, **k: (out_csv, ""))
    b.save_csv()
    assert os.path.getsize(out_csv) > 0 and len(open(out_csv, encoding="utf-8-sig").read().splitlines()) == 1 + len(plan)
    if os.environ.get("SIMAGER_SHOT"):
        w.top.setCurrentWidget(b)
        qapp.processEvents()
        w.grab().save(os.environ["SIMAGER_SHOT"])


def test_gui_shows_verify_time(qapp, image_file, tmp_path, monkeypatch):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from simager.gui import main_window as mwmod
    img = image_file(16 << 20)
    monkeypatch.setattr(mwmod.QMessageBox, "question", lambda *a, **k: mwmod.QMessageBox.StandardButton.Yes)
    w = mwmod.MainWindow()
    wait(qapp, lambda: w.btn_refresh.isEnabled())
    w.use_image_source(img["path"])
    w.cb_format.setCurrentText("E01")
    w.ed_dest.setText(str(tmp_path / "dest"))
    w.ed_work.setText(str(tmp_path / "work"))
    w.ed_log.setText(str(tmp_path / "logs"))
    w.ed_base.setText("VT")
    w.run_safety()
    w.show()
    QTest.mouseClick(w.ck_confirm, Qt.MouseButton.LeftButton, pos=QPoint(8, w.ck_confirm.height() // 2))
    seen = []
    orig = w._on_event

    def spy(ev):
        orig(ev)
        if ev.get("type") == "verify_progress":
            seen.append(w.pv["verify"].text())
    w.start_acquisition()
    w._on_event_cb = spy
    wait(qapp, lambda: w.proc is None and w.result is not None, 180)
    assert w.result["verification"]["status"] == "PASS"
    assert seen and "検証中" in seen[-1] and "MB/s" in seen[-1]
    assert "検証" in w.result_banner.text() and "完了" in w.result_banner.text()
    assert "検証所要時間" in w.result_view.toPlainText() and "検証開始/終了" in w.result_view.toPlainText()


def test_gui_standalone_verify(qapp, image_file, tmp_path, monkeypatch):
    """Acquire, then verify the image again from the 検証（単独） tab using the acquisition log,
    by typed hashes, and with a wrong hash (must be FAIL)."""
    import glob as _glob
    from simager.engine.job import Job
    from simager.gui import main_window as mwmod
    img = image_file(24 << 20)
    spec = {"source": {"kind": "image", "image_paths": [img["path"]], "label": "t"},
            "output": {"format": "E01", "dest_dir": str(tmp_path / "dest"), "base_name": "SV", "compression": "deflate",
                       "level": 1, "segment_size": 2 << 20},
            "perf": {"block_size": 1 << 20, "queue_depth": 4, "workers": 2, "buffer_mb": 16},
            "hashes": ["md5", "sha256"], "verify": False, "case": {},
            "work_dir": str(tmp_path / "work"), "log_dir": str(tmp_path / "logs")}
    r = Job(spec, lambda e: None).run()
    assert r["status"] == "COMPLETE" and len(r["output_files"]) >= 3
    log_json = _glob.glob(str(tmp_path / "logs" / "SV_*.log.json"))[0]
    w = mwmod.MainWindow()
    wait(qapp, lambda: w.btn_refresh.isEnabled())
    w.ed_work.setText(str(tmp_path / "work"))
    w.ck_log_to_dest.setChecked(False)
    w.ed_log.setText(str(tmp_path / "vlogs"))
    v = w.verify_tab
    v.load_log(log_json)                                   # also picks the image from the log
    assert v.fmt == "E01" and len(v.files) == len(r["output_files"])
    assert v.ed_md5.text() == img["md5"]
    v.start()
    wait(qapp, lambda: w.proc is None, 180)
    assert v.result["verification"]["status"] == "PASS"
    assert v.result["unchanged"] is True
    assert "所要時間" in v.lbl_status.text() and "完了" in v.lbl_status.text()
    assert any(c["reference"] == "イメージ内格納値" for c in v.result["verification"]["comparisons"])
    # wrong reference hash must FAIL
    v.ed_md5.setText("0" * 32)
    v.start()
    wait(qapp, lambda: w.proc is None, 180)
    assert v.result["verification"]["status"] == "FAIL"
    # no reference at all on a RAW file -> NOT_VERIFIED (never PASS)
    v.clear_reference()
    v.set_image(img["path"])
    v.start()
    wait(qapp, lambda: w.proc is None, 180)
    assert v.result["verification"]["status"] == "NOT_VERIFIED"
    assert v.result["verification"]["restored_hashes"]["md5"] == img["md5"]
    assert len(_glob.glob(str(tmp_path / "vlogs" / "*_verify_*.log.txt"))) == 3


def test_gui_close_immediately_does_not_crash(qapp):
    from simager.gui import main_window as mwmod
    w = mwmod.MainWindow()
    w.close()                       # device enumeration thread may still be running
    qapp.processEvents()
    assert not w._inv_thread.isRunning()


def test_closing_while_the_engine_runs_waits_for_it_without_a_time_limit(qapp, monkeypatch):
    from PySide6.QtCore import QObject, Signal

    from simager.gui import main_window as mwmod

    class FakeProc(QObject):
        finished = Signal(int, object)

        def __init__(self):
            super().__init__()
            self.sent = []

        def write(self, b):
            self.sent.append(b)

        def waitForFinished(self, ms):
            pytest.fail("must not wait with a time limit")
    w = mwmod.MainWindow()
    w.show()
    asked = []
    monkeypatch.setattr(mwmod.QMessageBox, "question",
                        lambda *a, **k: asked.append(1) or mwmod.QMessageBox.StandardButton.Yes)
    proc = w.proc = FakeProc()
    proc.finished.connect(lambda *_: setattr(w, "proc", None))
    assert w.close() is False and w.isVisible() and proc.sent == [b"cancel\n"]
    assert w.close() is False and len(asked) == 1
    proc.finished.emit(0, None)
    wait(qapp, lambda: not w.isVisible(), timeout=10)
    assert w.proc is None


def test_gui_announces_acquisition_then_verification_and_skips_without_asking(qapp, monkeypatch):
    from simager.gui import main_window as mwmod
    w = mwmod.MainWindow()
    played = []
    monkeypatch.setattr(w.announcer, "play", lambda key, name, queue=False: played.append((key, name, queue)))
    monkeypatch.setattr(w.announcer, "notify", lambda r: played.append(("notify", r)))
    monkeypatch.setattr(mwmod.QMessageBox, "question", lambda *a, **k: pytest.fail("no question while verifying"))
    sent = []

    class Proc:
        def write(self, b):
            sent.append(b)
    w.acquired_files, w._acq_announced, w._cancel_sent = [], False, False
    w.proc = Proc()
    assert not w.btn_view.isEnabled()
    w._on_event({"type": "acquired", "files": ["D:/e/EV01_C.E01"], "status": "COMPLETE", "verify": True, "final": False})
    assert played == [] and w.btn_view.isEnabled() and w.acquired_files == ["D:/e/EV01_C.E01"]
    w._on_event({"type": "acquired", "files": ["D:/e/EV01_D.E01", "D:/e/EV01_D.E02"], "status": "COMPLETE",
                 "verify": True, "final": True})
    assert played == [("acquired", "EV01_C.E01", False)]
    w._on_event({"type": "stage", "stage": "verify", "text": "v"})
    assert w.btn_cancel.isEnabled()
    w.btn_cancel.click()
    assert sent == [b"skip_verify\n"] and not w.btn_cancel.isEnabled()
    w._on_event({"type": "stage", "stage": "acquire", "text": "a"})
    assert w.btn_cancel.isEnabled() and w.btn_cancel.text() == mwmod.tr("取得中止")
    w.proc = None
    w.result = {"status": "COMPLETE", "verification": {"status": "SKIPPED"}, "output_files": ["D:/e/EV01_C.E01"],
                "spec": {}}
    w._on_finished(0)
    assert len(played) == 1
    assert "検証" not in w.result_banner.text() and "検証" not in w.lbl_stage.text()
    assert w.btn_view_result.isEnabled()
    w._acq_announced = True
    w.result = {"status": "COMPLETE", "verification": {"status": "PASS"}, "output_files": ["D:/e/EV01_C.E01"], "spec": {}}
    w._on_finished(0)
    assert played[-1] == ("verified", "EV01_C.E01", True)
    w._acq_announced = False
    w._on_finished(0)
    assert played[-1][0] == "notify"
    w.close()
