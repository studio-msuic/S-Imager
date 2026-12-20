"""Safety checks against the real Windows environment (no admin rights needed)."""
import os

from simager.device import enumerate as en
from simager.device.identity import DiskFingerprint, recheck_disk
from simager.safety import checks, network
from simager.safety.paths import resolve_location

HERE = os.path.dirname(os.path.abspath(__file__))


def _system_disk():
    return sorted(en.system_disk_numbers())[0]


def test_real_path_resolution_is_local_with_disk():
    loc = resolve_location(HERE)
    assert loc.kind == "local" and loc.disk_numbers and loc.volume_guid


def test_real_nonexistent_path_resolves_like_parent():
    a = resolve_location(HERE)
    b = resolve_location(os.path.join(HERE, "no", "such", "dir", "x.E01"))
    assert a.disk_numbers == b.disk_numbers and a.volume_guid == b.volume_guid


def test_real_localhost_is_loopback():
    assert network.classify_server("localhost")[0] == "loopback"
    assert network.classify_server(os.environ["COMPUTERNAME"])[0] == "loopback"
    assert network.classify_server("127.0.0.1")[0] == "loopback"


def test_real_system_disk_source_blocks_exe_dest_and_loopback():
    n = _system_disk()
    d = en.query_disk(n)
    fp = DiskFingerprint.from_disk(d)
    status, msgs, _ = recheck_disk(fp)
    assert status == "SAME", msgs
    src = checks.SourceSpec("disk", d.display_name, [n], buses=[d.bus_type], identity_status=checks.SAFE)
    rep = checks.run_checks(src, [os.path.join(HERE, "out.E01"), "\\\\localhost\\C$\\out.E01"],
                            checks.standard_work_paths(HERE, HERE))
    by = {(i.category, i.label): i for i in rep.items}
    assert by[("実行ファイル", "実行元ディスク")].status == checks.UNSAFE
    dests = [i for i in rep.items if i.category == "保存先" and i.label.startswith("保存先")]
    assert [i.status for i in dests] == [checks.UNSAFE, checks.UNSAFE]
    assert not rep.can_start
