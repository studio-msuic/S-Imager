"""論理保全の画面: 検証を止めるボタン、時計の欄の出し分け、中身を確認（AFF4-L）。メモリ・レスキューの検証停止も。"""
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtTest import QTest  # noqa: E402

from simager.logical.job import LogicalJob  # noqa: E402
from simager.safety import checks  # noqa: E402
from simager.safety.paths import Location  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    yield QtW.QApplication.instance() or QtW.QApplication([])


@pytest.fixture
def win(qapp):
    from simager.gui import main_window as mwmod
    w = mwmod.MainWindow()
    yield w
    w.proc = None
    w.close()
    qapp.processEvents()


def wait_for(cond, timeout=15.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QtW.QApplication.processEvents()
        if cond():
            return True
        QTest.qWait(15)
    return False


class FakeProc:
    def __init__(self):
        self.sent = []

    def write(self, b):
        self.sent.append(b)


def no_question(monkeypatch):
    def fail(*a, **k):
        raise AssertionError("確認の質問は出さない")
    monkeypatch.setattr(QtW.QMessageBox, "question", fail)
    monkeypatch.setattr(QtW.QMessageBox, "warning", fail)


@pytest.mark.parametrize("tab_name,final_stages", [("logical_tab", ["ntp", "hash", "verify"]),
                                                   ("memory_tab", ["verify"]), ("rescue_tab", ["verify"])])
def test_stop_button_stops_only_the_verification_without_asking(win, monkeypatch, tab_name, final_stages):
    t = getattr(win, tab_name)
    no_question(monkeypatch)
    for stage in final_stages:
        win.proc = FakeProc()
        t.vstop.reset()
        t.btn_cancel.setEnabled(True)
        t.on_event({"type": "stage", "stage": "acquire", "text": "取得中"})
        assert t.btn_cancel.text() == "中止"
        t.on_event({"type": "stage", "stage": stage, "text": "検証"})
        assert t.btn_cancel.text() == "検証を止める（取得は完了済み）" and t.btn_cancel.isEnabled()
        t.btn_cancel.click()
        assert win.proc.sent == [b"skip_verify\n"] and not t.btn_cancel.isEnabled()
        assert "検証を止めています" in t.lbl_stage.text()
        t.on_event({"type": "verify_skipped", "files": ["x"]})
        assert t.lbl_stage.text() == "検証を止めました"


@pytest.mark.parametrize("tab_name", ["logical_tab", "memory_tab", "rescue_tab"])
def test_result_after_a_stopped_verification_is_green_and_silent(win, tab_name):
    t = getattr(win, tab_name)
    t.result = {"status": "COMPLETE", "verification": {"status": "SKIPPED"}, "messages": [], "output_files": [],
                "acquisition_hashes": {}, "read_error_bytes": 0}
    t.on_finished(0)
    assert "dcf5dc" in t.banner.styleSheet()
    assert "検証" not in t.banner.text() and "検証" not in t.lbl_stage.text() and "SKIPPED" not in t.banner.text()


def test_logical_clock_only_for_sources_on_this_pc(win, tmp_path, monkeypatch):
    from simager.gui import logical_tab
    t = win.logical_tab
    assert t.clock_group.isHidden()
    monkeypatch.setattr(logical_tab, "all_on_this_pc", lambda paths, resolver=None: True)
    t.sources.add_path(str(tmp_path))
    assert not t.clock_group.isHidden()
    t.ed_dest.setText(str(tmp_path / "out"))
    assert t.build_spec()["ntp"] is True
    t.clock_check.ck_ntp.setChecked(False)
    assert t.build_spec()["ntp"] is False
    t.clock_check.ck_ntp.setChecked(True)
    monkeypatch.setattr(logical_tab, "all_on_this_pc", lambda paths, resolver=None: False)
    (tmp_path / "b").mkdir()
    t.sources.add_path(str(tmp_path / "b"))
    assert t.clock_group.isHidden()
    spec = t.build_spec()
    assert spec["ntp"] is False and spec["clock_check"] is None


class OneDisk(checks.Resolver):
    def __init__(self, src):
        self.src = os.path.normcase(str(src))

    def resolve(self, path):
        p = os.path.normcase(os.path.abspath(path))
        return Location(path=path, kind="local", disk_numbers=[90 if p.startswith(self.src) else 91])

    def runtime_paths(self):
        return [checks.runtime.RuntimePath("exe", "C:\\prog\\S-Imager.exe", "app")]

    def is_admin(self):
        return False


@pytest.fixture
def container(tmp_path):
    src = tmp_path / "証拠"
    (src / "資料").mkdir(parents=True)
    (src / "資料" / "メモ.txt").write_bytes("こんにちは 論理保全".encode("utf-8"))
    (src / "大きい.bin").write_bytes(bytes(range(256)) * 8192 + b"END")
    spec = {"mode": "logical", "sources": [str(src)],
            "output": {"dest_dir": str(tmp_path / "dest"), "base_name": "L1", "compression": "deflate", "level": 1},
            "perf": {"auto_tune": False, "buffer_mb": 64}, "hashes": ["md5"], "verify": False, "case": {},
            "work_dir": str(tmp_path / "work"), "log_dir": str(tmp_path / "logs")}
    r = LogicalJob(spec, lambda e: None, resolver=OneDisk(src)).run()
    assert r["status"] == "COMPLETE", r["messages"]
    return r["output_files"][0], src


def child(item, name):
    for i in range(item.childCount()):
        if item.child(i).text(0) == name:
            return item.child(i)
    raise AssertionError(f"{name} がない: {[item.child(i).text(0) for i in range(item.childCount())]}")


def open_to(dlg, src):
    tree = dlg.tree.tree
    assert wait_for(lambda: tree.topLevelItemCount() == 1 and tree.topLevelItem(0).text(0) != "読み込み中…")
    node = tree.topLevelItem(0)
    parts = os.path.normpath(str(src)).split("\\")
    assert node.text(0) == parts[0]
    for p in parts[1:]:
        node.setExpanded(True)
        assert wait_for(lambda: node.childCount() and node.child(0).text(0) != "読み込み中…")
        node = child(node, p)
    node.setExpanded(True)
    assert wait_for(lambda: node.childCount() and node.child(0).text(0) != "読み込み中…")
    return node


def test_logical_contents_button_during_and_after_the_acquisition(win, container):
    path, src = container
    t = win.logical_tab
    t.vstop.reset()
    t.set_acquired(None)
    assert not t.btn_view.isEnabled() and not t.btn_view_result.isEnabled()
    t.on_event({"type": "acquired", "files": [path], "final": True})
    assert t.btn_view.isEnabled() and t.btn_view_result.isEnabled()
    dlg = t.show_contents()
    try:
        folder = open_to(dlg, src)
        assert [folder.child(i).text(0) for i in range(folder.childCount())] == ["資料", "大きい.bin"]
        assert "ファイル 2 件" in dlg.lbl_status.text()
        sub = child(folder, "資料")
        sub.setExpanded(True)
        assert wait_for(lambda: sub.childCount() and sub.child(0).text(0) == "メモ.txt")
        dlg.tree.tree.setCurrentItem(sub.child(0))
        pv = dlg.preview
        assert wait_for(lambda: pv.shown_kind == "text")
        assert "こんにちは 論理保全" in pv.text.toPlainText()
        dlg.tree.tree.setCurrentItem(child(folder, "大きい.bin"))
        assert wait_for(lambda: pv.shown_kind == "hex")
        pv.ed_goto.setText(f"{256 * 8192:x}")
        pv.btn_goto.click()
        hv = pv.hexview
        assert wait_for(lambda: hv.visible_text().splitlines()[-1:] and
                        hv.visible_text().splitlines()[-1].startswith(f"{256 * 8192:08X}  45 4E 44"))
    finally:
        dlg.close()
    t.result = {"status": "COMPLETE", "verification": {"status": "PASS"}, "messages": [],
                "output_files": [path, path + ".manifest.json"]}
    t.on_finished(0)
    assert t.acquired_file == path and t.btn_view_result.isEnabled()


def test_verify_tab_opens_aff4l_contents(win, container):
    path, src = container
    vt = win.verify_tab
    vt.set_image(path)
    assert vt.fmt == "AFF4-L" and vt.btn_view.isEnabled()
    dlg = vt.show_contents()
    try:
        from simager.gui.aff4l_content import Aff4LContentDialog
        assert isinstance(dlg, Aff4LContentDialog)
        open_to(dlg, src)
    finally:
        dlg.close()
    assert dlg._reader is None


CLASS_ICON_CHECK = """
import ctypes, sys
from PySide6.QtWidgets import QApplication, QWidget
from simager import config
from simager.gui.winicon import class_icon, set_class_icon
app = QApplication([])
w = QWidget()
w.winId()
generic = ctypes.WinDLL("user32").LoadIconW(None, ctypes.c_void_p(32512))
before = class_icon(w)
ok = set_class_icon(w, config.asset_path("s_imager.ico"))
print(before == generic, ok, class_icon(w) not in (0, generic), class_icon(w, small=True) != 0)
"""


def test_taskbar_class_icon_is_the_tool_icon():
    import subprocess
    import sys
    env = dict(os.environ, QT_QPA_PLATFORM="windows")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env["PYTHONPATH"] = os.path.join(root, "src")
    out = subprocess.run([sys.executable, "-c", CLASS_ICON_CHECK], env=env, capture_output=True, text=True, timeout=60)
    assert out.stdout.split() == ["True"] * 4, out.stderr


def test_class_icon_is_not_claimed_without_a_real_window(qapp):
    from simager import config
    from simager.gui.winicon import set_class_icon
    w = QtW.QWidget()
    try:
        assert set_class_icon(w, config.asset_path("s_imager.ico")) is False
    finally:
        w.close()


def test_important_line_is_second_and_red_in_the_result_banner(win):
    from simager.gui import main_window as mwmod
    win.announcer.notify = lambda r: None
    win.result = {"status": "COMPLETE", "verification": {"status": "SKIPPED"}, "output_files": ["D:/e/20261220_<D>.E01"],
                  "bitlocker_ranges": [{"offset": 0, "length": 1 << 20}], "bitlocker_decrypted_at_risk": ["D:\\"],
                  "messages": [], "spec": {}}
    win._on_finished(0)
    b = win.result_banner
    assert b.textFormat() == mwmod.Qt.TextFormat.RichText
    lines = b.text().split("<br>")
    assert lines[0] == "20261220_&lt;D&gt;.E01 の保全が完了しました"
    assert lines[1].startswith(f'<span style="color:{mwmod.IMPORTANT_COLOR}">【重要】') and "D:\\" in lines[1]
    assert lines[2] == "結果: 取得完了" and "作成なし" in lines[3]
    assert sum("【重要】" in x for x in lines) == 1 and "#fff3c4" in b.styleSheet()

    win.result = {"status": "COMPLETE", "verification": {"status": "PASS"}, "output_files": ["D:/e/X.E01"],
                  "messages": [], "spec": {}}
    win._on_finished(0)
    assert b.textFormat() == mwmod.Qt.TextFormat.PlainText and "【重要】" not in b.text()
    assert b.text().splitlines()[0] == "X.E01 の保全が完了しました" and "#dcf5dc" in b.styleSheet()


def test_a_volume_taken_decrypted_without_a_key_gets_a_notice_in_the_result_banner(win):
    win.announcer.notify = lambda r: None
    win.result = {"status": "COMPLETE", "verification": {"status": "PASS"}, "output_files": ["D:/e/X.E01"], "messages": [],
                  "spec": {}, "bitlocker_decisions": [{"volume": "D:\\", "decrypted": True, "raw": False, "confirmed": False},
                                                      {"volume": "C:\\", "decrypted": False, "raw": True, "confirmed": True}]}
    win._on_finished(0)
    lines = win.result_banner.text().splitlines()
    assert lines[1].startswith("結果: ") and lines[2].startswith("注意: ディスクを開く鍵を確かめられなかったため") and "D:\\" in lines[2]
    assert "C:\\" not in lines[2]
