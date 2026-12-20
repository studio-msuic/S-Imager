"""USB device of a disk (instance ID, VID/PID, serial), its log lines, and BitLocker on disks Windows shows no volume of."""
import sys
from types import SimpleNamespace

import pytest

from simager.device import bitlocker
from simager.device import enumerate as en
from simager.winapi import setupapi

UAS = "USB\\VID_0BDA&PID_9210\\MSFT30012938051AA3"
USBSTOR_PARENT = "USB\\VID_0781&PID_5581\\4C530001230529115292"


def test_parse_usb_instance_id():
    assert setupapi.parse_usb_instance_id(UAS) == {"vid": "0BDA", "pid": "9210", "serial": "MSFT30012938051AA3",
                                                   "serial_from_device": True}
    gen = setupapi.parse_usb_instance_id("USB\\VID_1234&PID_5678\\5&2A1B3C4&0&2")
    assert gen["serial"] == "5&2A1B3C4&0&2" and gen["serial_from_device"] is False


def test_usb_device_node_detection():
    assert setupapi.is_usb_device_id(UAS)
    assert not setupapi.is_usb_device_id("USB\\VID_0BDA&PID_9210&MI_00\\6&1&0&0000")
    assert not setupapi.is_usb_device_id("USB\\ROOT_HUB30\\4&101DA248&0&0")
    assert not setupapi.is_usb_device_id("USBSTOR\\DISK&VEN_SANDISK&PROD_ULTRA\\4C530001230529115292&0")


def _tree(monkeypatch, parents: dict):
    ids = {i: name for i, name in enumerate(parents)}
    up = {i: (list(parents).index(parents[name]) if parents[name] else None) for i, name in ids.items()}

    def cm_parent(out, devinst, _flags):
        p = up.get(devinst)
        if p is None:
            return 1
        out._obj.value = p
        return 0
    monkeypatch.setattr(setupapi, "CM_Get_Parent", cm_parent)
    monkeypatch.setattr(setupapi, "_device_id", lambda i: ids[i])
    monkeypatch.setattr(setupapi, "_string_property",
                        lambda i, key: {setupapi.DEVPKEY_Device_BusReportedDeviceDesc: "Ugreen Storage Device",
                                        setupapi.DEVPKEY_Device_LocationInfo: "Port_#0013.Hub_#0001",
                                        setupapi.DEVPKEY_Device_Service: "UASPStor"}.get(key, ""))
    return list(parents)


def test_usb_device_of_uas_disk(monkeypatch):
    names = _tree(monkeypatch, {"SCSI\\DISK&VEN_INTEL\\6&8C30918&1&000000": UAS, UAS: "USB\\ROOT_HUB30\\X",
                                "USB\\ROOT_HUB30\\X": None})
    info = setupapi.usb_device_of(names.index("SCSI\\DISK&VEN_INTEL\\6&8C30918&1&000000"))
    assert info["instance_id"] == UAS and info["pid"] == "9210" and info["service"] == "UASPStor"
    assert info["location"] == "Port_#0013.Hub_#0001" and info["chain"] == [UAS]


def test_usb_device_of_usb_memory_goes_two_levels_up(monkeypatch):
    stor = "USBSTOR\\DISK&VEN_SANDISK\\4C530001230529115292&0"
    names = _tree(monkeypatch, {stor: USBSTOR_PARENT, USBSTOR_PARENT: "USB\\ROOT_HUB30\\X", "USB\\ROOT_HUB30\\X": None,
                                "DISK0": stor})
    info = setupapi.usb_device_of(names.index("DISK0"))
    assert info["instance_id"] == USBSTOR_PARENT and info["chain"] == [stor, USBSTOR_PARENT]


def test_internal_disk_has_no_usb_device(monkeypatch):
    names = _tree(monkeypatch, {"SCSI\\DISK&VEN_NVME\\4&1": "PCI\\VEN_8086&DEV_A77F\\3&1", "PCI\\VEN_8086&DEV_A77F\\3&1": None})
    assert setupapi.usb_device_of(names.index("SCSI\\DISK&VEN_NVME\\4&1")) == {}


USB = {"instance_id": UAS, "vid": "0BDA", "pid": "9210", "serial": "MSFT30012938051AA3", "serial_from_device": True,
       "description": "Ugreen Storage Device", "location": "Port_#0013.Hub_#0001", "service": "UASPStor"}


def test_usb_rows():
    rows = dict(en.usb_rows(USB))
    assert rows[en.tr("USB 機器のインスタンスID")] == UAS and rows["USB VID / PID"] == "0BDA / 9210"
    assert rows[en.tr("USB シリアル（Windows の記録）")] == "MSFT30012938051AA3"
    gen = dict(en.usb_rows(dict(USB, serial="5&2A&0&2", serial_from_device=False)))
    assert gen[en.tr("USB シリアル（Windows の記録）")].startswith("5&2A&0&2" + en.tr("（機器がシリアルを報告しない")[:3])
    assert en.usb_rows({}) == [] and en.usb_rows(None) == []


def test_usb_lines_in_physical_and_rescue_logs():
    from simager.acqlog.report import text_report
    from simager.rescue.job import text_report as rescue_report
    src = {"kind": "disk", "label": "x", "usb": USB}
    assert UAS in text_report({"spec": {"source": src, "output": {}}})
    assert UAS in rescue_report({"spec": {"source": src}})
    vol = {"kind": "volume", "usb_devices": [USB]}
    assert "Port_#0013.Hub_#0001" in text_report({"spec": {"source": vol, "output": {}}})
    assert UAS not in text_report({"spec": {"source": {"kind": "disk"}, "output": {}}})


def test_unmounted_partitions_are_checked_by_signature(monkeypatch):
    head = {1048576: b"\xeb\x58\x90-FVE-FS-" + b"\0" * 500, 2097152: b"\xeb\x52\x90NTFS    " + b"\0" * 500}
    monkeypatch.setattr(bitlocker, "_read_first_sector", lambda path, off=0, size=4096: (head.get(off), 0))
    d = SimpleNamespace(path="\\\\.\\PhysicalDrive1", partitions=[{"number": 1, "offset": 1048576},
                                                                 {"number": 2, "offset": 2097152}])
    assert bitlocker.unmounted_partitions(d) == [1]


def test_disk_bitlocker_text_for_offline_disk():
    from simager.gui.main_window import disk_bitlocker_text, tr
    d = SimpleNamespace(number=1, bitlocker_partitions=[2])
    assert disk_bitlocker_text(d, []).startswith(tr("暗号化パーティションあり: {parts}", parts="#2")[:10])
    assert disk_bitlocker_text(SimpleNamespace(number=1, bitlocker_partitions=[]), []) == tr("検出なし")
    vol = SimpleNamespace(disk_numbers=[1], bitlocker={"encrypted": True})
    assert disk_bitlocker_text(d, [vol]).startswith(tr("暗号化ボリュームあり")[:6])


@pytest.mark.skipif(sys.platform != "win32", reason="Windows device tree")
def test_real_disks_report_usb_device_only_for_usb():
    for d in en.list_disks():
        if d.bus_type == "USB":
            assert d.usb.get("instance_id", "").upper().startswith("USB\\VID_")
        elif d.bus_type in ("NVMe", "SATA"):
            assert d.usb == {}


def test_device_text_is_read_within_the_reported_size():
    import ctypes

    from simager.winapi import setupapi as sa

    def filler(data, kind=sa.DEVPROP_TYPE_STRING, rc=0, junk=b""):
        def call(buf, got):
            if len(data) > got._obj.value:
                got._obj.value = len(data)
                return 0x1A
            raw = (data + junk)[:len(buf)]
            ctypes.memmove(buf, raw, len(raw))
            got._obj.value = len(data)
            return rc
        return call, (lambda: kind)
    call, kind = filler("Kingston DataTraveler\0".encode("utf-16-le"))
    assert sa.property_text(call, 44, kind) == "Kingston DataTraveler"
    text = "ＵＳＢ ドライブ".encode("utf-16-le")                           # no NUL: must stop at the size
    call, kind = filler(text, junk=b"A\x00B\x00C\x00")
    assert sa.property_text(call, len(text), kind) == "ＵＳＢ ドライブ"
    call, kind = filler("x".encode("utf-16-le"), kind=0x7)
    assert sa.property_text(call, 2, kind) == ""
    grow = "Longer name than first reported\0".encode("utf-16-le")
    call, kind = filler(grow)
    assert sa.property_text(call, 8, kind) == "Longer name than first reported"
