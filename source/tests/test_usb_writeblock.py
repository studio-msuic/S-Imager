"""USB write blocker: policy value switched and restored (fake registry), tab shows state and disk list."""
import os
import sys
from types import SimpleNamespace

import pytest

from simager.device import usb_writeblock as wb


class FakeReg:
    def __init__(self, **values):
        self.v = dict(values)

    def get(self, name):
        return self.v.get(name)

    def set(self, name, value):
        self.v[name] = value

    def delete(self, name):
        self.v.pop(name, None)


def test_enable_then_disable_removes_value_that_did_not_exist():
    r = FakeReg()
    st = wb.enable(r)
    assert st["enabled"] is True and st["managed"] is True and r.v[wb.VALUE] == 1
    st = wb.disable(r)
    assert st["enabled"] is False and r.v == {}


def test_existing_zero_is_restored_to_zero():
    r = FakeReg(WriteProtect=0)
    wb.enable(r)
    wb.enable(r)
    assert r.v[wb.PREV_VALUE] == 0
    wb.disable(r)
    assert r.v == {"WriteProtect": 0}


def test_enabled_by_someone_else_is_reported_and_left_alone():
    r = FakeReg(WriteProtect=1)
    st = wb.status(r)
    assert st["enabled"] is True and st["managed"] is False
    st = wb.disable(r)
    assert st["enabled"] is True and st["not_managed"] is True and r.v == {"WriteProtect": 1}


def test_a_policy_value_of_one_is_put_back_not_cleared():
    r = FakeReg(WriteProtect=1)
    wb.enable(r)
    assert r.v[wb.PREV_VALUE] == 1
    st = wb.disable(r)
    assert r.v == {"WriteProtect": 1} and st["not_managed"] is False


def test_unreadable_registry_is_unknown():
    class Broken(FakeReg):
        def get(self, name):
            raise PermissionError("denied")
    st = wb.status(Broken())
    assert st["enabled"] is None and "判定不能" in wb.describe(st)


USB_SRC = {"kind": "disk", "device_path": r"\\.\PhysicalDrive1", "bus_type": "USB"}


def test_source_text_per_effect():
    assert wb.source_text(False, [True]) == wb.tr("無効")
    assert wb.source_text(True, []) == wb.tr("有効（取得元は USB 接続ではないため対象外）")
    assert wb.source_text(True, [False]) == wb.tr("有効（取得元は書き込み禁止になっています）")
    assert wb.source_text(True, [False, True]).startswith(wb.tr("有効ですが")[:3])
    assert wb.source_text(True, [None]) == wb.tr("有効（取得元の書き込み可否は不明）")
    assert "判定不能" in wb.source_text(None, [])


def test_uas_ssd_still_writable_gives_notice():
    # measured: Realtek RTL9210 (UASPStor) USB SSD stayed writable with WriteProtect=1 after re-plugging
    reg = FakeReg(WriteProtect=1)
    st = wb.source_state(USB_SRC, reg, writable_of=lambda p: True)
    assert st["not_effective"] == [r"\\.\PhysicalDrive1"] and "書き込み可のまま" in st["text"]
    items = wb.notice_items(USB_SRC, reg, writable_of=lambda p: True)
    assert len(items) == 1 and items[0].status == "NOTICE"


def test_blocked_or_off_or_not_usb_gives_no_notice():
    on, off = FakeReg(WriteProtect=1), FakeReg()
    assert wb.notice_items(USB_SRC, on, writable_of=lambda p: False) == []
    assert wb.notice_items(USB_SRC, off, writable_of=lambda p: True) == []
    sata = dict(USB_SRC, bus_type="SATA")
    assert wb.notice_items(sata, on, writable_of=lambda p: True) == []
    assert wb.source_state(sata, on, writable_of=lambda p: True)["text"] == wb.tr("有効（取得元は USB 接続ではないため対象外）")


def test_volume_source_uses_member_disks():
    vol = {"kind": "volume", "buses": ["SATA", "USB"], "member_fingerprints": [{"number": 0}, {"number": 3}]}
    seen = []
    st = wb.source_state(vol, FakeReg(WriteProtect=1), writable_of=lambda p: seen.append(p) or True)
    assert seen == [r"\\.\PhysicalDrive3"] and st["not_effective"] == [r"\\.\PhysicalDrive3"]


def test_job_refresh_records_live_state(monkeypatch):
    from simager.engine import job as jobmod
    monkeypatch.setattr(wb, "status", lambda backend=None: {"enabled": True, "value": 1, "managed": True, "error": ""})
    monkeypatch.setattr(wb, "_writable", lambda p: True)
    src = dict(USB_SRC, write_state={"usb_write_blocker": "old"})
    items = jobmod.refresh_usb_write_blocker(src)
    assert len(items) == 1 and "書き込み可のまま" in src["write_state"]["usb_write_blocker"]
    assert jobmod.refresh_usb_write_blocker({"kind": "image"}) == []


def test_rescue_log_shows_usb_write_blocker():
    from simager.rescue.job import text_report
    txt = text_report({"spec": {"source": {"write_state": {"usb_write_blocker": "X-STATE", "automount": "Y-STATE"}}}})
    assert "X-STATE" in txt and "Y-STATE" in txt


@pytest.mark.skipif(sys.platform != "win32", reason="Windows registry")
def test_real_registry_status_reads():
    assert wb.status()["enabled"] in (True, False, None)


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    QtW = pytest.importorskip("PySide6.QtWidgets")
    yield QtW.QApplication.instance() or QtW.QApplication([])


def disk(n, writable, offline=False, ro=False):
    return SimpleNamespace(number=n, model=f"USB DISK {n}", serial=f"S{n}", size=8 << 30, writable=writable,
                           offline=offline, os_read_only=ro, instance_id=f"SCSI\\DISK&VEN_X\\{n}",
                           usb={"instance_id": f"USB\\VID_0BDA&PID_9210\\SER{n}"})


class FakeStorage:
    def __init__(self, san="OnlineAll"):
        self.san = san
        self.calls = []

    def san_get(self):
        return self.san

    def san_set(self, name):
        self.calls.append(("san", name))
        self.san = name

    def disk_set(self, number, offline, readonly):
        self.calls.append(("disk", number, offline, readonly))


def test_enable_disable_switches_new_disk_policy_and_restores():
    reg, st = FakeReg(), FakeStorage("OnlineAll")
    s = wb.enable(reg, st)
    assert s["enabled"] and s["san"] == "OfflineAll" and reg.v[wb.PREV_SAN] == "OnlineAll"
    assert "オフライン" in wb.describe(s)
    s = wb.disable(reg, st, lister=lambda: [])
    assert st.san == "OnlineAll" and reg.v == {} and s["pending"] == []


def test_new_disk_policy_already_offline_is_kept():
    reg, st = FakeReg(), FakeStorage("OfflineShared")
    wb.enable(reg, st)
    wb.disable(reg, st, lister=lambda: [])
    assert st.san == "OfflineShared"


def test_protect_and_release_one_disk_restores_previous_state():
    reg, st = FakeReg(), FakeStorage()
    d = disk(3, True)
    wb.protect_disk(d, reg, st)
    wb.protect_disk(d, reg, st)
    recs = wb.managed_disks(reg)
    assert len(recs) == 1 and recs[0]["usb_instance_id"].endswith("SER3") and recs[0]["prev_offline"] is False
    assert st.calls[-1] == ("disk", 3, True, True)
    wb.release_disk(SimpleNamespace(**{**d.__dict__, "number": 5}), reg, st)
    assert st.calls[-1] == ("disk", 5, False, False) and wb.managed_disks(reg) == [] and reg.v == {}


def test_disable_restores_connected_disks_and_reports_missing_ones():
    reg, st = FakeReg(), FakeStorage()
    wb.enable(reg, st)
    a, b = disk(3, True), disk(4, True, offline=True)
    wb.protect_disk(a, reg, st)
    wb.protect_disk(b, reg, st)
    res = wb.disable(reg, st, lister=lambda: [SimpleNamespace(**{**a.__dict__, "number": 7})])
    assert ("disk", 7, False, False) in st.calls
    assert [x["instance_id"] for x in res["pending"]] == [b.instance_id] and res["pending"][0]["prev_offline"] is True
    assert [x["instance_id"] for x in wb.managed_disks(reg)] == [b.instance_id]


def test_disk_set_changes_only_what_differs_in_a_safe_order():
    on = wb.disk_set_script(3, True, True)
    assert on.index("IsReadOnly $true") < on.index("IsOffline $true")
    off = wb.disk_set_script(3, False, False)
    assert off.index("IsOffline $false") < off.index("IsReadOnly $false")
    for s in (on, off):
        assert "Get-Disk -Number 3" in s and s.count("if ($d.") == 2 and "-ErrorAction Stop" in s


def test_powershell_runs_without_profile_policy_or_stdin(monkeypatch):
    import subprocess
    seen = {}

    def run(args, **kw):
        seen.update(args=args, kw=kw)
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")
    monkeypatch.setattr(subprocess, "run", run)
    assert wb.StorageBackend()._ps("Get-Disk") == "ok"
    assert "-ExecutionPolicy" in seen["args"] and "Bypass" in seen["args"] and seen["kw"]["stdin"] is subprocess.DEVNULL


class FailingStorage(FakeStorage):
    def __init__(self, bad):
        super().__init__()
        self.bad = set(bad)

    def disk_set(self, number, offline, readonly):
        super().disk_set(number, offline, readonly)
        if number in self.bad:
            raise OSError(f"Set-Disk {number} failed")


def test_one_disk_failing_to_restore_does_not_stop_the_others():
    reg, st = FakeReg(), FakeStorage()
    wb.enable(reg, st)
    a, b = disk(3, True), disk(4, True)
    wb.protect_disk(a, reg, st)
    wb.protect_disk(b, reg, st)
    bad = FailingStorage({3})
    res = wb.disable(reg, bad, lister=lambda: [a, b])
    assert ("disk", 4, False, False) in bad.calls
    assert [x["instance_id"] for x in res["pending"]] == [a.instance_id] and "failed" in res["pending"][0]["error"]
    assert any("PhysicalDrive3" in e for e in res["errors"])
    assert [x["instance_id"] for x in wb.managed_disks(reg)] == [a.instance_id]


def test_protect_failure_rolls_back_the_record_and_the_disk():
    reg = FakeReg()

    class OnlyRestore(FakeStorage):
        def disk_set(self, number, offline, readonly):
            super().disk_set(number, offline, readonly)
            if offline:
                raise OSError("already offline")
    st = OnlyRestore()
    with pytest.raises(OSError):
        wb.protect_disk(disk(3, True), reg, st)
    assert st.calls == [("disk", 3, True, True), ("disk", 3, False, False)] and wb.managed_disks(reg) == []
    keep = FailingStorage({3})
    with pytest.raises(OSError):
        wb.protect_disk(disk(3, True), reg, keep)
    assert len(wb.managed_disks(reg)) == 1          # not restored: kept so that turning off restores it later


def test_release_of_disk_the_policy_took_offline_brings_it_online():
    reg, st = FakeReg(), FakeStorage()
    wb.release_disk(disk(2, False, True, True), reg, st)
    assert st.calls == [("disk", 2, False, False)]


def test_new_disk_policy_is_read_from_storage_management_and_cached(monkeypatch):
    # measured 2026-10-23: right after Set-StorageSetting the registry value SanPolicy still showed the old policy
    calls = []
    sb = wb.StorageBackend()
    monkeypatch.setattr(wb.StorageBackend, "_san_registry", staticmethod(lambda: "OnlineAll"))
    monkeypatch.setattr(sb, "_ps", lambda cmd: calls.append(cmd) or ("" if cmd.startswith("Set-") else "OfflineAll"))
    from simager.winapi import kernel as k
    monkeypatch.setattr(k, "is_admin", lambda: True)
    wb._SAN_CACHE.clear()
    assert sb.san_get() == "OfflineAll" and sb.san_get() == "OfflineAll" and len(calls) == 1
    sb.san_set("OnlineAll")
    sb.san_get()
    assert calls[-2].startswith("Set-StorageSetting") and len(calls) == 3
    monkeypatch.setattr(k, "is_admin", lambda: False)
    assert sb.san_get() == "OnlineAll" and len(calls) == 3
    wb._SAN_CACHE.clear()


def test_real_storage_backend_is_not_used_with_fake_registry():
    assert wb._storage(FakeReg(), None) is None


def test_tab_switches_and_lists(qapp, monkeypatch):
    from simager.gui import writeblock_tab as t
    monkeypatch.setattr(t.QMessageBox, "information", lambda *a, **k: None)
    reg = FakeReg()
    disks = [disk(2, True)]
    tab = t.WriteBlockTab(None, backend=reg, lister=lambda: disks)
    tab.refresh_disks()
    assert "無効" in tab.banner.text() and tab.btn_on.isEnabled() and not tab.btn_off.isEnabled()
    assert tab.table.rowCount() == 1 and tab.table.item(0, 4).text().startswith("可")
    tab.turn_on()
    assert reg.v[wb.VALUE] == 1 and "有効" in tab.banner.text() and tab.btn_off.isEnabled()
    disks[0] = disk(2, False)
    tab.refresh_disks()
    assert tab.table.item(0, 4).text() == "禁止"
    monkeypatch.setattr(t.QMessageBox, "question", lambda *a, **k: t.QMessageBox.StandardButton.Yes)
    tab.ask_disable_on_exit()
    assert reg.v == {} and "無効" in wb.describe(tab.update_status())


def test_tab_protects_and_releases_selected_disk(qapp, monkeypatch):
    from simager.gui import writeblock_tab as t
    monkeypatch.setattr(t.QMessageBox, "information", lambda *a, **k: None)
    monkeypatch.setattr(t.QMessageBox, "question", lambda *a, **k: t.QMessageBox.StandardButton.Yes)
    reg, st = FakeReg(), FakeStorage()
    disks = [disk(2, True)]
    tab = t.WriteBlockTab(None, backend=reg, lister=lambda: disks, storage=st)
    tab.refresh_disks()
    assert tab.table.item(0, 6).text().startswith("USB\\VID_0BDA") and tab.table.item(0, 5).text() == "オンライン"
    tab.turn_on()
    assert st.san == "OfflineAll" and "オフライン" in tab.banner.text()
    tab.table.selectRow(0)
    assert tab.btn_protect.isEnabled() and not tab.btn_release.isEnabled()
    tab.protect_selected()
    assert st.calls[-1] == ("disk", 2, True, True)
    disks[0] = disk(2, False, offline=True, ro=True)
    tab.refresh_disks()
    assert tab.table.item(0, 5).text() == "オフライン・読み取り専用（S-Imager が設定）"
    tab.table.selectRow(0)
    assert tab.btn_release.isEnabled() and not tab.btn_protect.isEnabled()
    disks.clear()
    tab.refresh_disks()
    assert "未接続" in tab.lbl_list.text()
    shown = []
    monkeypatch.setattr(t.QMessageBox, "information", lambda *a, **k: shown.append(a[2]))
    tab.turn_off()
    assert st.san == "OnlineAll" and shown and "USB DISK 2" in shown[0]
    assert len(wb.managed_disks(reg)) == 1


def test_main_window_has_the_tab(qapp):
    from simager.gui import main_window as mwmod
    from simager.gui import theme
    w = mwmod.MainWindow()
    try:
        names = [w.top.tabText(i) for i in range(w.top.count())]
        assert "USBライトブロッカー" in names and "USBライトブロッカー" in theme.TOOL_ICONS
    finally:
        w.close()
