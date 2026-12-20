"""Logical tab / top-level tab structure (offscreen, no engine is launched)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")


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


def snap(**over):
    s = {"elapsed": 10.0, "discovered": {"files": 120, "dirs": 10, "bytes": 5 << 20, "ads": 2, "average": 40000,
                                         "median_approx": 8000, "small_ratio": 0.7, "huge_ratio": 0.0},
         "done": {"files": 60, "dirs": 5, "ads": 1, "objects": 66, "failed": 1, "changed": 0, "not_read": 0},
         "bytes_read": 2 << 20, "bytes_out": 1 << 20, "enumeration_complete": False,
         "workers": {"enumerate": 1, "metadata": 2, "read": 2, "compress": 3}, "read_block": 1 << 20,
         "memory_budget": 1 << 30, "memory_used": 1 << 26,
         "queues": {"metadata": 1, "read": 2, "write": 3, "compress": 4},
         "stage_busy": {"enumerate": 1.0, "metadata": 1.0, "read": 2.0, "hash": 1.0, "compress": 3.0, "write": 1.0},
         "stage_bytes": {"read": 2 << 20, "hash": 2 << 20, "compress": 2 << 20, "write": 1 << 20, "metadata": 66},
         "eta_seconds": 125.0, "eta_low": 100.0, "eta_high": 160.0, "eta_rough": False, "eta_lower_bound": False,
         "eta_provisional": True, "files_per_second": 6.0, "bytes_per_second": 200000.0, "cpu": 12.5,
         "type": "logical_progress",
         "autotune": {"state": "探索中", "bottleneck_text": "読込", "values": {}, "changes": 1, "trials": 2}}
    s.update(over)
    return s


def test_top_tabs_and_physical_tabs(win):
    top = [win.top.tabText(i) for i in range(win.top.count())]
    assert top == ["物理保全", "論理保全", "メモリ保全", "レスキュー保全", "イメージ検証", "イメージ変換", "復元・複製",
                   "ベンチマーク", "USBライトブロッカー", "初期設定"]
    assert win.top.widget(0) is win.tabs
    assert win.top.widget(2) is win.memory_tab and win.top.widget(4) is win.verify_tab
    assert win.top.widget(6) is win.restore_tab and win.top.widget(7) is win.bench
    assert [win.tabs.tabText(i) for i in range(win.tabs.count())] == [
        "1. 取得元選択", "2. 取得設定", "3. 安全確認・取得開始", "4. 取得進捗", "5. 取得結果"]


def test_logical_build_spec(win, tmp_path):
    t = win.logical_tab
    t.sources.add_path(str(tmp_path))
    t.sources.add_path(str(tmp_path))
    assert t.sources.count() == 1
    t.ed_dest.setText(str(tmp_path / "out"))
    t.ed_base.setText("L1")
    spec = t.build_spec()
    assert spec["mode"] == "logical" and spec["sources"] == [os.path.normpath(str(tmp_path))]
    assert spec["output"] == {"dest_dir": str(tmp_path / "out"), "base_name": "L1", "compression": "deflate", "level": 1}
    assert spec["hashes"] == ["md5", "sha1", "sha256"]
    assert spec["perf"]["auto_tune"] is True and spec["perf"]["queue_depth"] == 64
    assert spec["perf"]["read_block_kib"] == 1024 and "read_workers" not in spec["perf"]
    assert spec["verify"] is True and spec["verify_independent"] is True
    assert spec["work_dir"] == win.ed_work.text().strip() and spec["log_dir"] == str(tmp_path / "out")
    t.ck_sha1.setChecked(False)
    t.ck_auto.setChecked(False)
    assert not t.fixed_box.isHidden()
    spec = t.build_spec()
    assert spec["hashes"] == ["md5", "sha256"]
    assert spec["perf"]["auto_tune"] is False
    assert all(spec["perf"][f"{k}_workers"] >= 1 for k in ("read", "metadata", "enumerate", "compress"))


def test_logical_progress_event(win):
    t = win.logical_tab
    t.on_event({"type": "log", "message": "取得元: C:\\x（SSD） / 保存先: HDD"})
    t.on_event({"type": "log", "message": "メモリ上限: 1 GiB"})
    t.on_event(snap())
    assert "暫定" in t.pv["eta"].text()
    assert "列挙中" in t.pv["total_files"].text()
    assert t.bar.value() == int(66 / 132 * 1000)
    t.on_event(snap(elapsed=12.0, eta_provisional=False, eta_seconds=None,
                    stage_bytes={"read": 6 << 20, "hash": 6 << 20, "compress": 4 << 20, "write": 3 << 20, "metadata": 166}))
    assert t.pv["eta"].text() == "計算中"
    assert t.pv["rd"].text() == "2.1 MB/s" and t.pv["meta"].text() == "50.0 件/秒"
    assert "SSD" in t.pv["media"].text() and "1 GiB" in t.pv["machine"].text()
    t.on_event({"type": "verify_progress", "bytes": 50, "total": 100, "elapsed": 1.0})
    assert "検証中" in t.lbl_stage.text()


def test_logical_finished_banner_blocked(win):
    t = win.logical_tab
    t.on_event({"type": "result", "result": {"status": "BLOCKED", "verification": {"status": "NOT_VERIFIED"},
                                             "safety": {"overall": "UNSAFE", "items": [
                                                 {"status": "UNSAFE", "category": "保存先", "label": "x",
                                                  "message": "取得元と同一", "path": "C:\\a", "disks": [0], "notes": []}]}}})
    t.on_finished(0)
    assert "取得元と同一" in t.result_view.toPlainText()
    assert "ffd6d6" in t.banner.styleSheet()


def test_physical_spec_has_auto_tune(win):
    assert win.build_spec()["perf"]["auto_tune"] is True
    win.ck_autotune.setChecked(False)
    assert win.build_spec()["perf"]["auto_tune"] is False
    s = {"elapsed": 5.0, "total": 100, "bytes_done": 10, "bytes_read": 10, "bytes_out": 5, "cpu_percent": 1.0, "rss": 1,
         "read_errors": 0, "hashed": {"md5": 10}, "buffers_in_use": 1, "buffers_total": 4}
    win._show_progress(s)
    assert win.pv["autotune"].text() == "無効"
    win._show_progress(dict(s, autotune={"state": "探索中", "bottleneck_text": "読込"}, workers=3, queue_depth=8))
    assert "律速: 読込" in win.pv["autotune"].text() and "圧縮ワーカー 3" in win.pv["autotune"].text()


def _resolver(src_root):
    from simager.safety import checks
    from simager.safety.paths import Location

    class R(checks.Resolver):
        def resolve(self, path):
            p = os.path.normcase(os.path.abspath(path))
            return Location(path=path, kind="local", disk_numbers=[90 if p.startswith(os.path.normcase(str(src_root))) else 91])

        def runtime_paths(self):
            return [checks.runtime.RuntimePath("exe", r"C:\prog\S-Imager.exe", "app")]

        def is_admin(self):
            return False
    return R()


@pytest.fixture
def ready(win, tmp_path, qapp):
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_text("x")
    t = win.logical_tab
    win.ed_work.setText(str(tmp_path / "work"))
    win.ck_log_to_dest.setChecked(True)
    t.resolver = _resolver(src)
    t.sources.add_path(str(src))
    t.ed_dest.setText(str(tmp_path / "out"))
    t.ed_base.setText("L1")
    return t, src, tmp_path


def run_check(t, qapp):
    t.run_safety()
    assert not t.btn_start.isEnabled()
    t.wait_checks()
    qapp.processEvents()


def test_inner_tabs_in_order(win):
    t = win.logical_tab
    assert [t.tabs.tabText(i) for i in range(t.tabs.count())] == [
        "1. 取得元・取得設定", "2. 安全確認・取得開始", "3. 取得進捗", "4. 取得結果"]
    assert t.tabs.widget(1) is t.safety_page and t.tabs.widget(2) is t.progress_page
    assert t.tabs.widget(3) is t.result_page
    assert t.btn_start.parent() is t.safety and t.safety.isAncestorOf(t.safety.ck_confirm)
    assert t.progress_page.isAncestorOf(t.btn_cancel) and t.progress_page.isAncestorOf(t.log_view)
    assert t.result_page.isAncestorOf(t.banner) and t.result_page.isAncestorOf(t.result_view)
    assert t.source_page.isAncestorOf(t.sources) and t.tabs.currentWidget() is t.source_page
    assert [t.safety.table.horizontalHeaderItem(i).text() for i in range(6)] == [
        "区分", "項目", "判定", "内容", "パス", "物理ディスク"]
    assert not t.btn_start.isEnabled()


def test_safe_check_enables_start_after_confirmation(ready, qapp):
    t, _src, _tmp = ready
    run_check(t, qapp)
    assert t.report is not None and t.report.can_start
    assert "安全" in t.safety.banner.text()
    assert not t.btn_start.isEnabled() and t.safety.ck_confirm.isEnabled()
    assert t.safety.table.item(0, 2).background().color().name() == "#dcf5dc"
    t.safety.ck_confirm.setChecked(True)
    assert t.btn_start.isEnabled()
    t.safety.table.selectRow(0)
    assert t.safety.notes.toPlainText()


def test_same_disk_destination_is_unsafe(ready, qapp):
    t, src, _tmp = ready
    t.ed_dest.setText(str(src / "out"))
    run_check(t, qapp)
    assert not t.report.can_start
    assert "禁止" in t.safety.banner.text()
    colors = {t.safety.table.item(r, 2).background().color().name() for r in range(t.safety.table.rowCount())}
    assert "#ffd6d6" in colors
    assert not t.safety.ck_confirm.isEnabled() and not t.btn_start.isEnabled()


def test_changing_destination_invalidates_check(ready, qapp):
    t, _src, tmp = ready
    run_check(t, qapp)
    t.safety.ck_confirm.setChecked(True)
    assert t.btn_start.isEnabled()
    t.ed_dest.setText(str(tmp / "out2"))
    assert t.report is None and not t.btn_start.isEnabled()
    assert not t.safety.ck_confirm.isChecked() and not t.safety.ck_confirm.isEnabled()
    assert t.safety.table.rowCount() == 0


def test_start_without_valid_check_goes_to_safety_tab(ready, qapp, monkeypatch):
    t, _src, _tmp = ready
    shown = []
    monkeypatch.setattr(QtW.QMessageBox, "warning", lambda *a, **k: shown.append(a[2]))
    t.tabs.setCurrentWidget(t.result_page)
    t.start()
    assert shown and t.tabs.currentWidget() is t.safety_page
    t.wait_checks()


def test_start_launches_after_safe_check(ready, qapp, monkeypatch):
    t, _src, _tmp = ready
    launched = []
    monkeypatch.setattr(t.mw, "launch_engine", lambda spec, ev, fin: launched.append(spec))
    monkeypatch.setattr(QtW.QMessageBox, "question", lambda *a, **k: QtW.QMessageBox.StandardButton.Yes)
    run_check(t, qapp)
    t.safety.ck_confirm.setChecked(True)
    t.start()
    assert len(launched) == 1 and t.tabs.currentWidget() is t.progress_page
    assert not t.btn_start.isEnabled()


def test_selecting_safety_tab_runs_check_once(ready, qapp):
    t, _src, _tmp = ready
    t.tabs.setCurrentWidget(t.safety_page)
    t.wait_checks()
    qapp.processEvents()
    assert t.report is not None and t.report.can_start and t.check_is_current()
    t.tabs.setCurrentWidget(t.source_page)
    first = t.report
    t.tabs.setCurrentWidget(t.safety_page)
    assert t._threads == [] and t.report is first
    t.ed_dest.setText(str(_tmp / "out2"))
    assert t.report is None
    t.tabs.setCurrentWidget(t.source_page)
    t.tabs.setCurrentWidget(t.safety_page)
    t.wait_checks()
    qapp.processEvents()
    assert t.report is not None and t.report is not first


def test_start_and_finish_switch_tabs(ready, qapp, monkeypatch):
    t, _src, _tmp = ready
    monkeypatch.setattr(t.mw, "launch_engine", lambda spec, ev, fin: None)
    monkeypatch.setattr(QtW.QMessageBox, "question", lambda *a, **k: QtW.QMessageBox.StandardButton.Yes)
    t.tabs.setCurrentWidget(t.safety_page)
    t.wait_checks()
    qapp.processEvents()
    t.safety.ck_confirm.setChecked(True)
    t.btn_start.click()
    assert t.tabs.currentWidget() is t.progress_page and t.btn_cancel.isEnabled()
    t.on_event({"type": "result", "result": {"status": "COMPLETE", "verification": {"status": "PASS"}}})
    t.on_finished(0)
    assert t.tabs.currentWidget() is t.result_page and not t.btn_cancel.isEnabled()
    t.tabs.setCurrentWidget(t.progress_page)
    t.result = None
    t.on_finished(1)
    assert t.tabs.currentWidget() is t.result_page


def test_safety_table_layout(win):
    from PySide6.QtWidgets import QHeaderView
    hh = win.logical_tab.safety.table.horizontalHeader()
    modes = [hh.sectionResizeMode(i) for i in range(6)]
    assert modes[3] == QHeaderView.ResizeMode.Stretch
    assert all(modes[i] == QHeaderView.ResizeMode.ResizeToContents for i in (0, 1, 2, 5))


def test_memory_auto_checkbox_and_spec(win):
    t = win.logical_tab
    assert t.ck_mem_auto.text() == "自動（推奨）" and t.ck_mem_auto.isChecked()
    assert not t.sp_mem.isEnabled()
    assert t.build_spec()["perf"]["memory_auto"] is True
    t.ck_mem_auto.setChecked(False)
    assert t.sp_mem.isEnabled()
    spec = t.build_spec()
    assert spec["perf"]["memory_auto"] is False and spec["perf"]["buffer_mb"] == t.sp_mem.value()
    t.ck_mem_auto.setChecked(True)
    assert not t.sp_mem.isEnabled()


def test_memory_auto_change_invalidates_check_and_is_saved(ready, qapp, monkeypatch):
    from simager import config
    t, _src, tmp = ready
    run_check(t, qapp)
    t.safety.ck_confirm.setChecked(True)
    assert t.btn_start.isEnabled()
    t.ck_mem_auto.setChecked(False)
    assert t.report is None and not t.btn_start.isEnabled()
    launched = []
    monkeypatch.setattr(t.mw, "launch_engine", lambda spec, ev, fin: launched.append(spec))
    monkeypatch.setattr(QtW.QMessageBox, "question", lambda *a, **k: QtW.QMessageBox.StandardButton.Yes)
    run_check(t, qapp)
    t.safety.ck_confirm.setChecked(True)
    t.start()
    assert launched and launched[0]["perf"]["memory_auto"] is False
    assert t.mw.settings["logical_memory_auto"] is False
    assert config.load_settings(config.default_work_dir())["logical_memory_auto"] is False
    assert not os.path.exists(tmp / "work" / "settings")


def test_a_chosen_work_folder_is_remembered_at_the_next_start(ready, qapp, monkeypatch):
    from simager import config
    from simager.gui import main_window as mwmod
    t, _src, tmp = ready
    custom = str(tmp / "別の 作業フォルダ")
    t.mw.ed_work.setText(custom)
    monkeypatch.setattr(t.mw, "launch_engine", lambda spec, ev, fin: None)
    monkeypatch.setattr(QtW.QMessageBox, "question", lambda *a, **k: QtW.QMessageBox.StandardButton.Yes)
    run_check(t, qapp)
    t.safety.ck_confirm.setChecked(True)
    t.start()
    w2 = mwmod.MainWindow()
    try:
        assert w2.ed_work.text() == custom and w2.settings["logical_memory_auto"] == t.mw.settings["logical_memory_auto"]
    finally:
        w2.close()


def test_memory_auto_setting_restored(win):
    from simager.gui.logical_tab import LogicalTab
    assert win.settings["logical_memory_auto"] is True
    win.settings["logical_memory_auto"] = False
    t2 = LogicalTab(win)
    assert not t2.ck_mem_auto.isChecked() and t2.sp_mem.isEnabled()
    assert t2.build_spec()["perf"]["memory_auto"] is False
