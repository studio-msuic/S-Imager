"""Settings S-Imager changed and has not put back: gathered from each module's record, shown, and put back."""
import os

import pytest

from simager.device import automount as am
from simager.device import defrag_pause as dp
from simager.device import disk_timeout as dt
from simager.device import removable_read as rr
from simager.device import rollback as rb
from simager.device import usb_writeblock as wb
from test_automount import FakeMountMgr
from test_removable_read import FakePolicyReg


class NotedMount(FakeMountMgr):
    def __init__(self, on=True):
        super().__init__(on)
        self.was = None

    def noted(self):
        return self.was

    def note(self, was_on):
        self.was = 1 if was_on else 0

    def forget(self):
        self.was = None


class UsbReg:
    def __init__(self):
        self.v = {}

    def get(self, name):
        return self.v.get(name)

    def set(self, name, value):
        self.v[name] = value

    def delete(self, name):
        self.v.pop(name, None)


def quiet(**kw):
    b = {"usb": UsbReg(), "storage": None, "reg": FakePolicyReg(), "mount": NotedMount(),
         "stale_service": lambda: False, "alive": lambda m: False}
    b.update(kw)
    return b


def test_nothing_changed_means_nothing_listed():
    items, problems = rb.leftovers(quiet())
    assert items == [] and problems == []


def test_each_record_is_listed_and_put_back(monkeypatch):
    usb, reg, mount = UsbReg(), FakePolicyReg(), NotedMount(on=True)
    wb.enable(usb, None)
    rr.enable(reg)
    dt.set_seconds(60, reg)
    am.disable(mount)
    reg.set(rr.STATE_KEY, dp.MARK, "4321:100.000")
    removed, ran = [], []
    monkeypatch.setattr(dp, "_schtasks", lambda action, run: ran.append(action))
    b = quiet(usb=usb, reg=reg, mount=mount, stale_service=lambda: True, remove_service=lambda: removed.append(1),
              run=object())
    items, problems = rb.leftovers(b)
    assert problems == []
    keys = {it.key: it for it in items}
    assert set(keys) == {"usb_writeblock", "deny_read", "disk_timeout", "automount", "defrag", "memory_driver"}
    assert keys["defrag"].kind == keys["memory_driver"].kind == rb.LEFT_BY_A_STOP
    assert keys["usb_writeblock"].kind == keys["automount"].kind == rb.KEPT
    assert "60" in keys["disk_timeout"].now and "既定" in keys["disk_timeout"].after
    assert rb.undo(items) == []
    assert usb.get(wb.VALUE) is None and rr.status(reg)["enabled"] is False and dt.status(reg)["managed"] is False
    assert mount.on is True and mount.was is None and removed == [1] and ran == ["/ENABLE"]
    assert rb.leftovers(b)[0] == [i for i in rb.leftovers(b)[0] if i.key == "memory_driver"]


def test_a_failing_setting_is_reported_and_the_others_still_listed():
    mount = NotedMount(on=True)
    am.disable(mount)

    def broken():
        raise OSError(5, "アクセスが拒否されました")
    items, problems = rb.leftovers(quiet(mount=mount, stale_service=broken))
    assert [i.key for i in items] == ["automount"] and "memory_driver" in problems[0]
    mount.set = lambda on: (_ for _ in ()).throw(OSError(5, "denied"))
    failed = rb.undo(items)
    assert failed and "denied" in failed[0][1]


def test_automount_turned_off_by_hand_before_is_not_listed():
    mount = NotedMount(on=False)
    am.disable(mount)
    assert mount.was == 0 and am.status(mount)["managed"] is False
    assert rb.leftovers(quiet(mount=mount))[0] == []


def test_defrag_paused_by_a_running_engine_is_not_listed():
    reg = FakePolicyReg()
    reg.set(rr.STATE_KEY, dp.MARK, dp.owner_mark())
    assert rb.leftovers(quiet(reg=reg, alive=None))[0] == []


@pytest.fixture
def qapp():
    QtW = pytest.importorskip("PySide6.QtWidgets")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QtW.QApplication.instance() or QtW.QApplication([])


def test_dialog_checks_what_a_stopped_job_left_and_puts_back(qapp, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox

    from simager.gui.rollback_dialog import RollbackDialog
    mount = NotedMount(on=True)
    am.disable(mount)
    removed = []
    state = {"stale": True}
    b = quiet(mount=mount, stale_service=lambda: state["stale"],
              remove_service=lambda: (removed.append(1), state.update(stale=False)))
    shown = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: shown.append(a[2]))
    d = RollbackDialog(None, b, admin=True)
    assert d.table.rowCount() == 2 and "2 件" in d.lbl.text()
    states = {d.items[r].key: d.table.item(r, 0).checkState() for r in range(2)}
    assert states == {"automount": Qt.CheckState.Unchecked, "memory_driver": Qt.CheckState.Checked}
    d.undo_checked()
    assert removed == [1] and mount.on is False and d.table.rowCount() == 1 and shown
    d.close()
    d = RollbackDialog(None, b, admin=False)
    assert not d.btn_undo.isEnabled() and "管理者" in d.lbl.text()
    d.close()


def test_main_window_opens_the_list_at_start_when_a_job_left_something(qapp, monkeypatch):
    from simager.gui import main_window as mwmod
    monkeypatch.setattr(mwmod.MainWindow, "refresh_inventory", lambda self: None)
    monkeypatch.setattr(mwmod.MainWindow, "check_leftovers_at_start", True)
    monkeypatch.setattr(mwmod.MainWindow, "rollback_backends", quiet(stale_service=lambda: True))
    opened = []
    monkeypatch.setattr(mwmod.MainWindow, "open_rollback", lambda self: opened.append(1))
    w = mwmod.MainWindow()
    w._check_leftovers()
    assert opened == [1] and "1 件" in w.btn_rollback.text()
    monkeypatch.setattr(mwmod.MainWindow, "rollback_backends", quiet(mount=_off_by_us()))
    w._check_leftovers()
    assert opened == [1] and "1 件" in w.btn_rollback.text()          # kept on purpose: shown, not opened
    w.close()


def _off_by_us():
    m = NotedMount(on=True)
    am.disable(m)
    return m


# ---------------------------------------------------------------- 2026-12-19: disks made read-only by hand
def disk_record(model, serial):
    return {"instance_id": f"USBSTOR\\{serial}", "model": model, "serial": serial, "usb_instance_id": "",
            "prev_offline": False, "prev_readonly": False, "set_at": "2026-12-19 10:00:00+0900"}


def test_disks_made_read_only_are_named_while_the_blocker_is_on():
    usb = UsbReg()
    wb.enable(usb, None)
    wb._save_disks(usb, [disk_record("Evidence Stick", "SN123")])
    items, _ = rb.leftovers(quiet(usb=usb))
    assert [i.key for i in items] == ["usb_writeblock"] and items[0].kind == rb.KEPT
    assert "Evidence Stick SN123" in items[0].now and "も元に戻します" in items[0].note
    from simager.gui.rollback_dialog import needs_attention
    assert needs_attention(quiet(usb=usb))[1] is False


def test_disks_made_read_only_by_hand_are_not_called_left_by_a_stop():
    usb = UsbReg()
    wb._save_disks(usb, [disk_record("Evidence Stick", "SN123")])
    items, _ = rb.leftovers(quiet(usb=usb))
    assert [i.key for i in items] == ["usb_disks"] and items[0].kind == rb.KEPT
    from simager.gui.rollback_dialog import needs_attention
    assert needs_attention(quiet(usb=usb))[1] is False


def test_a_new_disk_policy_left_without_the_blocker_is_left_by_a_stop():
    usb = UsbReg()
    usb.set(wb.PREV_SAN, "OnlineAll")
    items, _ = rb.leftovers(quiet(usb=usb))
    assert [i.key for i in items] == ["usb_san"] and items[0].kind == rb.LEFT_BY_A_STOP
