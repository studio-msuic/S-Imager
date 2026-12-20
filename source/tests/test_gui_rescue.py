"""Rescue tab (offscreen, no engine / disk access)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")

MAP_NAME = "CASE1.rescue.map.json"


@pytest.fixture(scope="module")
def qapp():
    yield QtW.QApplication.instance() or QtW.QApplication([])


@pytest.fixture
def win(qapp, monkeypatch):
    from simager.device import enumerate as en
    from simager.gui import main_window as mwmod
    monkeypatch.setattr(mwmod.MainWindow, "refresh_inventory", lambda self: None)
    w = mwmod.MainWindow()
    w.disks = [en.DiskInfo(number=3, path=r"\\.\PhysicalDrive3", interface_path="usb#x", instance_id="USB\\X\\1",
                           vendor="ACME", model="Failing HDD", serial="SN123", bus_type="USB", removable=True,
                           size=500 << 30, logical_sector_size=512, physical_sector_size=4096,
                           unique_id_digest="abc", partition_style="GPT", disk_id="{1}", writable=True,
                           os_read_only=False)]
    yield w
    w.close()
    qapp.processEvents()


@pytest.fixture
def tab(win, monkeypatch):
    from simager.gui import rescue_tab as rt
    t = rt.RescueTab(win)
    t.seen, t.next_report = [], None
    monkeypatch.setattr(rt.rjob, "preview_report",
                        lambda spec, resolver=None: t.seen.append(spec) or (t.next_report or safe_report()))
    t.refresh_disks()
    t.cb_disk.setCurrentIndex(0)
    yield t
    t.wait_checks()


def prog(**over):
    s = {"type": "rescue_progress", "pass": "copy1", "pass_label": "コピー1", "offset": 123456, "size": 1000,
         "finished": 600, "untried": 300, "non_trimmed": 40, "non_scraped": 20, "bad": 30, "retry_pending": 10,
         "speed_mbps": 55.5, "good_pct": 60.0, "bad_pct": 3.0, "eta_seconds": 125.0, "errors": 4, "reads": 99,
         "elapsed": 12.0}
    s.update(over)
    return s


def test_disk_combo_and_info(tab):
    assert tab.cb_disk.count() == 1
    txt = tab.cb_disk.itemText(0)
    assert "PhysicalDrive3" in txt and "Failing HDD" in txt and "SN123" in txt and "GiB" in txt
    info = tab.lbl_disk.text()
    assert "SN123" in info and "4096" in info and "USB" in info


def test_settings_progress_result_tabs(tab):
    assert [tab.tabs.tabText(i) for i in range(tab.tabs.count())] == [
        "1. 取得元・救出設定", "2. 安全確認・取得開始", "3. 取得進捗", "4. 取得結果"]
    page = tab.source_page
    for w in (tab.cb_disk, tab.disk_tree, tab.cb_format, tab.ed_dest, tab.cb_block, tab.sp_retries, tab.btn_resume,
              tab.ck_md5, tab.ed_case, tab.btn_next):
        assert page.isAncestorOf(w)
    assert tab.safety_page.isAncestorOf(tab.btn_start) and not page.isAncestorOf(tab.btn_start)
    for w in (tab.map_bar, tab.log_view, tab.btn_cancel, tab.pv["pass"]):
        assert tab.progress_page.isAncestorOf(w) and not page.isAncestorOf(w)
    assert tab.result_page.isAncestorOf(tab.result_view) and tab.result_page.isAncestorOf(tab.banner)
    assert tab.tabs.currentWidget() is page


def test_build_spec_new(tab, tmp_path):
    tab.ed_dest.setText(str(tmp_path / "out"))
    tab.ed_base.setText("R1")
    spec = tab.build_spec()
    assert spec["mode"] == "rescue"
    s = spec["source"]
    assert s["kind"] == "disk" and s["mode"] == "disk" and s["device_path"] == r"\\.\PhysicalDrive3"
    assert s["size"] == 500 << 30 and s["serial"] == "SN123" and s["model"] == "Failing HDD"
    assert s["fingerprint"]["number"] == 3 and s["buses"] == ["USB"] and s["removable"] is True
    assert spec["output"] == {"dest_dir": str(tmp_path / "out"), "base_name": "R1", "format": "RAW",
                              "compression": "none", "level": 1}
    assert spec["rescue"] == {"block_size": 1 << 20, "reverse": True, "retries": 1}
    assert spec["hashes"] == ["md5", "sha1", "sha256"] and spec["verify"] is True
    assert spec["work_dir"] == win_text(tab, "ed_work") and spec["log_dir"] == str(tmp_path / "out")
    tab.cb_format.setCurrentText("E01")
    tab.cb_block.setCurrentIndex(tab.cb_block.findData(4 << 20))
    tab.ck_reverse.setChecked(False)
    tab.sp_retries.setValue(3)
    spec = tab.build_spec()
    assert spec["output"]["format"] == "E01" and spec["output"]["compression"] == "deflate"
    assert spec["rescue"] == {"block_size": 4 << 20, "reverse": False, "retries": 3}
    assert spec["hashes"] == ["md5", "sha1", "sha256"]
    tab.ck_sha1.setChecked(False)
    tab.cb_format.setCurrentText("AFF4")
    assert tab.build_spec()["hashes"] == ["md5", "sha256"]


def test_passthrough_settings_and_confirm_text(tab, tmp_path):
    from simager.gui import rescue_tab as rt
    tab.ed_dest.setText(str(tmp_path / "out"))
    tab.ed_base.setText("R1")
    assert not tab.ck_pt.isChecked() and not tab.sp_pt_timeout.isEnabled() and not tab.ck_erc.isEnabled()
    assert "passthrough" not in tab.build_spec()["rescue"]
    assert "読み取り専用で開きます" in rt.RescueTab._open_how(tab.build_spec())
    tab.ck_pt.setChecked(True)
    assert tab.sp_pt_timeout.isEnabled() and tab.ck_erc.isEnabled() and not tab.sp_erc.isEnabled()
    tab.sp_pt_timeout.setValue(6)
    assert tab.build_spec()["rescue"]["passthrough"] == {"timeout": 6, "erc": None}
    tab.ck_erc.setChecked(True)
    tab.sp_erc.setValue(1.5)
    spec = tab.build_spec()
    assert spec["rescue"]["passthrough"] == {"timeout": 6, "erc": 15}
    text = rt.RescueTab._open_how(spec)
    assert "書き込みもできるハンドル" in text and "1.5 秒" in text
    tab.ck_pt.setChecked(False)
    assert not tab.sp_erc.isEnabled() and "passthrough" not in tab.build_spec()["rescue"]


def test_result_screen_shows_passthrough_fallback(tab):
    from simager.gui import rescue_tab as rt
    tab.result = {"status": "COMPLETE", "verification": {"status": "PASS"}, "bad_ranges": [], "spec": {},
                  "passthrough": {"settings": {"timeout": 10, "erc": None},
                                  "rounds": [{"used": False, "reason": "書き込み可のハンドルで開けません"}]}}
    tab.on_finished(0)
    assert "通常の読み取りで取得しました" in tab.lbl_pt.text() and rt.YELLOW in tab.lbl_pt.styleSheet()
    tab.result = {"status": "COMPLETE", "verification": {"status": "PASS"}, "bad_ranges": [], "spec": {}}
    tab.on_finished(0)
    assert tab.lbl_pt.text() == ""


def test_bitlocker_key_button_rechecks_and_shows_the_list(tab, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog, QInputDialog

    from simager.rescue import affected as aff
    log = str(tmp_path / "RS01.log.json")
    part = {"number": 1, "offset": 1048576, "length": 1 << 24, "unread": 512, "fs": "BitLocker", "status": "bitlocker"}
    tab.result = {"status": "COMPLETE_WITH_BAD_SECTORS", "verification": {"status": "PASS"}, "spec": {},
                  "bad_ranges": [{"offset": 1048576 + 8192, "length": 512, "state": "BAD"}], "log_files": [log],
                  "affected": {"unread_total": 512, "outside_partitions": 0, "partitions": [part], "files": []}}
    tab.on_finished(0)
    assert not tab.btn_bl_keys.isHidden()
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a, **k: ([str(tmp_path / "回復キー.txt")], ""))
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("", True))
    got = {}

    def recheck(result, log_json, files, texts):
        got.update(log=log_json, files=files, texts=texts)
        done = dict(part, status="ok", fs="NTFS", bitlocker="回復パスワード", files=1, in_files=512, scanned=10)
        return {"unread_total": 512, "outside_partitions": 0, "partitions": [done], "key_files": ["回復キー.txt"],
                "files": [{"path": "/x"}], "csv": str(tmp_path / "RS01.affected_files.csv")}
    monkeypatch.setattr(aff, "recheck", recheck)
    tab.recheck_with_keys()
    tab._recheck_thread.wait(5000)
    from PySide6.QtWidgets import QApplication
    for _ in range(20):
        QApplication.processEvents()
    assert got == {"log": log, "files": [str(tmp_path / "回復キー.txt")], "texts": []}
    text = tab.result_view.toPlainText()
    assert "調べ直した結果" in text and "RS01.affected_files.csv" in text and "回復パスワードで復号" in text
    assert tab.btn_bl_keys.isHidden()
    tab.on_finished(0)
    tab._rechecked({"unread_total": 512, "outside_partitions": 0, "partitions": [], "key_files": [],
                    "files": [{"path": "/DIR/証拠.docx", "affected": 512}], "csv_withheld": "E:\\logs"}, "")
    text = tab.result_view.toPlainText()
    assert "CSV は書いていません" in text and "/DIR/証拠.docx" in text


def test_sata_note_only_for_usb_hdd(tab):
    import dataclasses
    from simager.gui import rescue_tab as rt
    d = tab.current_disk()
    assert d.removable is True and tab.lbl_sata.isHidden()
    cases = ((dict(removable=False, seek_penalty=True), True), (dict(removable=False, seek_penalty=None), True),
             (dict(removable=False, seek_penalty=False), False), (dict(bus_type="SATA", removable=False), False))
    for over, shown in cases:
        assert rt.usb_hdd(dataclasses.replace(d, **over)) is shown
    tab.cb_disk.setItemData(0, dataclasses.replace(d, removable=False, seek_penalty=True))
    tab._disk_changed()
    assert not tab.lbl_sata.isHidden() and "SATA 端子" in tab.lbl_sata.text()


def win_text(tab, name):
    return getattr(tab.mw, name).text().strip()


def test_resume_map_handling(tab, tmp_path):
    tab.ed_dest.setText("C:\\other")
    tab.ed_base.setText("OTHER")
    mp = tmp_path / MAP_NAME
    tab.set_resume(str(mp))
    spec = tab.build_spec()
    assert spec["rescue"]["resume_map"] == os.path.normpath(str(mp))
    assert spec["output"]["dest_dir"] == os.path.normpath(str(tmp_path))
    assert spec["output"]["base_name"] == "CASE1"
    assert not tab.ed_dest.isEnabled() and not tab.ed_base.isEnabled()
    assert MAP_NAME in tab.lbl_resume.text()
    tab.clear_resume()
    spec = tab.build_spec()
    assert "resume_map" not in spec["rescue"]
    assert tab.ed_dest.isEnabled() and tab.ed_base.isEnabled()


def test_resume_finish_now_option(tab, tmp_path):
    assert not tab.ck_finish.isEnabled()
    tab.set_resume(str(tmp_path / MAP_NAME))
    assert tab.ck_finish.isEnabled()
    assert "finish_now" not in tab.build_spec()["rescue"]
    tab.ck_finish.setChecked(True)
    rc = tab.build_spec()["rescue"]
    assert rc["finish_now"] and rc["passes"] == []
    tab.clear_resume()
    assert not tab.ck_finish.isEnabled() and not tab.ck_finish.isChecked()
    assert "finish_now" not in tab.build_spec()["rescue"]


def test_start_refused_when_busy_or_not_admin(tab, monkeypatch):
    from simager.gui import rescue_tab as rt
    warns = []
    monkeypatch.setattr(rt.QMessageBox, "warning", lambda *a, **k: warns.append(a[2]))
    launched = []
    monkeypatch.setattr(tab.mw, "launch_engine", lambda *a: launched.append(a))
    tab.mw.proc = object()
    tab.start()
    tab.mw.proc = None
    monkeypatch.setattr(rt.k, "is_admin", lambda: False)
    tab.start()
    assert len(warns) == 2 and "実行中" in warns[0] and "管理者" in warns[1]
    assert not launched


def safe_report():
    from simager.safety import checks
    rep = checks.SafetyReport()
    rep.add("保存先", "容量", checks.SAFE, "OK")
    return rep


def checked(tab, monkeypatch, report=None):
    tab.next_report = report
    if tab.tabs.currentWidget() is tab.safety_page:
        tab.run_safety()
    else:
        tab.tabs.setCurrentWidget(tab.safety_page)
    tab.wait_checks()
    QtW.QApplication.processEvents()
    tab.safety.ck_confirm.setChecked(True)
    return tab.seen


def test_safety_check_gates_start(tab, tmp_path, monkeypatch):
    from simager.gui import rescue_tab as rt
    monkeypatch.setattr(rt.k, "is_admin", lambda: True)
    tab.mw.ed_work.setText(str(tmp_path / "work"))
    tab.mw.ed_log.setText(str(tmp_path / "log"))
    tab.ed_dest.setText(str(tmp_path / "out"))
    tab.ed_base.setText("R3")
    assert not tab.btn_start.isEnabled()
    tab.btn_next.click()
    assert tab.tabs.currentWidget() is tab.safety_page
    seen = checked(tab, monkeypatch)
    assert seen and seen[0]["source"]["serial"] == "SN123" and seen[0]["output"]["base_name"] == "R3"
    assert "SAFE" in tab.safety.banner.text() and tab.btn_start.isEnabled()
    tab.sp_retries.setValue(4)
    assert not tab.btn_start.isEnabled() and not tab.safety.ck_confirm.isChecked()
    assert "やり直して" in tab.safety.banner.text()
    tab.run_safety()
    tab.wait_checks()
    QtW.QApplication.processEvents()
    tab.safety.ck_confirm.setChecked(True)
    assert tab.btn_start.isEnabled()
    tab.set_resume(str(tmp_path / MAP_NAME))
    assert not tab.btn_start.isEnabled()


def test_rescue_report_input_problems(tab, tmp_path, monkeypatch):
    from simager.gui import rescue_tab as rt
    monkeypatch.setattr(rt.k, "is_admin", lambda: False)
    monkeypatch.setattr(rt.rjob, "preview_report", lambda spec, resolver=None: safe_report())
    tab.ed_dest.setText("")
    rep = rt.rescue_report(tab.build_spec())
    msgs = [i.message for i in rep.items]
    assert not rep.can_start and any("保存先フォルダ" in m for m in msgs)
    assert "OK" not in msgs
    monkeypatch.setattr(rt.k, "is_admin", lambda: True)
    tab.mw.ed_work.setText(str(tmp_path / "work"))
    tab.mw.ed_log.setText(str(tmp_path / "log"))
    tab.ed_dest.setText(str(tmp_path / "out"))
    tab.ed_base.setText("R4")
    rep = rt.rescue_report(tab.build_spec())
    assert rep.can_start and [i.message for i in rep.items] == ["OK"]
    tab.cb_disk.setCurrentIndex(-1)
    rep = rt.rescue_report(tab.build_spec())
    assert not rep.can_start and any("取得元" in i.message for i in rep.items)


def test_start_confirm_and_launch(tab, tmp_path, monkeypatch):
    from simager.gui import rescue_tab as rt
    monkeypatch.setattr(rt.k, "is_admin", lambda: True)
    asked = []

    def question(parent, title, text, *a):
        asked.append(text)
        return rt.QMessageBox.StandardButton.Yes
    monkeypatch.setattr(rt.QMessageBox, "question", question)
    monkeypatch.setattr(rt.config, "save_settings", lambda *a: None)
    launched = []
    monkeypatch.setattr(tab.mw, "launch_engine", lambda spec, on_ev, on_fin: launched.append(spec))
    tab.mw.ed_work.setText(str(tmp_path / "work"))
    tab.mw.ed_log.setText(str(tmp_path / "log"))
    tab.ed_dest.setText(str(tmp_path / "out"))
    tab.ed_base.setText("R2")
    warns = []
    monkeypatch.setattr(rt.QMessageBox, "warning", lambda *a, **k: warns.append(a[2]))
    tab.start()
    assert not launched and "安全確認" in warns[0] and tab.tabs.currentWidget() is tab.safety_page
    checked(tab, monkeypatch)
    tab.start()
    assert launched and launched[0]["mode"] == "rescue"
    assert "Failing HDD" in asked[0] and "SN123" in asked[0] and "GiB" in asked[0]
    assert not tab.btn_start.isEnabled() and tab.btn_cancel.isEnabled()
    assert tab.tabs.currentWidget() is tab.progress_page


def test_progress_events(tab):
    tab.on_event({"type": "stage", "stage": "rescue", "text": "レスキュー取得中"})
    tab.on_event({"type": "log", "message": "パス開始"})
    tab.on_event(prog())
    pv = tab.pv
    assert pv["pass"].text() == "Copy（順方向）" and "123,456" in pv["offset"].text()
    assert "600" in pv["finished"].text() and "300" in pv["untried"].text() and "30" in pv["bad"].text()
    assert pv["speed"].text() == "55.5 MB/s" and "60.0000" in pv["good_pct"].text()
    assert pv["eta"].text() == "0:02:05" and "4" in pv["errors"].text()
    assert tab.bar.value() == 600
    assert tab.map_bar.sizes["BAD"] == 30 and tab.map_bar.ranges is None
    for name, ja in (("copy2", "Copy（逆方向）"), ("copy3", "Copy（スキップなし）"), ("trim", "Trim"),
                     ("scrape", "Scrape"), ("retry1", "Retry 1"), ("weird", "weird")):
        tab.on_event(prog(**{"pass": name}))
        assert pv["pass"].text() == ja
    tab.on_event(prog(eta_seconds=None, map=[(0, 500, "FINISHED"), (500, 1000, "BAD")]))
    assert pv["eta"].text() == "計算中" and len(tab.map_bar.ranges) == 2
    tab.map_bar.grab()
    tab.on_event({"type": "verify_progress", "bytes": 50, "total": 100, "elapsed": 1.0})
    assert "検証" in tab.lbl_stage.text()
    assert "パス開始" in tab.log_view.toPlainText()


def test_stage_shows_busy_and_elapsed_until_progress(tab, monkeypatch):
    from simager.gui import rescue_tab as rt
    now = [1000.0]
    monkeypatch.setattr(rt.time, "time", lambda: now[0])
    tab.on_event({"type": "stage", "stage": "prepare", "text": "一時 RAW とマップを作成しています"})
    assert tab.bar.maximum() == 0 and tab._busy_timer.isActive()
    assert "一時 RAW とマップを作成しています" in tab.lbl_stage.text() and "0:00:00" in tab.lbl_stage.text()
    now[0] += 75
    tab._tick_stage()
    assert "0:01:15" in tab.lbl_stage.text()
    tab.on_event(prog(finished=0, reads=0))
    assert tab.bar.maximum() == 1000 and not tab._busy_timer.isActive()
    tab.on_event({"type": "stage", "stage": "convert", "text": "変換"})
    tab.on_event({"type": "progress", "bytes_done": 250, "total": 1000, "elapsed": 2.0})
    assert tab.bar.maximum() == 1000 and tab.bar.value() == 250 and "25.0%" in tab.lbl_stage.text()
    tab.on_event({"type": "stage", "stage": "hash", "text": "ハッシュ"})
    tab.mw.proc = object()
    tab.on_finished(1)
    assert tab.bar.maximum() == 1000 and not tab._busy_timer.isActive()



def test_long_read_shows_waiting_for_source(tab, monkeypatch):
    from simager.gui import rescue_tab as rt
    now = [1000.0]
    monkeypatch.setattr(rt.time, "time", lambda: now[0])
    tab._dt_text = "65 秒（応答しない 1 か所で最大 約 9 分 45 秒）"
    tab.on_event(prog(**{"pass": "scrape"}))
    now[0] += tab.STALL_SECONDS - 1
    tab._tick_stall()
    assert "応答を待っています" not in tab.lbl_stage.text()
    now[0] += 100
    tab._tick_stall()
    text = tab.lbl_stage.text()
    assert rt.pass_ja("scrape") in text and "応答を待っています" in text and "0:01:44" in text and "9 分 45 秒" in text
    tab.on_event(prog(**{"pass": "scrape"}))
    assert "応答を待っています" not in tab.lbl_stage.text()
    tab.on_event({"type": "stage", "stage": "convert", "text": "変換"})
    tab.on_event({"type": "progress", "bytes_done": 250, "total": 1000, "elapsed": 2.0})
    now[0] += 100
    tab._tick_stall()
    assert "25.0%" in tab.lbl_stage.text()

def base_result(**over):
    r = {"app": "S-Imager", "version": "x", "status": "COMPLETE", "mode": "rescue",
         "verification": {"status": "PASS"}, "messages": [], "bad_ranges": [],
         "spec": {"source": {}, "output": {"format": "RAW", "dest_dir": "D:\\o"}, "rescue": {}}}
    r.update(over)
    return r


def finish(tab, r):
    tab.mw.proc = object()
    tab.on_event({"type": "result", "result": r})
    tab.on_finished(0)
    assert tab.mw.proc is None


def test_result_banners(tab):
    finish(tab, base_result())
    assert "dcf5dc" in tab.banner.styleSheet() and tab.lbl_bad.text() == ""
    assert not tab.btn_start.isEnabled() and not tab.btn_cancel.isEnabled()   # 次の取得は安全確認からやり直す
    assert tab.tabs.currentWidget() is tab.result_page

    bad =[{"offset": 4096 * i, "length": 512, "sector": 8 * i, "sectors": 1, "error_code": 23, "retries": 1,
            "pass": "retry1", "timestamp": "t", "state": "BAD"} for i in range(250)]
    finish(tab, base_result(status="COMPLETE_WITH_BAD_SECTORS", bad_ranges=bad))
    assert "fff3c4" in tab.banner.styleSheet()
    assert "読み取り不能領域: 250 範囲（ゼロ埋め。Rescue Map とログに記録）" in tab.lbl_bad.text()
    assert "読み取れなかった範囲" in tab.result_view.toPlainText()

    finish(tab, base_result(verification={"status": "FAIL"}))
    assert "ffd6d6" in tab.banner.styleSheet()

    finish(tab, base_result(status="SOURCE_DISCONNECTED", messages=["切断"]))
    assert "ffd6d6" in tab.banner.styleSheet()

    finish(tab, base_result(status="RESUME_MISMATCH"))
    assert "ffd6d6" in tab.banner.styleSheet()


def test_finished_without_result(tab):
    tab.mw.proc = object()
    tab.engine_error = "boom"
    tab.on_finished(1)
    assert "ffd6d6" in tab.banner.styleSheet() and "boom" in tab.banner.text()


def test_auto_reconnect_option(tab):
    tab.ck_auto.setChecked(False)
    assert "auto_reconnect" not in tab.build_spec()["rescue"]
    assert not tab.sp_wait.isEnabled() and not tab.sp_spot.isEnabled()
    tab.ck_auto.setChecked(True)
    tab.sp_wait.setValue(5)
    tab.sp_spot.setValue(4)
    rc = tab.build_spec()["rescue"]
    assert rc["auto_reconnect"] is True and rc["reconnect_wait"] == 300 and rc["same_spot_limit"] == 4
    assert tab.sp_wait.isEnabled() and tab.sp_spot.isEnabled()


def test_reconnect_event_shown(tab):
    tab.on_event({"type": "rescue_reconnect", "count": 2, "offset": 1048576})
    assert "2" in tab.pv["reconnects"].text() and "1,048,576" in tab.pv["reconnects"].text()
    tab.on_event({"type": "stage", "stage": "reconnect", "text": "取得元の再接続を待っています"})
    assert "取得元の再接続を待っています" in tab.lbl_stage.text()
