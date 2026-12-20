"""Automount switch: state read and changed through a fake mount manager, tab buttons, exit question, log line."""
import os
import sys

import pytest

from simager.device import automount as am


class FakeMountMgr:
    def __init__(self, on=True, fail=False):
        self.on = on
        self.fail = fail
        self.calls = []

    def query(self):
        if self.fail:
            raise PermissionError("denied")
        return self.on, "mountmgr"

    def set(self, enabled):
        self.calls.append(enabled)
        self.on = enabled

    names = ["\\DosDevices\\C:", "\\??\\Volume{1}", "\\DosDevices\\E:", "\\??\\Volume{2}", "\\??\\Volume{3}"]
    present = {"\\DosDevices\\C:", "\\??\\Volume{1}"}

    def remembered(self):
        return list(self.names)

    def scrub(self):
        if self.fail:
            raise PermissionError("denied")
        self.calls.append("scrub")
        self.names = [n for n in self.names if n in self.present]


def test_forget_absent_reports_letters_and_entries():
    m = FakeMountMgr()
    assert am.forget_absent(m) == {"letters": ["E:"], "entries": 3}
    assert m.names == ["\\DosDevices\\C:", "\\??\\Volume{1}"]
    assert am.forget_absent(m) == {"letters": [], "entries": 0}
    assert am.drive_letters(["\\DosDevices\\F:", "\\DosDevices\\E:", "\\??\\Volume{x}", "#{guid}"]) == ["E:", "F:"]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows registry")
def test_real_remembered_reads():
    assert "C:" in am.drive_letters(am.MountMgrBackend().remembered())


def test_disable_then_enable():
    m = FakeMountMgr()
    assert am.disable(m)["enabled"] is False and m.calls == [False]
    assert am.enable(m)["enabled"] is True and m.calls == [False, True]
    assert "無効" in am.describe({"enabled": False}) and "有効" in am.describe({"enabled": True})


def test_source_describe_removable():
    off, on = {"enabled": False}, {"enabled": True}
    assert "リムーバブル" in am.source_describe(off, True)
    assert am.source_describe(off, False) == am.describe(off) == am.source_describe(off, None)
    assert am.source_describe(on, True) == am.describe(on)


def test_unreadable_is_unknown():
    st = am.status(FakeMountMgr(fail=True))
    assert st["enabled"] is None and "判定不能" in am.describe(st)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows mount manager")
def test_real_status_reads():
    st = am.status()
    assert st["enabled"] in (True, False) and st["source"] in ("mountmgr", "registry")


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    QtW = pytest.importorskip("PySide6.QtWidgets")
    yield QtW.QApplication.instance() or QtW.QApplication([])


def make_tab(mm):
    from simager.gui import writeblock_tab as t
    from test_usb_writeblock import FakeReg
    return t, t.WriteBlockTab(None, backend=FakeReg(), lister=lambda: [], am_backend=mm)


def test_tab_switches_automount_and_asks_on_exit(qapp, monkeypatch):
    mm = FakeMountMgr()
    t, tab = make_tab(mm)
    assert "有効" in tab.am_label.text() and tab.btn_am_off.isEnabled() and not tab.btn_am_on.isEnabled()
    tab.automount_off()
    assert mm.on is False and "無効" in tab.am_label.text() and tab.btn_am_on.isEnabled()
    asked = []
    monkeypatch.setattr(t.QMessageBox, "question", lambda *a, **k: asked.append(a[2]) or t.QMessageBox.StandardButton.Yes)
    tab.ask_disable_on_exit()
    assert mm.on is True and len(asked) == 1 and "自動マウント" in asked[0]


def test_exit_does_not_touch_automount_disabled_beforehand(qapp, monkeypatch):
    mm = FakeMountMgr(on=False)
    t, tab = make_tab(mm)
    monkeypatch.setattr(t.QMessageBox, "question", lambda *a, **k: pytest.fail("should not ask"))
    tab.ask_disable_on_exit()
    assert mm.calls == []


def test_tab_forget_button_asks_then_reports(qapp, monkeypatch):
    mm = FakeMountMgr()
    t, tab = make_tab(mm)
    assert tab.btn_forget.isEnabled()
    shown = []
    monkeypatch.setattr(t.QMessageBox, "information", lambda *a, **k: shown.append(a[2]))
    monkeypatch.setattr(t.QMessageBox, "question", lambda *a, **k: t.QMessageBox.StandardButton.No)
    tab.forget_absent()
    assert "scrub" not in mm.calls and shown == []
    monkeypatch.setattr(t.QMessageBox, "question", lambda *a, **k: t.QMessageBox.StandardButton.Yes)
    tab.forget_absent()
    assert mm.calls == ["scrub"] and "E:" in shown[-1] and "3" in shown[-1]
    tab.forget_absent()
    assert "ありませんでした" in shown[-1]


def test_tab_forget_failure_warns(qapp, monkeypatch):
    t, tab = make_tab(FakeMountMgr())
    tab.am_backend.fail = True
    warned = []
    monkeypatch.setattr(t.QMessageBox, "question", lambda *a, **k: t.QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(t.QMessageBox, "warning", lambda *a, **k: warned.append(a[2]))
    tab.forget_absent()
    assert len(warned) == 1 and "denied" in warned[0]


def test_report_has_automount_line():
    from simager.acqlog import report
    ws = {"usb_write_blocker": "x", "automount": am.describe({"enabled": False})}
    text = report.text_report({"spec": {"source": {"kind": "disk", "write_state": ws}, "output": {}}})
    assert "  自動マウント   : 無効（新しいボリュームを自動でマウントしない）" in text.splitlines()
    old = report.text_report({"spec": {"source": {"kind": "disk", "write_state": {"usb_write_blocker": "x"}}, "output": {}}})
    assert "自動マウント" not in old
