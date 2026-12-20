"""Memory acquisition with a fake driver controller (no service is created, no administrator rights needed)."""
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(__file__))
import fake_pmem  # noqa: E402

from simager import config  # noqa: E402
from simager.engine.job import Job, planned_outputs  # noqa: E402
from simager.memory import job as memjob  # noqa: E402
from simager.memory import pmem  # noqa: E402
from simager.safety import checks  # noqa: E402
from simager.safety.paths import Location  # noqa: E402
from simager.safety.runtime import RuntimePath  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZE = 3 << 20


class Resolver(checks.Resolver):
    """PhysicalDrive0 holds Windows (everything under ``sysdisk``); every other path is on PhysicalDrive1."""

    def __init__(self, sysdisk, admin=True):
        self.sysdisk = os.path.normcase(str(sysdisk))
        self.admin = admin

    def resolve(self, path):
        p = os.path.normcase(os.path.abspath(path))
        return Location(path=path, kind="local", disk_numbers=[0 if p.startswith(self.sysdisk) else 1])

    def runtime_paths(self):
        return [RuntimePath("exe", "E:\\tool\\S-Imager.exe", "app")]

    def is_admin(self):
        return self.admin


@pytest.fixture
def env(tmp_path, monkeypatch):
    sysdisk = tmp_path / "sysdisk"
    (sysdisk / "Windows").mkdir(parents=True)
    monkeypatch.setenv("SystemRoot", str(sysdisk / "Windows"))
    cfg = fake_pmem.Config()
    monkeypatch.setattr(memjob, "make_driver", lambda note: fake_pmem.FakeDriver(cfg, note))
    monkeypatch.setattr(memjob, "service_state", cfg.service_state)
    monkeypatch.setattr(memjob, "device_exists", lambda: False)
    monkeypatch.setattr(memjob, "stale_service", lambda: cfg.registered)
    monkeypatch.setattr(memjob, "remove_stale_service", lambda: setattr(cfg, "registered", False))
    monkeypatch.setattr(memjob, "registry_runs", lambda: list(cfg.runs))
    monkeypatch.setattr(memjob.sysinfo, "total_physical", lambda: SIZE)
    monkeypatch.setattr(memjob, "_dest_volume_info", lambda p: ("NTFS", 100 << 30))
    return {"tmp": tmp_path, "sysdisk": sysdisk, "cfg": cfg, "resolver": Resolver(sysdisk)}


def mem_spec(tmp_path, dest=None, **over):
    spec = {"mode": "memory", "output": {"dest_dir": str(dest or tmp_path / "dest"), "base_name": "RAM01"},
            "hashes": ["md5", "sha256"], "verify": True,
            "case": {"case_number": "C-1", "evidence_number": "E-1", "examiner": "tester", "description": "ram", "notes": ""},
            "work_dir": str(tmp_path / "work"), "log_dir": str(tmp_path / "logs")}
    spec.update(over)
    return spec


def run(env, spec, cancel=None, resolver=None):
    events = []
    r = memjob.MemoryJob(spec, events.append, cancel, resolver or env["resolver"]).run()
    return r, events


def cancel_when_started(cfg):
    cancel = threading.Event()

    def watcher():
        cfg.started.wait(30)
        cancel.set()
    threading.Thread(target=watcher, daemon=True).start()
    return cancel


def slow(cfg):
    cfg.runs = [(0x1000, 0x9E000), (0x100000, 64 << 20)]
    cfg.delay = 0.05


def log_text(r):
    return open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()


def test_complete_with_hashes_and_verification(env):
    tmp, cfg = env["tmp"], env["cfg"]
    data = cfg.image()
    r, events = run(env, mem_spec(tmp))
    assert r["status"] == "COMPLETE", r["messages"]
    final = tmp / "dest" / "RAM01.mem"
    assert final.read_bytes() == data and not (tmp / "dest" / "RAM01.mem.partial").exists()
    assert data[:0x1000] == bytes(0x1000) and data[0x9F000:0x100000] == bytes(0x61000)
    assert r["acquisition_hashes"] == {"md5": hashlib.md5(data).hexdigest(), "sha256": hashlib.sha256(data).hexdigest()}
    v = r["verification"]
    assert v["status"] == "PASS" and v["restored_hashes"] == r["acquisition_hashes"]
    assert r["output_files"] == [str(final)] and r["output_size"] == len(data) == 0x300000
    assert r["memory_ranges"][0] == {"start": 0x1000, "length": 0x9E000}
    assert r["ranges_source"] == "driver" and r["ranges_match_registry"] is True
    assert r["read_mode"] == pmem.MODE_JA[pmem.MODE_PTE] and r["read_error_bytes"] == 0
    assert r["machine"]["total_physical"] == SIZE and r["machine"]["computer_name"]
    types = {e["type"] for e in events}
    assert {"memory_progress", "verify_progress", "result"} <= types
    assert any(e.get("stage") == "memory" and e["text"] == "メモリを保全しています" for e in events)
    body = log_text(r)
    assert r["acquisition_hashes"]["sha256"] in body and "PASS" in body and "事件番号: C-1" in body
    js = json.load(open([f for f in r["log_files"] if f.endswith(".log.json")][0], encoding="utf-8"))
    assert js["status"] == "COMPLETE" and js["driver"]["service_name"] == "SImagerPmem"


def test_output_work_and_logs_under_long_path(env, long_dir):
    from simager.winapi.fileinfo import long_path
    data = env["cfg"].image()
    spec = mem_spec(env["tmp"], dest=os.path.join(long_dir, "dest"), work_dir=os.path.join(long_dir, "work"),
                    log_dir=os.path.join(long_dir, "logs"))
    r, _ = run(env, spec)
    assert r["status"] == "COMPLETE", r["messages"]
    assert r["verification"]["status"] == "PASS", r["verification"]
    final = os.path.join(long_dir, "dest", "RAM01.mem")
    assert r["output_files"] == [final]
    with open(long_path(final), "rb") as f:
        assert f.read() == data
    assert all(not p.startswith("\\\\?\\") and os.path.isfile(long_path(p)) for p in r["log_files"])


def test_driver_is_extracted_loaded_unloaded_and_windows_pmem_is_untouched(env):
    tmp, cfg = env["tmp"], env["cfg"]
    r, _ = run(env, mem_spec(tmp))
    assert r["status"] == "COMPLETE", r["messages"]
    assert cfg.calls == ["load", "open", "mode2", "unload"]
    d, s = r["driver"], r["service"]
    assert d["sha256"] == pmem.DRIVER_SHA256_X64 and d["size"] == pmem.DRIVER_SIZE_X64
    assert d["path"].startswith(str(tmp / "work" / "tmp")) and not os.path.exists(d["path"])
    assert s == {"windows_pmem_before": True, "before": False, "after": False, "windows_pmem_after": True}
    actions = [c["action"] for c in r["system_changes"]]
    assert actions[0].startswith("ドライバを作業フォルダに取り出しました")
    assert actions[-1] == "取り出したドライバファイルを削除しました"
    assert "サービス SImagerPmem を登録" in actions and "サービス SImagerPmem の登録を削除" in actions
    body = log_text(r)
    assert "[メモリ保全に伴う処理]" in body and d["sha256"] in body and "（操作していません）" in body
    assert not list((tmp / "dest").glob("*.sys"))


def test_unreadable_pages_are_zero_filled_and_recorded(env):
    tmp, cfg = env["tmp"], env["cfg"]
    cfg.bad_pages = {0x150000, 0x151000, 0x180000}
    r, _ = run(env, mem_spec(tmp))
    assert r["status"] == "COMPLETE", r["messages"]
    assert (tmp / "dest" / "RAM01.mem").read_bytes() == cfg.image()
    assert r["read_error_bytes"] == 3 * 0x1000
    assert [(e["offset"], e["length"]) for e in r["read_errors"]] == [(0x150000, 0x2000), (0x180000, 0x1000)]
    assert any("物理メモリの完全な取得ではありません" in m for m in r["messages"])
    body = log_text(r)
    assert "0x000000150000 + 0x2000" in body and "0 で埋めた範囲 2 か所" in body


def test_physical_mode_is_used_only_when_pte_is_unavailable(env):
    cfg = env["cfg"]
    cfg.bad_modes = {pmem.MODE_PTE}
    r, _ = run(env, mem_spec(env["tmp"]))
    assert r["status"] == "COMPLETE" and cfg.calls[2:4] == ["mode2", "mode1"]
    assert r["read_mode"] == pmem.MODE_JA[pmem.MODE_PHYSICAL] and "通知しません" in r["read_mode_note"]


def test_ranges_fall_back_to_the_registry(env):
    env["cfg"].info_error = "DeviceIoControl(0x22C40F): length mismatch"
    r, _ = run(env, mem_spec(env["tmp"]))
    assert r["status"] == "COMPLETE" and r["ranges_source"] == "registry" and "kernel" not in r


def test_cancel_keeps_partial_and_unloads(env):
    tmp, cfg = env["tmp"], env["cfg"]
    slow(cfg)
    r, _ = run(env, mem_spec(tmp), cancel_when_started(cfg))
    assert r["status"] == "CANCELLED"
    assert (tmp / "dest" / "RAM01.mem.partial").exists() and not (tmp / "dest" / "RAM01.mem").exists()
    assert r["verification"]["status"] == "INCOMPLETE"
    assert cfg.calls[-1] == "unload" and r["service"]["after"] is False


def test_driver_load_failure(env):
    tmp, cfg = env["tmp"], env["cfg"]
    cfg.fail_load = True
    r, _ = run(env, mem_spec(tmp))
    assert r["status"] == "FAILED" and any("Win32 577" in m for m in r["messages"])
    assert "unload" not in cfg.calls and not os.path.exists(r["driver"]["path"])
    assert not (tmp / "dest" / "RAM01.mem").exists() and not (tmp / "dest" / "RAM01.mem.partial").exists()
    assert "Win32 577" in log_text(r)


def test_stale_service_of_a_previous_run_is_removed_first(env):
    env["cfg"].registered = True
    r, _ = run(env, mem_spec(env["tmp"]))
    assert r["status"] == "COMPLETE"
    assert r["system_changes"][0]["action"].startswith("前回の実行で残ったサービス SImagerPmem")


def test_foreign_service_name_or_existing_device_is_blocked(env, monkeypatch):
    monkeypatch.setattr(memjob, "stale_service", lambda: None)
    r, _ = run(env, mem_spec(env["tmp"]))
    assert r["status"] == "BLOCKED" and "load" not in env["cfg"].calls
    monkeypatch.setattr(memjob, "stale_service", lambda: False)
    monkeypatch.setattr(memjob, "device_exists", lambda: True)
    rep = memjob.safety_report(mem_spec(env["tmp"]), env["resolver"])
    assert not rep.can_start and any("\\\\.\\pmem が既に存在" in i.message for i in rep.items)


class NetworkWorkResolver(Resolver):
    def resolve(self, path):
        if "work" in os.path.normcase(path).split(os.sep):
            return Location(path=path, kind="network", unc_server="nas", unc_share="m", unc_path="\\\\nas\\m\\work")
        return super().resolve(path)

    def classify_server(self, server):
        return "remote", "test"


def test_network_work_folder_places_driver_in_the_destination_not_on_the_windows_disk(env, monkeypatch):
    res = NetworkWorkResolver(env["sysdisk"])
    rep = memjob.safety_report(mem_spec(env["tmp"]), res)
    it = next(i for i in rep.items if i.label == "ドライバの置き場所")
    temp = str(env["tmp"] / "dest")
    assert it.status == checks.SAFE and temp in it.message
    assert not any(i.label == "ドライバの置き場所" for i in memjob.safety_report(mem_spec(env["tmp"]), env["resolver"]).items)
    seen = {}
    load = fake_pmem.FakeDriver.load

    def spy(self, path):
        seen["path"], seen["exists"] = path, os.path.exists(path)
        return load(self, path)
    monkeypatch.setattr(fake_pmem.FakeDriver, "load", spy)
    spec = mem_spec(env["tmp"])
    spec["work_dir"] = str(env["tmp"] / "work")
    monkeypatch.setattr(memjob.checks, "run_checks", lambda *a, **k: checks.SafetyReport(items=[]))
    r, _ = run(env, spec, resolver=res)
    assert r["status"] == "COMPLETE", r["messages"]
    plain = seen["path"].replace("\\??\\", "")
    assert os.path.normcase(os.path.dirname(plain)) == os.path.normcase(os.path.realpath(temp)) and seen["exists"]
    assert not os.path.exists(plain) and r["driver"]["placed_in_dest"]
    assert not os.listdir(env["sysdisk"] / "Windows")
    acts = [c["action"] for c in r["system_changes"]]
    i = next(n for n, a in enumerate(acts) if "ドライバを保存先に置きました" in a)
    assert any("削除しました" in a for a in acts[i + 1:])
    assert "ドライバの置き場所: 保存先フォルダ" in memjob.text_report(r)
    assert sorted(os.listdir(temp)) == ["RAM01.mem"] or all(not n.endswith(".sys") for n in os.listdir(temp))


def test_no_driver_place_when_the_destination_is_on_the_windows_disk_too(env):
    res = NetworkWorkResolver(env["sysdisk"])
    rep = memjob.safety_report(mem_spec(env["tmp"], dest=env["sysdisk"] / "out"), res)
    it = next(i for i in rep.items if i.label == "ドライバの置き場所")
    assert it.status == checks.UNSAFE and not rep.can_start
    assert memjob.driver_dir(mem_spec(env["tmp"], dest=env["sysdisk"] / "out"), res) == (None, False)


def test_space_check_counts_the_hole_up_to_the_highest_memory_range(env, monkeypatch):
    monkeypatch.setattr(memjob, "registry_runs", lambda: [(0, 1 << 30), (4 << 30, 1 << 30)])
    monkeypatch.setattr(memjob.sysinfo, "total_physical", lambda: 2 << 30)
    assert memjob.expected_image_size() == 5 << 30
    monkeypatch.setattr(memjob, "_dest_volume_info", lambda p: ("NTFS", 5 << 30))
    it = memjob.output_checks(mem_spec(env["tmp"]))[0]
    assert it.status == checks.UNSAFE and "イメージの大きさ" in it.message
    monkeypatch.setattr(memjob, "_dest_volume_info", lambda p: ("NTFS", 8 << 30))
    assert memjob.output_checks(mem_spec(env["tmp"]))[0].status == checks.SAFE


def test_driver_is_registered_by_its_real_path():
    assert pmem.kernel_image_path("S:\\x\\d.sys", final=lambda p: "\\\\?\\C:\\real\\x\\d.sys") == "\\??\\C:\\real\\x\\d.sys"
    assert pmem.kernel_image_path("S:\\x\\d.sys", final=lambda p: "\\\\?\\UNC\\nas\\m\\d.sys") == "S:\\x\\d.sys"

    def gone(p):
        raise OSError(2, "missing")
    assert pmem.kernel_image_path("S:\\x\\d.sys", final=gone) == "S:\\x\\d.sys"


def test_failed_log_shows_no_none_size():
    text = "\n".join(memjob.report_lines({"status": "FAILED", "output_size": None, "messages": []}, with_safety=False))
    assert "None" not in text.split("[出力]")[1].split("[")[0]


def test_tampered_driver_is_blocked(env, monkeypatch):
    monkeypatch.setattr(pmem, "driver_bytes", lambda exe, resource_id=104: b"MZ-tampered")
    rep = memjob.safety_report(mem_spec(env["tmp"]), env["resolver"])
    it = next(i for i in rep.items if i.label == "同梱ドライバ")
    assert it.status == checks.UNSAFE and not rep.can_start


def test_destination_on_system_disk_is_blocked(env):
    tmp = env["tmp"]
    dest = env["sysdisk"] / "out"
    r, events = run(env, mem_spec(tmp, dest=dest))
    assert r["status"] == "BLOCKED"
    assert not dest.exists() and env["cfg"].calls == []
    bad = [i for i in r["safety"]["items"] if i["status"] == "UNSAFE"]
    assert any("Windows が入っている物理ディスク" in i["message"] for i in bad)
    assert not any(e.get("stage") == "memory" for e in events)


def test_work_dir_on_system_disk_is_blocked(env):
    tmp = env["tmp"]
    r, _ = run(env, mem_spec(tmp, work_dir=str(env["sysdisk"] / "work")))
    assert r["status"] == "BLOCKED" and not (tmp / "dest").exists()
    assert r.get("log_files") and all(os.path.isfile(f) for f in r["log_files"])   # log folder is safe: kept


def test_log_on_system_disk_is_withheld(env):
    """Blocked because the log folder is on the Windows disk: nothing is written there, the result goes over IPC."""
    r, events = run(env, mem_spec(env["tmp"], log_dir=str(env["sysdisk"] / "logs")))
    assert r["status"] == "BLOCKED"
    assert not (env["sysdisk"] / "logs").exists() and not r.get("log_files")
    assert any(e.get("type") == "result" for e in events)


def test_not_admin_is_blocked(env):
    r, _ = run(env, mem_spec(env["tmp"]), resolver=Resolver(env["sysdisk"], admin=False))
    assert r["status"] == "BLOCKED"
    assert any(i["message"] == "管理者権限がないためメモリを取得できません" and i["status"] == "UNSAFE"
               for i in r["safety"]["items"])
    assert any(i["label"] == "物理メモリ（稼働中のシステム）" and i["status"] == "SAFE" for i in r["safety"]["items"])


def test_existing_output_is_not_overwritten(env):
    tmp = env["tmp"]
    (tmp / "dest").mkdir()
    (tmp / "dest" / "RAM01.mem").write_bytes(b"old")
    r, _ = run(env, mem_spec(tmp))
    assert r["status"] == "BLOCKED" and (tmp / "dest" / "RAM01.mem").read_bytes() == b"old"


def test_not_enough_free_space_is_blocked(env, monkeypatch):
    monkeypatch.setattr(memjob, "_dest_volume_info", lambda p: ("NTFS", 1 << 20))
    r, _ = run(env, mem_spec(env["tmp"]))
    assert r["status"] == "BLOCKED"
    assert any("空き容量不足" in i["message"] for i in r["safety"]["items"])


def test_windows_pmem_service_row_is_informational(env):
    rep = memjob.safety_report(mem_spec(env["tmp"]), env["resolver"])
    it = next(i for i in rep.items if i.label == "Windows の pmem サービス")
    assert it.status == checks.SAFE and "触れません" in it.message and rep.can_start


def test_planned_outputs():
    spec = mem_spec(__import__("pathlib").Path(os.path.abspath("x")))
    d = spec["output"]["dest_dir"]
    assert memjob.planned_outputs(spec) == [os.path.join(d, "RAM01.mem"), os.path.join(d, "RAM01.mem.partial")]


def test_segments_pad_gaps_and_split_runs():
    segs = list(memjob.segments([(0x1000, 0x3000), (0x8000, 0x3000)], chunk=0x2000))
    assert segs == [(0, 0x1000, False), (0x1000, 0x2000, True), (0x3000, 0x1000, True),
                    (0x4000, 0x2000, False), (0x6000, 0x2000, False),
                    (0x8000, 0x2000, True), (0xA000, 0x1000, True)]


def test_parse_info_layout():
    buf = bytearray(pmem.INFO_SIZE)
    struct.pack_into("<QQQ", buf, 0, 0x1AA000, 0xF0006668, 0xFFFFF80000000000)
    struct.pack_into("<q", buf, pmem.INFO_RUNS_OFFSET, 2)
    struct.pack_into("<QQQQ", buf, pmem.INFO_RUNS_OFFSET + 8, 0x1000, 0x9E000, 0x100000, 0x3BF43000)
    info = pmem.parse_info(bytes(buf))
    assert info["runs"] == [(0x1000, 0x9E000), (0x100000, 0x3BF43000)] and info["nt_build"] == 0x6668
    assert pmem.check_runs(info["runs"]) is None and pmem.check_runs([(0x2000, 0x1000), (0x1000, 0x1000)])
    struct.pack_into("<q", buf, pmem.INFO_RUNS_OFFSET, 21)
    with pytest.raises(ValueError):
        pmem.parse_info(bytes(buf))


def test_parse_registry_resource_list():
    v = struct.pack("<IIIHHI", 1, 0, 0, 1, 1, 3)
    v += struct.pack("<BBHQI4x", 3, 1, 0, 0x1000, 0x9D000)
    v += struct.pack("<BBHQI4x", 7, 1, 0x200, 0x100000000, 0x3AFC000)
    v += struct.pack("<BBHQI4x", 1, 1, 0, 0xCF8, 8)
    assert pmem.parse_resource_list(v) == [(0x1000, 0x9D000), (0x100000000, 0x3AFC00000)]


def test_this_pc_registry_ranges_are_readable():
    runs = pmem.registry_runs()
    assert runs and pmem.check_runs(runs) is None


def test_bundled_driver_is_extracted_without_running_the_exe(tmp_path):
    out = tmp_path / "d.sys"
    rec = pmem.extract_driver(memjob.winpmem_path(), str(out))
    assert rec["sha256"] == pmem.DRIVER_SHA256_X64 and out.read_bytes()[:2] == b"MZ"
    assert "\\Device\\pmem".encode("utf-16-le") in out.read_bytes()
    with pytest.raises(FileExistsError):
        pmem.extract_driver(memjob.winpmem_path(), str(out))


# ---------------------------------------------------------------- physical job with memory first
def phys_spec(img, tmp_path, memory_first=True):
    return {
        "source": {"kind": "image", "mode": "image", "image_paths": [img["path"]], "label": "test.raw"},
        "output": {"format": "RAW", "dest_dir": str(tmp_path / "dest"), "base_name": "EV01", "segment_size": 0,
                   "compression": "none", "level": 1},
        "perf": {"block_size": 1 << 20, "queue_depth": 4, "workers": 2, "buffer_mb": 32},
        "hashes": ["md5", "sha256"], "verify": True,
        "case": {"case_number": "C-1", "evidence_number": "E-1", "examiner": "tester", "description": "d", "notes": ""},
        "work_dir": str(tmp_path / "work"), "log_dir": str(tmp_path / "logs"),
        "memory_first": {"enabled": memory_first},
    }


@pytest.fixture
def open_order(monkeypatch, env):
    from simager.engine import reader
    order = []
    real = reader.open_image_files

    def spy(*a, **k):
        order.append(("disk_open", (env["tmp"] / "dest" / "EV01.mem").exists()))
        return real(*a, **k)
    monkeypatch.setattr(reader, "open_image_files", spy)
    return order


def test_memory_first_runs_before_the_disk_is_opened(env, image_file, open_order):
    img = image_file(4 << 20)
    events = []
    r = Job(phys_spec(img, env["tmp"]), events.append, resolver=env["resolver"]).run()
    assert r["status"] == "COMPLETE", r["messages"]
    assert open_order == [("disk_open", True)]
    stages = [e["stage"] for e in events if e["type"] == "stage"]
    assert stages.index("memory") < stages.index("open")
    assert r["memory"]["status"] == "COMPLETE" and r["memory"]["verification"]["status"] == "PASS"
    assert "spec" not in r["memory"]
    assert (env["tmp"] / "dest" / "EV01.mem").read_bytes() == env["cfg"].image()
    assert sum(e["type"] == "result" for e in events) == 1
    body = log_text(r)
    assert "[メモリ保全（ディスクの取得の前に実施）] 結果: 取得完了" in body and "[メモリ保全に伴う処理]" in body


def test_memory_failure_is_recorded_and_disk_acquisition_continues(env, image_file, open_order):
    env["cfg"].fail_load = True
    img = image_file(4 << 20)
    r = Job(phys_spec(img, env["tmp"]), lambda e: None, resolver=env["resolver"]).run()
    assert r["status"] == "COMPLETE" and r["acquisition_hashes"]["md5"] == img["md5"]
    assert r["memory"]["status"] == "FAILED"
    assert open_order == [("disk_open", False)]
    assert any("メモリ保全に失敗しました" in m and "ディスクの取得は続行します" in m for m in r["messages"])
    body = log_text(r)
    assert "結果: 異常終了" in body and "Win32 577" in body


def test_memory_blocked_step_does_not_stop_the_disk_acquisition(env, image_file, open_order):
    img = image_file(2 << 20)
    resolver = Resolver(env["tmp"] / "dest")
    resolver.sysdisk = os.path.normcase(str(env["tmp"] / "work" / "tmp"))
    r = Job(phys_spec(img, env["tmp"]), lambda e: None, resolver=resolver).run()
    assert r["memory"]["status"] == "BLOCKED"
    assert r["status"] == "COMPLETE" and open_order == [("disk_open", False)]


def test_memory_first_disabled_does_not_run_memory(env, image_file, open_order):
    img = image_file(2 << 20)
    r = Job(phys_spec(img, env["tmp"], memory_first=False), lambda e: None, resolver=env["resolver"]).run()
    assert r["status"] == "COMPLETE" and "memory" not in r
    assert not (env["tmp"] / "dest" / "EV01.mem").exists()


def test_cancel_during_memory_skips_disk(env, image_file, open_order):
    slow(env["cfg"])
    img = image_file(2 << 20)
    r = Job(phys_spec(img, env["tmp"]), lambda e: None, cancel_when_started(env["cfg"]), resolver=env["resolver"]).run()
    assert r["status"] == "CANCELLED" and r["memory"]["status"] == "CANCELLED"
    assert open_order == []


def test_physical_planned_outputs_include_memory_files():
    spec = {"output": {"format": "RAW", "dest_dir": "D:\\o", "base_name": "X", "segment_size": 0}}
    assert not any(n.endswith(".mem") for n in planned_outputs(spec))
    spec["memory_first"] = {"enabled": True}
    names = planned_outputs(spec)
    assert "D:\\o\\X.mem" in names and "D:\\o\\X.mem.partial" in names


def test_preview_item_never_blocks(env):
    spec = {"output": {"dest_dir": str(env["sysdisk"] / "out"), "base_name": "X"}, "work_dir": str(env["tmp"] / "w"),
            "log_dir": str(env["tmp"] / "l"), "memory_first": {"enabled": True}, "case": {}}
    it = memjob.preview_item(spec, env["resolver"])
    assert it.status == checks.SAFE and "実行されません" in it.message
    spec["output"]["dest_dir"] = str(env["tmp"] / "out")
    assert memjob.preview_item(spec, env["resolver"]).message == "取得の前にメモリを保全できます"


# ---------------------------------------------------------------- engine process / bundling
def test_engine_process_dispatches_memory_mode_and_blocks_on_system_disk(tmp_path):
    dest = os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "Temp", "simager_memory_never_written")
    spec = mem_spec(tmp_path, dest=dest)
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"), PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, "-m", "simager.engine.main"], input=(json.dumps(spec) + "\n").encode(),
                       capture_output=True, env=env, cwd=str(tmp_path), timeout=120)
    lines = [json.loads(ln) for ln in p.stdout.decode("utf-8").splitlines() if ln.strip()]
    res = [e for e in lines if e["type"] == "result"]
    assert res and res[0]["result"]["mode"] == "memory" and res[0]["result"]["status"] == "BLOCKED"
    assert not os.path.exists(dest)


def test_winpmem_is_bundled_and_documented():
    d = os.path.join(ROOT, "assets", "winpmem")
    exe = os.path.join(d, memjob.WINPMEM_EXE)
    assert os.path.isfile(exe)
    assert memjob.winpmem_path() == config.asset_path(os.path.join("winpmem", memjob.WINPMEM_EXE))
    assert os.path.normcase(memjob.winpmem_path()) == os.path.normcase(exe)
    src = open(os.path.join(d, "SOURCE.txt"), encoding="utf-8").read()
    sha = hashlib.sha256(open(exe, "rb").read()).hexdigest()
    assert re.search(r"SHA-256\s*:\s*" + sha, src) and pmem.DRIVER_SHA256_X64 in src
    assert memjob.WINPMEM_RELEASE in src and "github.com/Velocidex/WinPmem/releases/download" in src
    lic = open(os.path.join(d, "LICENSE"), encoding="utf-8").read()
    assert "Apache License" in lic and "Version 2.0" in lic
    spec = open(os.path.join(ROOT, "s_imager.spec"), encoding="utf-8").read()
    assert '("assets/winpmem", "assets/winpmem")' in spec


def test_hash_file_does_not_block_deletion(tmp_path):
    data = os.urandom(3 << 16)
    a, b = tmp_path / "a.bin", tmp_path / "b.bin"
    a.write_bytes(data)
    b.write_bytes(data)
    removed = []

    def remove_here(done):
        if not removed:
            os.remove(a)
            removed.append("here")

    def remove_elsewhere(done):
        if len(removed) == 1:
            subprocess.run([sys.executable, "-c", "import os,sys; os.remove(sys.argv[1])", str(b)], check=True)
            removed.append("other")

    hashes, read = memjob.hash_file(str(a), ("sha256",), remove_here, block=1 << 16)
    assert removed == ["here"] and hashes["sha256"] == hashlib.sha256(data).hexdigest() and read == len(data)
    assert not a.exists()
    hashes, _ = memjob.hash_file(str(b), ("sha256",), remove_elsewhere, block=1 << 16)
    assert removed == ["here", "other"] and hashes["sha256"] == hashlib.sha256(data).hexdigest() and not b.exists()
    assert memjob.sha256_of(str(a)) is None


def stop_at(stage):
    ev, events = threading.Event(), []

    def emit(e):
        events.append(e)
        if e.get("type") == "stage" and e.get("stage") == stage:
            ev.set()
    return ev, events, emit


def test_stopping_the_verification_keeps_a_complete_result_without_a_verification_line(env):
    from simager.gui.announce import outcome
    tmp = env["tmp"]
    ev, events, emit = stop_at("verify")
    r = memjob.MemoryJob(mem_spec(tmp), emit, None, env["resolver"], verify_cancel=ev).run()
    assert r["status"] == "COMPLETE" and r["verification"] == {"status": "SKIPPED"}, r["messages"]
    assert outcome(r) == "done" and (tmp / "dest" / "RAM01.mem").read_bytes() == env["cfg"].image()
    assert sum(e["type"] == "verify_skipped" for e in events) == 1
    body = log_text(r)
    assert "検証" not in body and "SKIPPED" not in body


def test_memory_first_verification_stop_skips_memory_and_disk_verification(env, image_file):
    from simager.gui.announce import outcome
    img = image_file(4 << 20)
    ev, events, emit = stop_at("verify")
    r = Job(phys_spec(img, env["tmp"]), emit, resolver=env["resolver"], verify_cancel=ev).run()
    assert r["status"] == "COMPLETE", r["messages"]
    assert r["memory"]["status"] == "COMPLETE" and r["memory"]["verification"] == {"status": "SKIPPED"}
    assert r["verification"]["status"] == "SKIPPED" and outcome(r) == "done"
    body = log_text(r)
    assert "メモリ保全: 完了" in body and "メモリ保全: 完了（検証" not in body and "SKIPPED" not in body


def test_live_keys_reads_the_memory_and_writes_no_image(env, monkeypatch, tmp_path):
    from simager.device import bitlocker_memscan as ms
    monkeypatch.setattr(ms, "CHUNK", 1 << 16)
    key = os.urandom(32)
    mem = bytearray(os.urandom(0x300000))
    at = 0x100000 + (1 << 16) - 100
    mem[at:at + 240] = ms.expand(key)
    monkeypatch.setattr(fake_pmem, "physical", lambda off, n: bytes(mem[off:off + n]))
    spec = {"work_dir": str(tmp_path / "work"), "output": {"dest_dir": str(tmp_path / "dest"), "base_name": "EV"}}
    logs, events = [], []
    keys, rec = memjob.live_keys(spec, env["resolver"], logs.append, events.append)
    cfg = env["cfg"]
    assert key in keys and rec["image_saved"] is False and not rec.get("error")
    assert cfg.calls[0] == "load" and cfg.calls[-1] == "unload" and not cfg.registered
    assert rec["scanned_bytes"] == sum(n for _s, n in cfg.runs) and rec["candidates"] == len(keys)
    assert rec["system_changes"][0]["action"].startswith("ドライバを作業フォルダに取り出しました")
    assert [f for f in tmp_path.rglob("*") if f.is_file()] == []
    assert events[0]["type"] == "stage" and events[-1]["phase"] == "keyscan" and events[-1]["bytes"] == events[-1]["total"]
    assert key.hex() not in " ".join(logs)


def test_live_keys_gives_back_nothing_when_the_driver_cannot_be_loaded(env, tmp_path):
    env["cfg"].fail_load = True
    spec = {"work_dir": str(tmp_path / "work"), "output": {"dest_dir": str(tmp_path / "dest"), "base_name": "EV"}}
    logs = []
    keys, rec = memjob.live_keys(spec, env["resolver"], logs.append, lambda ev: None)
    assert keys == [] and "577" in rec["error"] and not env["cfg"].registered
    assert any("メモリから鍵を探せませんでした" in m for m in logs)
    assert [f for f in tmp_path.rglob("*") if f.is_file()] == []


def test_live_keys_records_an_unexpected_error_instead_of_raising(env, tmp_path):
    spec = {"work_dir": str(tmp_path / "work"), "output": {"dest_dir": str(tmp_path / "dest"), "base_name": "EV"}}
    logs = []
    keys, rec = memjob.live_keys(spec, None, logs.append, lambda ev: None)
    assert keys == [] and rec["error"].startswith("AttributeError") and not env["cfg"].registered
    assert any("メモリから鍵を探せませんでした" in m for m in logs)
