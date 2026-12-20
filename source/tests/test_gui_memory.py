"""Memory tab and the physical tab's "memory first" option (offscreen, no engine, no driver)."""
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")

sys.path.insert(0, os.path.dirname(__file__))
from test_memory import Resolver  # noqa: E402

from simager.memory import job as memjob  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    yield QtW.QApplication.instance() or QtW.QApplication([])


@pytest.fixture
def win(qapp):
    from simager.gui import main_window as mwmod
    w = mwmod.MainWindow()
    yield w
    w.close()
    qapp.processEvents()


@pytest.fixture
def ready(win, tmp_path, qapp, monkeypatch):
    sysdisk = tmp_path / "sysdisk"
    (sysdisk / "Windows").mkdir(parents=True)
    monkeypatch.setenv("SystemRoot", str(sysdisk / "Windows"))
    monkeypatch.setattr(memjob, "service_state", lambda name: False)
    monkeypatch.setattr(memjob, "device_exists", lambda: False)
    monkeypatch.setattr(memjob, "stale_service", lambda: False)
    monkeypatch.setattr(memjob.sysinfo, "total_physical", lambda: 1 << 30)
    monkeypatch.setattr(memjob, "_dest_volume_info", lambda p: ("NTFS", 100 << 30))
    t = win.memory_tab
    win.ed_work.setText(str(tmp_path / "work"))
    win.ck_log_to_dest.setChecked(True)
    t.resolver = Resolver(sysdisk)
    t.ed_dest.setText(str(tmp_path / "out"))
    t.ed_base.setText("RAM1")
    return t, sysdisk, tmp_path


def run_check(t, qapp):
    t.run_safety()
    assert not t.btn_start.isEnabled()
    t.wait_checks()
    qapp.processEvents()


def test_tab_is_right_after_logical(win):
    top = [win.top.tabText(i) for i in range(win.top.count())]
    assert top.index("メモリ保全") == top.index("論理保全") + 1
    t = win.memory_tab
    assert win.top.widget(2) is t
    assert [t.tabs.tabText(i) for i in range(t.tabs.count())] == [
        "1. 保存先・設定", "2. 安全確認・取得開始", "3. 取得進捗", "4. 取得結果"]
    assert t.btn_start.parent() is t.safety and not t.btn_start.isEnabled()
    assert t.source_page.isAncestorOf(t.ed_dest) and t.source_page.isAncestorOf(t.name_row)
    assert t.source_page.isAncestorOf(t.evid_row) and t.source_page.isAncestorOf(t.lbl_pc)
    assert t.name_row.btn_date.text() == "日付" and t.name_row.btn_half.text() == "半角に直す"
    assert t.evid_row.check.text() == "ファイル名と同じにする"
    assert "コンピューター名" in t.lbl_pc.text() and "搭載メモリ" in t.lbl_pc.text() and "OS:" in t.lbl_pc.text()
    assert t.progress_page.isAncestorOf(t.btn_cancel) and t.result_page.isAncestorOf(t.result_view)


def test_build_spec(win, tmp_path):
    t = win.memory_tab
    t.ed_dest.setText(str(tmp_path / "out"))
    t.ed_base.setText("RAM1")
    t.ed_case.setText("C-9")
    spec = t.build_spec()
    assert spec["mode"] == "memory"
    assert spec["output"] == {"dest_dir": str(tmp_path / "out"), "base_name": "RAM1"}
    assert spec["hashes"] == ["md5", "sha1", "sha256"] and spec["verify"] is True
    t.ck_sha1.setChecked(False)
    assert t.build_spec()["hashes"] == ["md5", "sha256"]
    assert win.build_spec()["memory_first"]["hashes"] == ["md5", "sha256"]
    t.ck_sha1.setChecked(True)
    assert spec["case"]["case_number"] == "C-9" and spec["case"]["description"] == "RAM1"
    assert spec["work_dir"] == win.ed_work.text().strip() and spec["log_dir"] == str(tmp_path / "out")
    assert t.ck_md5.isChecked() and t.ck_sha256.isChecked() and not t.ck_md5.isEnabled()
    t.ck_verify.setChecked(False)
    assert t.build_spec()["verify"] is False
    win.ck_log_to_dest.setChecked(False)
    win.ed_log.setText(str(tmp_path / "logs"))
    assert t.build_spec()["log_dir"] == str(tmp_path / "logs")


def test_safe_check_enables_start(ready, qapp):
    t, _sys, _tmp = ready
    run_check(t, qapp)
    assert t.report is not None and t.report.can_start, t.report.text()
    assert any(t.safety.table.item(r, 1).text() == "物理メモリ（稼働中のシステム）" for r in range(t.safety.table.rowCount()))
    t.safety.ck_confirm.setChecked(True)
    assert t.btn_start.isEnabled()
    t.ed_dest.setText(str(_tmp / "other"))
    assert t.report is None and not t.btn_start.isEnabled()


def test_system_disk_destination_is_unsafe(ready, qapp):
    t, sysdisk, _tmp = ready
    t.ed_dest.setText(str(sysdisk / "out"))
    run_check(t, qapp)
    assert not t.report.can_start and "禁止" in t.safety.banner.text()
    assert not t.safety.ck_confirm.isEnabled()
    assert any("Windows が入っている物理ディスク" in i.message for i in t.report.items)


def test_missing_input_is_unsafe(ready, qapp):
    t, _sys, _tmp = ready
    t.ed_dest.setText("")
    run_check(t, qapp)
    assert not t.report.can_start
    assert any("保存先フォルダを指定" in i.message for i in t.report.items)


def test_start_launches_engine_and_finish_shows_result(ready, qapp, monkeypatch):
    t, _sys, _tmp = ready
    launched = []
    monkeypatch.setattr(t.mw, "launch_engine", lambda spec, ev, fin: launched.append(spec))
    monkeypatch.setattr(QtW.QMessageBox, "question", lambda *a, **k: QtW.QMessageBox.StandardButton.Yes)
    t.tabs.setCurrentWidget(t.safety_page)
    t.wait_checks()
    qapp.processEvents()
    t.safety.ck_confirm.setChecked(True)
    t.btn_start.click()
    assert len(launched) == 1 and launched[0]["mode"] == "memory"
    assert t.tabs.currentWidget() is t.progress_page and t.btn_cancel.isEnabled()
    t.on_event({"type": "stage", "stage": "memory", "text": "メモリを保全しています"})
    t.on_event({"type": "memory_progress", "phase": "acquire", "bytes": 512 << 20, "total": 1 << 30, "elapsed": 4.0})
    assert t.bar.value() == 500 and "メモリを取得中" in t.lbl_stage.text() and "MB/s" in t.lbl_stage.text()
    t.on_event({"type": "result", "result": {
        "status": "COMPLETE", "verification": {"status": "PASS"}, "spec": launched[0], "messages": [],
        "output_files": ["x.mem"], "acquisition_hashes": {"md5": "a" * 32}}})
    t.on_finished(0)
    assert t.tabs.currentWidget() is t.result_page and "dcf5dc" in t.banner.styleSheet()
    assert "x.mem" in t.result_view.toPlainText() and not t.btn_cancel.isEnabled()
    t.result = None
    t.on_finished(1)
    assert "ffd6d6" in t.banner.styleSheet()


def test_blocked_result_shows_safety(win):
    t = win.memory_tab
    t.on_event({"type": "result", "result": {"status": "BLOCKED", "verification": {"status": "NOT_VERIFIED"}, "messages": [],
                                             "safety": {"overall": "UNSAFE", "items": [
                                                 {"status": "UNSAFE", "category": "保存先", "label": "x",
                                                  "message": "Windows が入っている物理ディスクへ", "path": "C:\\a",
                                                  "disks": [0], "notes": []}]}}})
    t.on_finished(0)
    assert "Windows が入っている物理ディスクへ" in t.result_view.toPlainText() and "ffd6d6" in t.banner.styleSheet()


# ---------------------------------------------------------------- physical tab
def test_physical_memory_first_checkbox(win):
    assert win.ck_memory_first.text() == "ディスクの取得の前にメモリも保全する（同じ保存先に <ファイル名>.mem）"
    assert not win.ck_memory_first.isChecked()
    assert win.build_spec()["memory_first"] == {"enabled": False, "hashes": ["md5", "sha1", "sha256"]}
    win.ck_memory_first.setChecked(True)
    assert win.build_spec()["memory_first"] == {"enabled": True, "hashes": ["md5", "sha1", "sha256"]}
    win.report = object()
    win.ck_memory_first.setChecked(False)
    assert win.report is None


def test_physical_checkbox_is_on_settings_tab(win):
    assert win.tabs.widget(1).isAncestorOf(win.ck_memory_first)


def test_physical_confirm_text_mentions_memory(win):
    win.ed_dest.setText("D:\\out")
    win.ed_base.setText("IMG1")
    win.source = {"kind": "image", "mode": "image", "image_paths": ["x"], "label": "x"}
    assert "しない" in win._confirm_html(win.build_spec())
    win.ck_memory_first.setChecked(True)
    html = win._confirm_html(win.build_spec())
    assert "D:\\out\\IMG1.mem" in html and "メモリ保全" in html


def test_physical_progress_shows_memory_phase(win):
    win._on_event({"type": "memory_progress", "phase": "acquire", "bytes": 100, "total": 200, "elapsed": 2.0})
    assert win.bar.value() == 500 and "メモリ保全 50.0%" in win.lbl_stage.text()
