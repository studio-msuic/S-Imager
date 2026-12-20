"""Chapter 20.1 scenarios A-M on a simulated disk topology.

PhysicalDrive1: E:\\ (tool EXE)  F:\\ (data)
PhysicalDrive2: G:\\
PhysicalDrive3 + PhysicalDrive4: S:\\ (spanned / dynamic volume)
PhysicalDrive5: iSCSI disk
\\\\nas01\\case  : independent file server
\\\\localhost\\pub, \\\\THISPC\\pub : loopback share exported from F:\\pub
"""
import pytest

from simager.device.identity import DiskFingerprint, compare
from simager.safety import checks
from simager.safety.paths import Location
from simager.safety.runtime import RuntimePath

VOLS = {"E:": [1], "F:": [1], "G:": [2], "S:": [3, 4], "H:": [5]}


class FakeResolver(checks.Resolver):
    def __init__(self, exe="E:\\tool\\S-Imager.exe"):
        self.exe = exe

    def resolve(self, path):
        p = path.replace("/", "\\")
        if p.startswith("\\\\"):
            parts = p.lstrip("\\").split("\\")
            return Location(path=p, kind="network", unc_path=p, unc_server=parts[0], unc_share=parts[1])
        drive = p[:2].upper()
        if drive in VOLS:
            return Location(path=p, kind="local", disk_numbers=list(VOLS[drive]))
        return Location(path=p, kind="unknown", errors=["no such drive"])

    def classify_server(self, server):
        s = server.lower()
        if s in ("localhost", "thispc", "127.0.0.1"):
            return "loopback", "this pc"
        if s == "nas01":
            return "remote", "remote"
        return "unknown", "unresolvable"

    def share_local_path(self, share):
        return ({"pub": "F:\\pub", "C$": "C:\\"}.get(share), "fake")

    def runtime_paths(self):
        return [RuntimePath("exe", self.exe, "app"), RuntimePath("dll", "G:\\Windows\\kernel32.dll", "os")]

    def is_admin(self):
        return True


def disk_src(nums, bus="SATA", identity=checks.SAFE):
    return checks.SourceSpec("disk", "test", list(nums), buses=[bus], identity_status=identity)


WORK = {"作業フォルダ": "G:\\work", "ログ保存先": "G:\\logs", "一時": "G:\\work\\tmp"}


def item(rep, category, label=None):
    return next(i for i in rep.items if i.category == category and (label is None or i.label == label))


def test_A_exe_same_partition_as_source_volume():
    src = checks.SourceSpec("volume", "E:", [1], buses=["SATA"], identity_status=checks.SAFE)
    rep = checks.run_checks(src, ["G:\\out\\x.E01"], WORK, FakeResolver())
    assert item(rep, "実行ファイル").status == checks.UNSAFE
    assert not rep.can_start


def test_B_exe_other_partition_same_disk():
    src = checks.SourceSpec("volume", "F:", [1], buses=["SATA"], identity_status=checks.SAFE)
    rep = checks.run_checks(src, ["G:\\out\\x.E01"], WORK, FakeResolver())
    assert item(rep, "実行ファイル").status == checks.UNSAFE
    assert rep.overall == checks.UNSAFE


def test_C_exe_on_other_disk():
    rep = checks.run_checks(disk_src([2]), ["F:\\out\\x.E01"], {"作業フォルダ": "E:\\w"}, FakeResolver())
    assert item(rep, "実行ファイル").status == checks.SAFE
    assert rep.can_start


def test_D_destination_same_disk():
    rep = checks.run_checks(disk_src([2]), ["G:\\out\\x.E01"], {"作業フォルダ": "E:\\w"}, FakeResolver())
    assert item(rep, "保存先").status == checks.UNSAFE
    assert not rep.can_start


def test_E_destination_other_partition_same_disk():
    src = checks.SourceSpec("volume", "F:", [1], buses=["SATA"], identity_status=checks.SAFE)
    rep = checks.run_checks(src, ["E:\\out\\x.E01"], WORK, FakeResolver(exe="G:\\tool\\a.exe"))
    assert item(rep, "保存先").status == checks.UNSAFE


def test_E2_nonexistent_destination_dir_same_result():
    src = disk_src([2])
    a = checks.classify_path(FakeResolver(), "G:\\exists", src)[0]
    b = checks.classify_path(FakeResolver(), "G:\\does\\not\\exist\\yet", src)[0]
    assert a == b == checks.UNSAFE


def test_F_destination_other_disk():
    rep = checks.run_checks(disk_src([2]), ["F:\\out\\x.E01"], {"作業フォルダ": "F:\\w"}, FakeResolver())
    assert item(rep, "保存先").status == checks.SAFE
    assert rep.can_start


def test_G_temp_on_source_disk():
    work = {"作業フォルダ": "F:\\w", "環境変数 TEMP": "G:\\Temp"}
    rep = checks.run_checks(disk_src([2]), ["F:\\out\\x.E01"], work, FakeResolver())
    assert item(rep, "作業領域", "環境変数 TEMP").status == checks.UNSAFE
    assert not rep.can_start


def _fp(**kw):
    base = dict(number=2, path="\\\\.\\PhysicalDrive2", interface_path="\\\\?\\scsi#disk#x", instance_id="i",
                model="M", vendor="V", serial="SN1", unique_id_digest="U1", size=1000, logical_sector_size=512,
                physical_sector_size=4096, partition_style="GPT", disk_id="G", partitions=[(1, 2, "p")])
    base.update(kw)
    return DiskFingerprint(**base)


def test_H_disk_number_changed_is_detected():
    diffs = compare(_fp(), _fp(number=3, path="\\\\.\\PhysicalDrive3"))
    assert any("ディスク番号" in d for d in diffs)
    rep = checks.run_checks(disk_src([3], identity=checks.UNSAFE), ["F:\\o\\x.E01"], {"w": "E:\\w"}, FakeResolver())
    assert not rep.can_start


def test_I_identity_mismatch():
    diffs = compare(_fp(), _fp(serial="OTHER"))
    assert diffs and "serial" in diffs[0]
    rep = checks.run_checks(disk_src([2], identity=checks.UNSAFE), ["F:\\o\\x.E01"], {"w": "E:\\w"}, FakeResolver())
    assert item(rep, "取得元", "媒体の同一性").status == checks.UNSAFE


def test_J_unidentifiable_disk():
    ok, why = _fp(serial="", unique_id_digest="").identifiable()
    assert not ok and why
    rep = checks.run_checks(disk_src([2], identity=checks.UNKNOWN), ["F:\\o\\x.E01"], {"w": "E:\\w"}, FakeResolver())
    assert item(rep, "取得元", "媒体の同一性").status == checks.UNKNOWN
    assert not rep.can_start


def test_K_spanned_volume_checks_all_member_disks():
    src = checks.SourceSpec("volume", "S:", [3, 4], buses=["SATA"], identity_status=checks.SAFE)
    # destination on disk 4 only (member of the span)
    VOLS["T:"] = [4]
    try:
        rep = checks.run_checks(src, ["T:\\out\\x.E01"], {"w": "E:\\w"}, FakeResolver())
        assert item(rep, "保存先").status == checks.UNSAFE
        rep2 = checks.run_checks(src, ["G:\\out\\x.E01"], {"w": "E:\\w"}, FakeResolver())
        assert rep2.can_start
    finally:
        del VOLS["T:"]


def test_L_unc_remote_server_is_separate_category():
    rep = checks.run_checks(disk_src([2]), ["\\\\nas01\\case\\x.E01"], {"w": "E:\\w"}, FakeResolver())
    it = item(rep, "保存先")
    assert it.status == checks.SAFE and "リモート" in it.message
    assert any("UNC" in n for n in it.notes)


def test_L2_unresolvable_server_blocks():
    rep = checks.run_checks(disk_src([2]), ["\\\\ghost\\case\\x.E01"], {"w": "E:\\w"}, FakeResolver())
    assert item(rep, "保存先").status == checks.UNKNOWN
    assert not rep.can_start


def test_L3_remote_but_source_is_iscsi():
    rep = checks.run_checks(disk_src([5], bus="iSCSI"), ["\\\\nas01\\case\\x.E01"], {"w": "E:\\w"}, FakeResolver())
    assert item(rep, "保存先").status == checks.UNKNOWN


@pytest.mark.parametrize("server", ["localhost", "THISPC", "127.0.0.1"])
def test_M_loopback_share_of_source_disk_is_not_safe(server):
    # \\server\pub is exported from F:\pub which is on PhysicalDrive1 (the source)
    src = checks.SourceSpec("disk", "d1", [1], buses=["SATA"], identity_status=checks.SAFE)
    rep = checks.run_checks(src, [f"\\\\{server}\\pub\\x.E01"], {"w": "G:\\w"}, FakeResolver(exe="G:\\t\\a.exe"))
    assert item(rep, "保存先").status == checks.UNSAFE


def test_M2_loopback_share_unmappable_is_unknown():
    rep = checks.run_checks(disk_src([2]), ["\\\\localhost\\hidden\\x.E01"], {"w": "E:\\w"}, FakeResolver())
    assert item(rep, "保存先").status == checks.UNKNOWN


def test_unknown_path_never_safe():
    rep = checks.run_checks(disk_src([2]), ["Q:\\x.E01"], {"w": "E:\\w"}, FakeResolver())
    assert item(rep, "保存先").status == checks.UNKNOWN
    assert rep.overall == checks.UNKNOWN and not rep.can_start


def test_non_admin_blocks_device_acquisition():
    class NoAdmin(FakeResolver):
        def is_admin(self):
            return False
    rep = checks.run_checks(disk_src([2]), ["F:\\o\\x.E01"], {"w": "E:\\w"}, NoAdmin())
    assert not rep.can_start


def test_os_modules_on_source_are_reported_not_blocking():
    rep = checks.run_checks(disk_src([2]), ["F:\\o\\x.E01"], {"w": "E:\\w"}, FakeResolver())
    it = item(rep, "実行ファイル")
    assert it.status == checks.SAFE and any("OS/外部モジュール" in n for n in it.notes)


def test_app_disk_numbers_for_source_list():
    assert checks.app_disk_numbers(FakeResolver()) == {1}
    assert checks.app_disk_numbers(FakeResolver(r"S:\tool\S-Imager.exe")) == {3, 4}
    assert checks.app_disk_numbers(FakeResolver(r"\\nas01\case\S-Imager.exe")) == set()
    assert checks.app_disk_numbers(FakeResolver(r"Q:\S-Imager.exe")) == set()


class VhdResolver(FakeResolver):
    def __init__(self, hosts, **kw):
        super().__init__(**kw)
        self.hosts = hosts

    def vhd_hosts(self, disk_numbers):
        if isinstance(self.hosts, OSError):
            raise self.hosts
        return self.hosts


def vhd_src(kind="disk"):
    return checks.SourceSpec(kind, "vhdx", [7], buses=["FileBackedVirtual"], identity_status=checks.SAFE)


def test_mounted_vhdx_on_local_disk_can_go_to_nas():
    res = VhdResolver([{"path": "\\cases\\a.vhdx", "disk_numbers": [2], "buses": ["SATA"]}])
    rep = checks.run_checks(vhd_src(), ["\\\\nas01\\case\\x.E01"], {"w": "G:\\w"}, res)
    dest = item(rep, "保存先")
    assert dest.status == checks.SAFE and "実体ファイルはこの PC のディスク上" in dest.message
    assert any("a.vhdx" in n and "PhysicalDrive2" in n for n in dest.notes)


@pytest.mark.parametrize("hosts", [
    [],
    OSError(5, "denied"),
    [{"path": "\\a.vhdx", "disk_numbers": [], "buses": []}],
    [{"path": "\\a.vhdx", "disk_numbers": [5], "buses": ["iSCSI"]}],
    [{"path": "\\a.vhdx", "disk_numbers": [8], "buses": ["FileBackedVirtual"]}],
])
def test_mounted_vhdx_to_nas_stays_blocked_when_file_location_is_unclear(hosts):
    rep = checks.run_checks(vhd_src(), ["\\\\nas01\\case\\x.E01"], {"w": "G:\\w"}, VhdResolver(hosts))
    assert item(rep, "保存先").status == checks.UNKNOWN and not rep.can_start


def test_nested_vhdx_resolved_down_to_local_disk_is_allowed():
    hosts = [{"path": "\\inner.vhdx", "disk_numbers": [8], "buses": ["FileBackedVirtual"]},
             {"path": "\\outer.vhdx", "disk_numbers": [2], "buses": ["SATA"]}]
    rep = checks.run_checks(vhd_src(), ["\\\\nas01\\case\\x.E01"], {"w": "G:\\w"}, VhdResolver(hosts))
    assert item(rep, "保存先").status == checks.SAFE


def test_other_virtual_bus_to_nas_is_still_blocked():
    src = checks.SourceSpec("disk", "v", [7], buses=["Virtual"], identity_status=checks.SAFE)
    res = VhdResolver([{"path": "\\a.vhdx", "disk_numbers": [2], "buses": ["SATA"]}])
    assert item(checks.run_checks(src, ["\\\\nas01\\case\\x.E01"], {"w": "G:\\w"}, res), "保存先").status == checks.UNKNOWN


def test_local_destination_on_disk_holding_the_vhdx_file_says_so():
    res = VhdResolver([{"path": "\\cases\\a.vhdx", "disk_numbers": [2], "buses": ["SATA"]}])
    rep = checks.run_checks(vhd_src(), ["G:\\out\\x.E01"], {"w": "G:\\w"}, res)
    dest = item(rep, "保存先")
    assert dest.status == checks.SAFE and "実体ファイルと同じ物理ディスク（PhysicalDrive2）" in dest.message
