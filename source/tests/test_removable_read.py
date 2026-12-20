"""Removable disk read denial (Deny_Read policy): switching, restoring exactly what was there, the tab and the log."""
import os
import sys

import pytest

from simager.device import removable_read as rr


class FakePolicyReg:
    def __init__(self, keys=(), values=None, fail=False):
        self.keys = set(keys)
        self.values = dict(values or {})
        self.fail = fail

    def get(self, key, name):
        if self.fail:
            raise PermissionError("denied")
        return self.values.get((key, name))

    def set(self, key, name, value):
        if self.fail:
            raise PermissionError("denied")
        self.keys.add(key)
        self.values[(key, name)] = value

    def delete(self, key, name):
        self.values.pop((key, name), None)

    def exists(self, key):
        return key in self.keys

    def delete_key_if_empty(self, key):
        if not any(k == key for k, _ in self.values) and not any(k != key and k.startswith(key + "\\") for k in self.keys):
            self.keys.discard(key)


def test_enable_then_disable_removes_what_it_created():
    reg = FakePolicyReg(keys={rr.STATE_KEY})
    assert rr.status(reg) == {"enabled": False, "value": None, "managed": False, "error": ""}
    st = rr.enable(reg)
    assert st["enabled"] and st["managed"] and reg.values[(rr.KEY, rr.VALUE)] == 1
    rr.enable(reg)
    assert reg.values[(rr.STATE_KEY, rr.PREV_VALUE)] == rr.ABSENT
    st = rr.disable(reg)
    assert st == {"enabled": False, "value": None, "managed": False, "error": ""}
    assert reg.keys == {rr.STATE_KEY} and not any(k == rr.STATE_KEY and n.startswith("SImager") for k, n in reg.values)


def test_disable_restores_previous_value_and_keeps_existing_keys():
    reg = FakePolicyReg(keys={rr.STATE_KEY, rr.PARENT, rr.KEY}, values={(rr.KEY, rr.VALUE): 0, (rr.KEY, "Deny_Write"): 1})
    rr.enable(reg)
    assert reg.values[(rr.KEY, rr.VALUE)] == 1
    rr.disable(reg)
    assert reg.values[(rr.KEY, rr.VALUE)] == 0 and reg.values[(rr.KEY, "Deny_Write")] == 1
    assert {rr.PARENT, rr.KEY} <= reg.keys


def test_disable_without_record_clears_the_value():
    reg = FakePolicyReg(keys={rr.PARENT, rr.KEY}, values={(rr.KEY, rr.VALUE): 1})
    assert rr.status(reg)["enabled"] and not rr.status(reg)["managed"]
    rr.disable(reg)
    assert (rr.KEY, rr.VALUE) not in reg.values and rr.KEY in reg.keys


def test_unreadable_is_unknown():
    st = rr.status(FakePolicyReg(fail=True))
    assert st["enabled"] is None and "判定不能" in rr.describe(st)
    assert "有効" in rr.describe({"enabled": True}) and "無効" in rr.describe({"enabled": False})


@pytest.mark.skipif(sys.platform != "win32", reason="Windows registry")
def test_real_status_reads():
    assert rr.status()["enabled"] in (True, False)


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    QtW = pytest.importorskip("PySide6.QtWidgets")
    yield QtW.QApplication.instance() or QtW.QApplication([])


def make_tab(reg):
    from simager.gui import writeblock_tab as t
    from test_automount import FakeMountMgr
    from test_usb_writeblock import FakeReg
    return t, t.WriteBlockTab(None, backend=FakeReg(), lister=lambda: [], am_backend=FakeMountMgr(), rr_backend=reg)


def test_tab_switches_read_denial_and_asks_on_exit(qapp, monkeypatch):
    reg = FakePolicyReg(keys={rr.STATE_KEY})
    t, tab = make_tab(reg)
    assert "無効" in tab.rr_label.text() and tab.btn_rr_on.isEnabled() and not tab.btn_rr_off.isEnabled()
    shown = []
    monkeypatch.setattr(t.QMessageBox, "information", lambda *a, **k: shown.append(a[2]))
    monkeypatch.setattr(t.QMessageBox, "question", lambda *a, **k: t.QMessageBox.StandardButton.No)
    tab.deny_read_on()
    assert (rr.KEY, rr.VALUE) not in reg.values and shown == []
    monkeypatch.setattr(t.QMessageBox, "question", lambda *a, **k: t.QMessageBox.StandardButton.Yes)
    tab.deny_read_on()
    assert reg.values[(rr.KEY, rr.VALUE)] == 1 and "有効" in tab.rr_label.text() and tab.btn_rr_off.isEnabled()
    assert len(shown) == 1
    asked = []
    monkeypatch.setattr(t.QMessageBox, "question", lambda *a, **k: asked.append(a[2]) or t.QMessageBox.StandardButton.Yes)
    tab.ask_disable_on_exit()
    assert len(asked) == 1 and "読み取り拒否" in asked[0] and (rr.KEY, rr.VALUE) not in reg.values


def test_exit_does_not_touch_policy_set_by_someone_else(qapp, monkeypatch):
    reg = FakePolicyReg(keys={rr.PARENT, rr.KEY}, values={(rr.KEY, rr.VALUE): 1})
    t, tab = make_tab(reg)
    asked = []
    monkeypatch.setattr(t.QMessageBox, "question", lambda *a, **k: asked.append(a[2]) or t.QMessageBox.StandardButton.Yes)
    tab.ask_disable_on_exit()
    assert asked == [] and reg.values[(rr.KEY, rr.VALUE)] == 1


def test_tab_failure_warns(qapp, monkeypatch):
    t, tab = make_tab(FakePolicyReg(fail=True))
    assert not tab.btn_rr_on.isEnabled() and not tab.btn_rr_off.isEnabled()
    warned = []
    monkeypatch.setattr(t.QMessageBox, "question", lambda *a, **k: t.QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(t.QMessageBox, "warning", lambda *a, **k: warned.append(a[2]))
    tab.deny_read_on()
    tab.deny_read_off()
    assert len(warned) == 2 and all("denied" in w for w in warned)


def test_report_has_history_lines():
    from simager.acqlog import report
    s = {"write_state": {"removable_deny_read": rr.describe({"enabled": True})}, "vss_text": "C: 3 個",
         "trim_text": "C: 2026-10-26 22:01", "delete_notify_text": "有効"}
    lines = report.history_lines(s)
    assert len(lines) == 4 and "読み取り拒否" in lines[0] and "C: 3 個" in lines[1]
    assert "2026-10-26 22:01" in lines[2] and "この PC" in lines[2]
    assert report.history_lines({}) == []
