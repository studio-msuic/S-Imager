import struct

from simager.device import smart


def nvme_log(cw=0, temp_k=315, spare=100, thr=5, used=9, media=0, hours=13352):
    b = bytearray(512)
    b[0] = cw
    struct.pack_into("<H", b, 1, temp_k)
    b[3], b[4], b[5] = spare, thr, used
    struct.pack_into("<QQ", b, 32, 578226000, 0)
    struct.pack_into("<QQ", b, 128, hours, 0)
    struct.pack_into("<QQ", b, 160, media, 0)
    struct.pack_into("<8H", b, 200, 315, 320, 0, 0, 0, 0, 0, 0)
    return bytes(b)


def ata_table(entries):
    b = bytearray(512)
    for i, (aid, flags, cur, worst, raw) in enumerate(entries):
        off = 2 + i * 12
        b[off] = aid
        struct.pack_into("<H", b, off + 1, flags)
        b[off + 3], b[off + 4] = cur, worst
        b[off + 5:off + 11] = raw.to_bytes(6, "little")
    return bytes(b)


def thresholds(pairs):
    b = bytearray(512)
    for i, (aid, t) in enumerate(pairs):
        b[2 + i * 12], b[2 + i * 12 + 1] = aid, t
    return bytes(b)


def levels(items):
    return {i["key"]: i["level"] for i in items}


def test_nvme_healthy():
    h = smart.parse_nvme_health(nvme_log())
    assert h["temperature_k"] == 315 and h["power_on_hours"] == 13352 and h["temperature_sensors_k"] == [315, 320]
    items = smart.nvme_items(h)
    assert smart.overall(items) == smart.OK
    lv = levels(items)
    assert lv["temperature"] == smart.OK
    assert next(i for i in items if i["key"] == "temperature")["value"] == "42 °C"
    assert next(i for i in items if i["key"] == "data_units_read")["value"] == "296.05 TB"


def test_nvme_warnings():
    items = smart.nvme_items(smart.parse_nvme_health(nvme_log(cw=0b1001, spare=3, thr=10, used=95, media=2, temp_k=350)))
    lv = levels(items)
    assert lv["critical_warning"] == smart.BAD
    assert lv["available_spare"] == smart.BAD
    assert lv["percentage_used"] == smart.WARN
    assert lv["media_errors"] == smart.WARN
    assert lv["temperature"] == smart.WARN
    crit = next(i for i in items if i["key"] == "critical_warning")
    assert crit["raw"] == "0x09" and " / " in crit["value"]
    assert smart.overall(items) == smart.BAD


def test_ata_attributes_and_levels():
    data = ata_table([(5, 0x33, 100, 100, 8), (9, 0x32, 90, 90, 12345), (194, 0x22, 40, 30, 0x0014_0000_0024),
                      (197, 0x12, 100, 100, 0), (198, 0x10, 100, 100, 1), (1, 0x0F, 30, 30, 0)])
    attrs = smart.parse_ata_attributes(data, thresholds([(5, 10), (1, 51)]))
    by = {a["id"]: a for a in attrs}
    assert [a["id"] for a in attrs] == [5, 9, 194, 197, 198, 1]
    assert by[5]["threshold"] == 10 and by[9]["threshold"] is None
    assert smart.ata_level(by[5]) == smart.WARN
    assert smart.ata_level(by[197]) == smart.OK
    assert smart.ata_level(by[198]) == smart.BAD
    assert smart.ata_level(by[1]) == smart.BAD  # pre-failure attribute at/below its threshold
    items = {i["key"]: i for i in smart.ata_items(attrs)}
    assert items["ata_194"]["value"] == "36 °C"
    assert items["ata_9"]["raw"] == 12345


def test_ata_upper_raw_bytes_ignored_for_counts():
    a = smart.parse_ata_attributes(ata_table([(5, 0x33, 100, 100, 0x0001_0000_0000)]))[0]
    assert smart.ata_level(a) == smart.OK


def test_reliability_items():
    items = smart.reliability_items({"Temperature": 41, "PowerOnHours": 100, "ReadErrorsUncorrected": 3, "Wear": 100})
    lv = levels(items)
    assert lv["rc_ReadErrorsUncorrected"] == smart.WARN and lv["rc_Wear"] == smart.BAD and lv["rc_Temperature"] == smart.OK


def test_overall_predict_failure_wins():
    assert smart.overall([], predict_failure=True) == smart.BAD
    assert smart.overall([]) == smart.OK


def test_trim_parsers():
    lbp = bytearray(40)
    lbp[8] = 0b11
    struct.pack_into("<II", lbp, 32, 0xFFFFFFFF, 256)
    p = smart.parse_lb_provisioning(bytes(lbp))
    assert p["thin_provisioning"] and p["read_zeros"] and p["max_unmap_lba_count"] == 0xFFFFFFFF
    assert smart.parse_nvme_dlfeat(0x09) == "zeros"
    assert smart.parse_nvme_dlfeat(0x02) == "ones"
    assert smart.parse_nvme_dlfeat(0x08) == "unknown"
    ident = bytearray(512)
    struct.pack_into("<H", ident, 69 * 2, (1 << 14) | (1 << 5))
    struct.pack_into("<H", ident, 169 * 2, 1)
    a = smart.parse_ata_identify_trim(bytes(ident))
    assert a == {"trim_supported": True, "drat": True, "rzat": True, "deallocated_read": "zeros"}


def test_trim_text():
    assert smart.trim_text(None) == "TRIM: " + smart.tr("不明")
    assert smart.trim_text({"trim_enabled": False}) == "TRIM: " + smart.tr("無効または非対応")
    t = smart.trim_text({"trim_enabled": True, "deallocated_read": "zeros"})
    assert t.startswith("TRIM: " + smart.tr("有効")) and smart.DEALLOC_READ["zeros"] in t
    lines = smart.trim_lines({"trim_enabled": True, "nvme_dlfeat": 9, "os_delete_notify": {"NTFS": True}, "errors": []})
    assert any("0x09" in x for x in lines) and any("NTFS" in x for x in lines)


def test_source_disks():
    disk = {"kind": "disk", "bus_type": "NVMe", "fingerprint": {"number": 2, "instance_id": "X", "serial": "S"}}
    assert smart.source_disks(disk) == [{"number": 2, "instance_id": "X", "bus_type": "NVMe", "serial": "S"}]
    vol = {"kind": "volume", "buses": ["SATA", "USB"],
           "member_fingerprints": [{"number": 0, "instance_id": "A"}, {"number": 3, "instance_id": "B"}]}
    assert [(d["number"], d["bus_type"]) for d in smart.source_disks(vol)] == [(0, "SATA"), (3, "USB")]
    assert smart.source_disks({"kind": "image"}) == []


def _patch(monkeypatch, admin, nvme=None, fp=None, rc=None):
    monkeypatch.setattr(smart.k, "is_admin", lambda: admin)
    monkeypatch.setattr(smart, "read_trim", lambda n, b: {"trim_enabled": True, "errors": []})

    def fail(*_a):
        raise OSError("not available")
    monkeypatch.setattr(smart, "read_nvme", (lambda n: nvme) if nvme else fail)
    monkeypatch.setattr(smart, "read_failure_predict", lambda i: fp)
    monkeypatch.setattr(smart, "read_reliability", lambda n: rc)


def test_read_disk_non_admin_sata(monkeypatch):
    _patch(monkeypatch, admin=False)
    st = smart.read_disk({"number": 1, "bus_type": "SATA"})
    assert not st["available"] and st["summary"] == smart.tr("管理者として起動すると表示されます")
    assert st["trim"]["trim_enabled"]


def test_read_disk_admin_usb_nothing(monkeypatch):
    _patch(monkeypatch, admin=True)
    st = smart.read_disk({"number": 1, "bus_type": "USB", "instance_id": "USBSTOR\\X"})
    assert st["summary"] == smart.tr("この接続では SMART 情報を取得できません") and len(st["reasons"]) == 2


def test_read_disk_virtual(monkeypatch):
    _patch(monkeypatch, admin=True)
    st = smart.read_disk({"number": 4, "bus_type": "FileBackedVirtual"})
    assert st["summary"] == smart.tr("この種類のディスクには SMART 情報がありません")


def test_read_disk_nvme_non_admin(monkeypatch):
    _patch(monkeypatch, admin=False, nvme=smart.parse_nvme_health(nvme_log()))
    st = smart.read_disk({"number": 0, "bus_type": "NVMe"})
    assert st["available"] and st["health"] == smart.OK and len(st["methods"]) == 1


def test_read_disk_admin_sata_predict_failure(monkeypatch):
    attrs = smart.parse_ata_attributes(ata_table([(5, 0x33, 100, 100, 0), (197, 0x12, 100, 100, 4)]))
    _patch(monkeypatch, admin=True, fp={"predict_failure": True, "attributes": attrs},
           rc={"Temperature": 38, "PowerOnHours": 5000})
    st = smart.read_disk({"number": 1, "bus_type": "SATA", "instance_id": "SCSI\\DISK&VEN_\\4&1&0&000000"})
    assert st["health"] == smart.BAD and st["items"][0]["key"] == "predict_failure"
    keys = [i["key"] for i in st["items"]]
    assert "ata_197" in keys and "rc_PowerOnHours" in keys
    text = "\n".join(smart.report_lines(st))
    assert "197" in text and "[SMART]" in smart.tr("[SMART]") + text


def test_instance_match():
    assert smart._instance_matches("SCSI\\Disk&Ven_A\\4&1&0&000000_0", "SCSI\\DISK&VEN_A\\4&1&0&000000")
    assert not smart._instance_matches("SCSI\\Disk&Ven_A\\4&1&0&000001_0", "SCSI\\DISK&VEN_A\\4&1&0&000000")
    assert not smart._instance_matches("anything", "")


def test_timeout(monkeypatch):
    import threading
    ev = threading.Event()
    monkeypatch.setattr(smart, "read_disk", lambda d: ev.wait(5) or {})
    st = smart.read_disk_with_timeout({"number": 7}, timeout=0.2)
    ev.set()
    assert st["disk"] == 7 and not st["available"]


def test_short_text_prefers_warnings():
    st = {"items": smart.nvme_items(smart.parse_nvme_health(nvme_log(media=1)))}
    s = smart.short_text(st)
    assert s.startswith(smart.LEVEL_MARK[smart.WARN])


def test_usb_zero_reliability_is_no_data(monkeypatch):
    _patch(monkeypatch, admin=True, rc={"Temperature": 0, "TemperatureMax": 0, "Wear": 0, "ReadLatencyMax": 594})
    st = smart.read_disk({"number": 1, "bus_type": "USB", "instance_id": "SCSI\\DISK&VEN_INTEL"})
    assert not st["available"] and st["health"] is None
    assert st["summary"] == smart.tr("この接続では SMART 情報を取得できません")
    assert st["reliability"]["ReadLatencyMax"] == 594


def test_nvme_uses_health_log_not_wmi_tables(monkeypatch):
    attrs = smart.parse_ata_attributes(ata_table([(5, 0x00, 91, 0, 0), (190, 0x00, 57, 57, 43)]))
    _patch(monkeypatch, admin=True, nvme=smart.parse_nvme_health(nvme_log()),
           fp={"predict_failure": False, "attributes": attrs}, rc={"Temperature": 60, "TemperatureMax": 0, "Wear": 0})
    st = smart.read_disk({"number": 0, "bus_type": "NVMe", "instance_id": "SCSI\\DISK&VEN_NVME"})
    assert st["attributes"] == [] and [a["id"] for a in st["wmi_nvme_attributes"]] == [5, 190]
    keys = [i["key"] for i in st["items"]]
    assert not any(k_.startswith(("ata_", "rc_")) for k_ in keys) and "predict_failure" in keys
    assert next(i for i in st["items"] if i["key"] == "temperature")["value"] == "42 °C"
    assert st["reliability"]["Temperature"] == 60 and st["health"] == smart.OK


def test_raid_bus_single_nvme_is_read(monkeypatch):
    _patch(monkeypatch, admin=False, nvme=smart.parse_nvme_health(nvme_log()))
    st = smart.read_disk({"number": 0, "bus_type": "RAID"})
    assert st["available"] and st["health"] == smart.OK and "nvme" in st


def test_raid_bus_without_answers(monkeypatch):
    _patch(monkeypatch, admin=True)
    st = smart.read_disk({"number": 0, "bus_type": "RAID", "instance_id": "RAID_X"})
    assert st["summary"] == smart.tr("この接続では SMART 情報を取得できません")
    assert not any(smart.tr("接続方式 {bus} は SMART の対象外です", bus="RAID") == r for r in st["reasons"])


def test_trim_probes_by_bus(monkeypatch):
    calls = []

    def fake_protocol(h, protocol, data_type, value, sub, length):
        calls.append(protocol)
        if protocol == smart.ProtocolTypeNvme:
            raise OSError("not nvme")
        ident = bytearray(512)
        struct.pack_into("<H", ident, 69 * 2, 1 << 5)
        struct.pack_into("<H", ident, 169 * 2, 1)
        return bytes(ident)
    monkeypatch.setattr(smart.k, "open_query_handle", lambda p: 1)
    monkeypatch.setattr(smart.k, "close", lambda h: None)
    monkeypatch.setattr(smart.k, "ioctl", lambda *a, **kw: bytes(64))
    monkeypatch.setattr(smart, "_protocol_data", fake_protocol)
    monkeypatch.setattr(smart, "_os_delete_notify", lambda: {})
    t = smart.read_trim(0, "RAID")
    assert calls == [smart.ProtocolTypeNvme, smart.ProtocolTypeAta]
    assert t["ata"]["rzat"] and t["deallocated_read"] == "zeros"
    calls.clear()
    smart.read_trim(0, "SATA")
    assert calls == [smart.ProtocolTypeAta]
    calls.clear()
    smart.read_trim(0, "USB")
    assert calls == []


def test_reliability_zero_temperature_skipped():
    labels = [i["key"] for i in smart.reliability_items({"Temperature": 0, "TemperatureMax": 0, "PowerOnHours": 5})]
    assert labels == ["rc_PowerOnHours"]


def test_all_zero_reliability_counters_are_no_data(monkeypatch):
    zeros = {"Temperature": 0, "TemperatureMax": 0, "Wear": 0, "PowerOnHours": 0, "StartStopCycleCount": 0,
             "ReadErrorsUncorrected": 0, "ReadErrorsTotal": 0, "ReadErrorsCorrected": 0,
             "WriteErrorsUncorrected": 0, "WriteErrorsTotal": 0}
    assert not smart.reliability_meaningful(zeros)
    assert smart.reliability_meaningful(dict(zeros, PowerOnHours=12))
    assert smart.reliability_meaningful(dict(zeros, ReadErrorsUncorrected=3))
    _patch(monkeypatch, admin=True, rc=zeros)
    st = smart.read_disk({"number": 1, "bus_type": "USB", "instance_id": "USBSTOR\\X"})
    assert st["summary"] == smart.tr("この接続では SMART 情報を取得できません")
    assert any("有効な値なし" in r for r in st["reasons"])
