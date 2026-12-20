"""取得する PC の、動いている間にしか取れない情報（WMI・WTS は偽物で試す）。"""
from simager.device import pcinfo

ROWS = {
    "Win32_ComputerSystem": [{"Name": "PC01", "Domain": "WORKGROUP", "PartOfDomain": False, "UserName": "PC01\\taro",
                              "Manufacturer": "ACME", "Model": "Book 15", "SystemSKUNumber": "SKU1",
                              "TotalPhysicalMemory": "17179869184"}],
    "Win32_ComputerSystemProduct": [{"IdentifyingNumber": "SN-123", "UUID": "1111-2222"}],
    "Win32_BIOS": [{"SerialNumber": "SN-123", "Manufacturer": "AMI", "SMBIOSBIOSVersion": "F1",
                    "ReleaseDate": "20240131000000.000000+000"}],
    "Win32_BaseBoard": [{"Manufacturer": "ACME", "Product": "MB1", "SerialNumber": "MB-9"}],
    "Win32_SystemEnclosure": [{"SerialNumber": "CH-7", "SMBIOSAssetTag": "TAG-5"}],
    "Win32_OperatingSystem": [{"Caption": "Windows 11 Pro", "Version": "10.0.26100",
                               "LastBootUpTime": "20261211112949.500000+540", "LocalDateTime": ""}],
    "Win32_Processor": [{"Name": "CPU X"}],
    "Win32_NetworkAdapter": [{"Index": 1, "Name": "Wi-Fi 6E", "NetConnectionID": "Wi-Fi", "MACAddress": "AA:BB:CC:DD:EE:01",
                              "PhysicalAdapter": True, "NetEnabled": True},
                             {"Index": 2, "Name": "Realtek 2.5GbE", "NetConnectionID": "イーサネット",
                              "MACAddress": "AA:BB:CC:DD:EE:02", "PhysicalAdapter": True, "NetEnabled": False}],
    "Win32_NetworkAdapterConfiguration": [{"Index": 1, "IPAddress": ["192.168.1.5", "fe80::1"], "DHCPEnabled": True,
                                           "DHCPServer": "192.168.1.1", "DefaultIPGateway": ["192.168.1.1"],
                                           "DNSServerSearchOrder": ["192.168.1.1"]}],
    "MSFT_NetConnectionProfile": [{"Name": "HomeAP", "InterfaceAlias": "Wi-Fi", "NetworkCategory": 0}],
    "Win32_NetworkConnection": [{"LocalName": "Z:", "RemoteName": "\\\\nas\\share", "UserName": "taro",
                                 "ConnectionState": "Connected"}],
    "Win32_DiskDrive": [{"Index": 1, "Model": "USB Disk", "SerialNumber": "U1", "Size": "64000000000", "InterfaceType": "USB"},
                        {"Index": 0, "Model": "NVMe SSD", "SerialNumber": "N0", "Size": "1000000000000", "InterfaceType": "SCSI"}],
    "Win32_Process": [{"ProcessId": 4, "ParentProcessId": 0, "Name": "System", "ExecutablePath": None, "CommandLine": None,
                       "CreationDate": "20261211112949.500000+540"},
                      {"ProcessId": 900, "ParentProcessId": 4, "Name": "chat.exe", "ExecutablePath": "C:\\chat.exe",
                       "CommandLine": "\"C:\\chat.exe\" --tray", "CreationDate": "20261213090000.000000+540"}],
    "MSFT_NetTCPConnection": [{"LocalAddress": "0.0.0.0", "LocalPort": 445, "RemoteAddress": "0.0.0.0", "RemotePort": 0,
                               "State": 2, "OwningProcess": 4},
                              {"LocalAddress": "192.168.1.5", "LocalPort": 50000, "RemoteAddress": "203.0.113.9",
                               "RemotePort": 443, "State": 5, "OwningProcess": 900},
                              {"LocalAddress": "0.0.0.0", "LocalPort": 1, "RemoteAddress": "0.0.0.0", "RemotePort": 0,
                               "State": 100, "OwningProcess": 900}],
    "MSFT_NetNeighbor": [{"IPAddress": "192.168.1.1", "LinkLayerAddress": "11-22-33-44-55-66", "State": 5, "InterfaceAlias": "Wi-Fi"},
                         {"IPAddress": "224.0.0.22", "LinkLayerAddress": "01-00-5E-00-00-16", "State": 6, "InterfaceAlias": "Wi-Fi"},
                         {"IPAddress": "192.168.1.9", "LinkLayerAddress": "00-00-00-00-00-00", "State": 0, "InterfaceAlias": "Wi-Fi"}],
}


def fake_query(ns, cls, fields, where):
    if cls == "MSFT_DNSClientCache":
        raise OSError("access denied")
    return ROWS.get(cls, [])


def fake_sessions():
    return [{"id": 0, "station": "Services", "state": 4, "user": "", "domain": ""},
            {"id": 1, "station": "Console", "state": 0, "user": "taro", "domain": "PC01"}]


def test_applies_only_to_this_pcs_internal_disks():
    assert pcinfo.applies({"kind": "disk", "bus_type": "NVMe"})
    assert pcinfo.applies({"kind": "disk", "bus_type": "USB", "system": True})
    assert not pcinfo.applies({"kind": "disk", "bus_type": "USB"})
    assert not pcinfo.applies({"kind": "disk", "bus_type": "SATA", "removable": True})
    assert not pcinfo.applies({"kind": "disk", "bus_type": "FileBackedVirtual"})
    assert pcinfo.applies({"kind": "volume", "buses": ["NVMe", "SATA"]})
    assert not pcinfo.applies({"kind": "volume", "buses": ["NVMe", "USB"]})
    assert not pcinfo.applies({"kind": "image"})
    assert not pcinfo.applies({"kind": "disk"})


def test_collect_keeps_going_when_one_query_fails():
    info = pcinfo.collect(fake_query, fake_sessions)
    assert info["product"][0]["IdentifyingNumber"] == "SN-123"
    assert info["dns"] == [] and "access denied" in info["errors"]["dns"]
    assert len(info["sessions"]) == 2


def test_report_lines():
    text = "\n".join(pcinfo.report_lines(pcinfo.collect(fake_query, fake_sessions)))
    assert text.startswith("[取得した PC（動いている間にしか取れない情報）]")
    for s in ("SN-123", "1111-2222", "MB-9", "CH-7", "TAG-5", "ACME / Book 15",
              "MAC AA:BB:CC:DD:EE:01  物理  接続中", "MAC AA:BB:CC:DD:EE:02  物理  未接続・無効",
              "IP 192.168.1.5, fe80::1  DHCP 有効（サーバー 192.168.1.1）", "Wi-Fi: HomeAP", "Z: -> \\\\nas\\share",
              "PC01\\taro  Console  Active", "17,179,869,184 bytes",
              "2026-12-11 11:29:49 +0900 (UTC 2026-12-11 02:29:49)",
              "Listen  0.0.0.0:445  PID 4 System", "Established  192.168.1.5:50000 -> 203.0.113.9:443  PID 900 chat.exe",
              "192.168.1.1  11-22-33-44-55-66  Reachable", "\"C:\\chat.exe\" --tray",
              "（dns は取得できませんでした: access denied）"):
        assert s in text, s
    assert text.index("PhysicalDrive0") < text.index("PhysicalDrive1")
    assert "Bound" not in text and "224.0.0.22" not in text and "192.168.1.9" not in text
    assert "サインイン中のセッション（1 件）" in text


def test_wmi_time():
    assert pcinfo.wmi_time("20261213090000.000000+540") == "2026-12-13 09:00:00 +0900 (UTC 2026-12-13 00:00:00)"
    assert pcinfo.wmi_time(None) == "-"
    assert pcinfo.wmi_time("bad") == "bad"


def test_text_report_puts_pc_section_last():
    from simager.acqlog.report import text_report
    r = {"app": "S-Imager", "version": "0.1.0", "status": "COMPLETE", "spec": {"source": {"kind": "disk"}, "output": {}},
         "messages": ["10:00:00 x"], "pc_info": pcinfo.collect(fake_query, fake_sessions)}
    text = text_report(r)
    assert text.index("[メッセージ]") < text.index("[取得した PC") and "SN-123" in text
    r.pop("pc_info")
    assert "[取得した PC" not in text_report(r)


def test_memory_report_puts_pc_section_last():
    from simager.memory.job import text_report
    r = {"status": "COMPLETE", "messages": ["10:00:00 x"], "spec": {},
         "pc_info": pcinfo.collect(fake_query, fake_sessions)}
    text = text_report(r)
    assert text.index("[メッセージ]") < text.index("[取得した PC") and "AA:BB:CC:DD:EE:01" in text


def test_physical_job_records_pc_after_disk(image_file, tmp_path, monkeypatch):
    """ディスクのイメージを確定した後に PC の情報と時刻サーバー。取得前には何もしない。"""
    from simager.device import ntp
    from simager.engine.job import Job
    from test_job_end_to_end import make_spec
    order = []
    monkeypatch.setattr(pcinfo, "applies", lambda s: True)
    monkeypatch.setattr(pcinfo, "collect", lambda: order.append("pc") or {"disks": [], "adapters": [], "processes": []})
    monkeypatch.setattr(ntp, "check", lambda: order.append("ntp") or {"server": "ntp.nict.jp", "offset_seconds": -1.0,
                                                                     "delay_seconds": 0.01})

    def emit(e):
        if e.get("type") == "stage":
            order.append(e["stage"])
        elif e.get("type") == "acquired":
            order.append("acquired")
    r = Job(make_spec(image_file(4 << 20), tmp_path, "RAW"), emit).run()
    assert r["status"] == "COMPLETE", r["messages"]
    assert order.index("acquire") < order.index("finalize") < order.index("acquired") < order.index("pc") < order.index("ntp") < order.index("verify")
    assert order.count("pc") == 1 and r["ntp"]["server"] == "ntp.nict.jp"
    text = open(r["log_files"][1], encoding="utf-8-sig").read()
    assert "時刻サーバー     : ntp.nict.jp" in text and "[取得した PC" in text


def test_no_pc_info_when_not_this_pc(image_file, tmp_path, monkeypatch):
    from simager.engine.job import Job
    from test_job_end_to_end import make_spec
    called = []
    monkeypatch.setattr(pcinfo, "collect", lambda: called.append(1) or {})
    r = Job(make_spec(image_file(4 << 20), tmp_path, "RAW"), lambda e: None).run()
    assert r["status"] == "COMPLETE" and not called and "pc_info" not in r and "ntp" not in r
