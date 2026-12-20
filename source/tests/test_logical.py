"""Logical acquisition (AFF4-L): content, metadata, special names, manifest and independent pyaff4 read."""
import hashlib
import json
import os
import subprocess
import zipfile

import pytest

from simager.engine.formats.aff4l import Aff4LReader, member_for, path_fragment
from simager.logical.job import LogicalJob
from simager.safety import checks
from simager.safety.paths import Location
from simager.winapi import fileinfo as fi


class SplitResolver(checks.Resolver):
    """Everything under ``src_root`` is disk 90, everything else disk 91, the program disk 92."""

    def __init__(self, src_root):
        self.src = os.path.normcase(str(src_root))

    def resolve(self, path):
        p = os.path.normcase(os.path.abspath(path))
        return Location(path=path, kind="local", disk_numbers=[90 if p.startswith(self.src) else 91])

    def runtime_paths(self):
        return [checks.runtime.RuntimePath("exe", "C:\\prog\\S-Imager.exe", "app")]

    def is_admin(self):
        return False


def lp(p):
    return fi.long_path(str(p))


def write(p, data: bytes):
    os.makedirs(lp(os.path.dirname(p)), exist_ok=True)
    with open(lp(p), "wb") as f:
        f.write(data)


def sha(b):
    return hashlib.sha256(b).hexdigest()


@pytest.fixture
def tree(tmp_path):
    src = tmp_path / "証拠 src"
    files = {
        "a.txt": b"hello",
        "空.bin": b"",
        "日本語 フォルダ/報告書 (最終).docx": os.urandom(5000),
        "sub/深い/階層/x/y/z/deep.txt": b"deep" * 100,
        "sub/大きい.bin": os.urandom(1 << 20) * 3 + b"tail",
        "sub/圧縮可.log": b"abc " * 400_000,
        "same/name.txt": b"one",
        "other/name.txt": b"two",
        "記号 %20 & #.txt": b"sym",
        "emoji 😀 Ωμ.txt": "unicode".encode(),
    }
    long_dir = "L" * 120 + "/" + "M" * 120
    files[long_dir + "/長いパスのファイル.txt"] = b"long path content"
    for rel, data in files.items():
        write(os.path.join(src, rel), data)
    os.makedirs(lp(src / "空フォルダ"), exist_ok=True)
    with open(lp(src / "a.txt") + ":secret", "wb") as f:
        f.write(b"hidden ads data")
    return src, files


def run_job(src, tmp_path, **perf):
    spec = {"mode": "logical", "sources": [str(src)],
            "output": {"dest_dir": str(tmp_path / "dest"), "base_name": "LOG01", "compression": "deflate", "level": 1},
            "perf": dict({"auto_tune": False, "buffer_mb": 256}, **perf), "hashes": ["md5", "sha1", "sha256"],
            "verify": True, "verify_independent": True,
            "case": {"case_number": "C-1"}, "work_dir": str(tmp_path / "work"), "log_dir": str(tmp_path / "logs")}
    events = []
    r = LogicalJob(spec, events.append, resolver=SplitResolver(src)).run()
    return r, events


def test_output_and_logs_under_long_path(tree, long_dir):
    import pathlib
    src, files = tree
    r, _ = run_job(src, pathlib.Path(long_dir))
    assert r["status"] == "COMPLETE", (r["messages"], r.get("failures"))
    assert r["verification"]["status"] == "PASS", r["verification"]
    container = os.path.join(long_dir, "dest", "LOG01.aff4")
    for p in [container, os.path.join(long_dir, "dest", "LOG01.manifest.json")] + r["log_files"]:
        assert not p.startswith("\\\\?\\") and os.path.isfile(lp(p)), p
    v = _verify_only([container], "AFF4-L", pathlib.Path(long_dir))
    assert v["verification"]["status"] == "PASS", v["verification"]


def test_path_fragment_matches_pyaff4():
    import sys
    sys.path.append(os.path.join(os.path.dirname(__file__), "..", "src", "simager", "verification", "aff4_shim"))
    from pyaff4 import escaping
    for p in ["C:\\a b\\c.txt", "C:\\日本語\\x%y\"z.txt", "\\\\srv\\share\\d\\e.txt", "C:\\t\\a:ads"]:
        assert path_fragment(p) == escaping.arnPathFragment_from_path(p)
    assert member_for(path_fragment("C:\\a b\\c.txt")) == "C:/a b/c.txt"


def test_logical_end_to_end(tree, tmp_path):
    src, files = tree
    r, events = run_job(src, tmp_path)
    assert r["status"] == "COMPLETE", (r["messages"], r.get("failures"))
    assert r["verification"]["status"] == "PASS", r["verification"]
    readers = [x["reader"] for x in r["verification"]["readers"]]
    assert any(x.startswith("pyaff4") and "turtle 1 回読込" in x for x in readers)
    container = tmp_path / "dest" / "LOG01.aff4"
    man = json.loads((tmp_path / "dest" / "LOG01.manifest.json").read_bytes())
    ents = {e["original_path"]: e for e in man["entries"]}
    for rel, data in files.items():
        p = os.path.normpath(os.path.join(str(src), rel))
        e = ents[p]
        assert e["status"] == "OK" and e["size"] == len(data)
        assert e["hashes"]["sha256"] == sha(data) and e["hashes"]["md5"] == hashlib.md5(data).hexdigest()
        assert e["created"] and e["modified"] and e["accessed"] and e["changed"]
        assert e["sddl"] and e["owner_sid"]
    ads = ents[os.path.join(str(src), "a.txt") + ":secret"]
    assert ads["type"] == "ads" and ads["hashes"]["sha256"] == sha(b"hidden ads data")
    assert ents[os.path.join(str(src), "a.txt")]["ads"] == [{"name": "secret", "size": 15}]
    assert ents[os.path.join(str(src), "空フォルダ")]["status"] == "METADATA_ONLY"
    # content through the container (own reader) and the zip structure (python zipfile)
    rd = Aff4LReader(str(container))
    for rel, data in files.items():
        rec = rd.images[os.path.normpath(os.path.join(str(src), rel))]
        assert b"".join(rd.iter_content(rec)) == data
    rd.close()
    z = zipfile.ZipFile(container)
    assert z.namelist()[0] == "container.description" and z.namelist()[-1] == "information.turtle"
    assert z.read("version.txt").startswith(b"major=1\nminor=1\n")
    assert z.testzip() is None
    csv_text = (tmp_path / "dest" / "LOG01.manifest.csv").read_bytes().decode("utf-8-sig")
    assert "報告書 (最終).docx" in csv_text and "元の絶対パス" in csv_text
    txt = [f for f in r["log_files"] if f.endswith(".log.txt")][0]
    assert "NOT_TESTED" not in open(txt, encoding="utf-8-sig").read()
    assert any(e.get("type") == "logical_progress" for e in events)


def test_logical_case_notes(tmp_path):
    src = tmp_path / "cn"
    data = {"a.txt": b"hello", "sub/b.bin": os.urandom(3000), "big.bin": os.urandom(1 << 20) + b"x"}
    for rel, d in data.items():
        write(os.path.join(src, rel), d)
    case = {"case_number": "事件-1", "description": "20261003_Tokyo_01_PC-A", "examiner": "担当",
            "evidence_number": "E1", "notes": "備考 \"quote\"\n2行目"}
    spec = {"mode": "logical", "sources": [str(src)],
            "output": {"dest_dir": str(tmp_path / "dest"), "base_name": "CN01", "compression": "deflate", "level": 1},
            "perf": {"auto_tune": False, "buffer_mb": 256}, "hashes": ["md5", "sha256"], "verify": True,
            "verify_independent": True, "case": case, "work_dir": str(tmp_path / "work"),
            "log_dir": str(tmp_path / "logs")}
    r = LogicalJob(spec, lambda e: None, resolver=SplitResolver(src)).run()
    assert r["status"] == "COMPLETE", (r["messages"], r.get("failures"))
    assert r["verification"]["status"] == "PASS", r["verification"]
    assert all(x["status"] == "PASS" for x in r["verification"]["readers"])
    pya = [x for x in r["verification"]["readers"] if x["reader"].startswith("pyaff4")][0]
    assert pya["files_found"] == pya["files_expected"] == 3
    container = tmp_path / "dest" / "CN01.aff4"
    ttl = zipfile.ZipFile(container).read("information.turtle").decode("utf-8")
    assert "aff4:CaseNotes" in ttl
    for v in ("事件-1", "20261003_Tokyo_01_PC-A", "担当", '"E1"', "備考 \\\"quote\\\"\\n2行目"):
        assert v in ttl
    for pred in ("caseNumber", "evidenceNumber", "examiner", "caseDescription", "notes", "stored", "target", "timestamp"):
        assert f"aff4:{pred}" in ttl
    rd = Aff4LReader(str(container))
    assert len(rd.images) == 3
    rd.close()
    txt = open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert "証拠名（Description）: 20261003_Tokyo_01_PC-A" in txt
    # no case values -> no CaseNotes resource
    spec2 = dict(spec, case={"examiner": ""}, output=dict(spec["output"], base_name="CN02"))
    r2 = LogicalJob(spec2, lambda e: None, resolver=SplitResolver(src)).run()
    assert r2["verification"]["status"] == "PASS"
    assert "aff4:CaseNotes" not in zipfile.ZipFile(tmp_path / "dest" / "CN02.aff4").read("information.turtle").decode()


def test_logical_blocked_on_same_disk(tree, tmp_path):
    src, _ = tree

    class Same(SplitResolver):
        def resolve(self, path):
            return Location(path=path, kind="local", disk_numbers=[90])
    spec = {"mode": "logical", "sources": [str(src)], "output": {"dest_dir": str(tmp_path / "dest"), "base_name": "X"},
            "perf": {"auto_tune": False}, "work_dir": str(tmp_path / "w"), "log_dir": str(tmp_path / "l")}
    r = LogicalJob(spec, lambda e: None, resolver=Same(src)).run()
    assert r["status"] == "BLOCKED"
    assert not os.path.exists(tmp_path / "dest" / "X.aff4.partial")


def test_logical_blocked_on_same_share(tmp_path):
    rs = SplitResolver(tmp_path)

    class Share(SplitResolver):
        def resolve(self, path):
            return Location(path=path, kind="network", unc_path=path, unc_server="nas", unc_share="evidence")
    src = checks.SourceSpec("logical", "x", [], image_paths=[str(tmp_path)], identity_status=checks.SAFE,
                            network_shares=[("NAS", "Evidence")])
    st, msg, _d, _n = checks.classify_path(Share(tmp_path), "\\\\nas\\evidence\\out", src)
    assert st == checks.UNSAFE and "同じ共有" in msg
    assert rs is not None


def test_logical_with_autotune_and_many_files(tmp_path):
    src = tmp_path / "many"
    data = {f"d{i % 10}/f{i}.txt": (b"x%d" % i) * (i % 50) for i in range(1000)}
    for rel, d in data.items():
        write(os.path.join(src, rel), d)
    r, _ = run_job(src, tmp_path, auto_tune=True)
    assert r["status"] == "COMPLETE"
    assert r["summary"]["files"] == 1000
    assert r["verification"]["status"] == "PASS"
    assert r["autotune"]["enabled"] is True and "final" in r["autotune"]


def test_changed_and_locked_files_are_recorded(tmp_path):
    src = tmp_path / "locked"
    write(os.path.join(src, "ok.txt"), b"fine")
    write(os.path.join(src, "locked.txt"), b"secret")
    import msvcrt
    import ctypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = ctypes.c_void_p
    h = k32.CreateFileW(str(src / "locked.txt"), 0x80000000, 0, None, 3, 0, None)   # no sharing at all
    try:
        r, _ = run_job(src, tmp_path)
    finally:
        k32.CloseHandle(ctypes.c_void_p(h))
    assert r["status"] == "PARTIAL"
    fails = [f for f in r["failures"] if "locked.txt" in f]
    assert fails and "FAILED" in fails[0]
    assert r["verification"]["status"] == "PASS"


# ---------------------------------------------------------------- one entry for a folder that cannot be opened / listed
def _break_folder(monkeypatch, bad, *, open_fails, first):
    """``bad``: scandir always fails; open fails too when ``open_fails``.  ``first`` is the stage that finishes first."""
    import time
    key = os.path.normcase(os.path.abspath(str(bad)))
    real_open, real_scandir = fi.open_object, os.scandir

    def is_bad(p):
        return os.path.normcase(os.path.abspath(str(p).lstrip(chr(92) + "?"))) == key

    def open_object(path, *a, **kw):
        if is_bad(path):
            if first == "enum":
                time.sleep(0.4)
            if open_fails:
                raise OSError(13, "アクセスが拒否されました", None, 5)
        return real_open(path, *a, **kw)

    def scandir(path="."):
        if is_bad(path):
            if first == "meta":
                time.sleep(0.4)
            raise PermissionError(13, "アクセスが拒否されました", None, 5)
        return real_scandir(path)
    monkeypatch.setattr(fi, "open_object", open_object)
    monkeypatch.setattr(os, "scandir", scandir)


@pytest.mark.parametrize("first", ["enum", "meta"])
def test_unopenable_and_unlistable_folder_is_one_failed_entry(tmp_path, monkeypatch, first):
    src = tmp_path / "src"
    write(os.path.join(src, "ok.txt"), b"fine")
    (src / "System Volume Information").mkdir()
    bad = src / "System Volume Information"
    _break_folder(monkeypatch, bad, open_fails=True, first=first)
    r, _ = run_job(src, tmp_path)
    assert r["status"] == "PARTIAL", (r["messages"], r.get("failures"))
    man = json.loads((tmp_path / "dest" / "LOG01.manifest.json").read_bytes())
    mine = [e for e in man["entries"] if e["original_path"] == os.path.normpath(str(bad))]
    assert len(mine) == 1
    e = mine[0]
    assert e["type"] == "directory" and e["status"] == "FAILED"
    assert "開けません" in e["error"] and "列挙失敗" in e["error"] and e["error_class"]
    assert "列挙失敗" in e["unavailable"]["listing"]
    assert r["summary"]["dirs"] == 2 and r["summary"]["failed"] == 1
    assert len([f for f in r["failures"] if "System Volume Information" in f]) == 1
    assert r["verification"]["status"] == "PASS"


@pytest.mark.parametrize("first", ["enum", "meta"])
def test_listing_failure_of_a_readable_folder_keeps_the_metadata(tmp_path, monkeypatch, first):
    src = tmp_path / "src"
    write(os.path.join(src, "ok.txt"), b"fine")
    bad = src / "noaccess"
    bad.mkdir()
    _break_folder(monkeypatch, bad, open_fails=False, first=first)
    r, _ = run_job(src, tmp_path)
    assert r["status"] == "PARTIAL", (r["messages"], r.get("failures"))
    man = json.loads((tmp_path / "dest" / "LOG01.manifest.json").read_bytes())
    mine = [e for e in man["entries"] if e["original_path"] == os.path.normpath(str(bad))]
    assert len(mine) == 1
    e = mine[0]
    assert e["status"] == "FAILED" and e["error"].startswith("列挙失敗") and "開けません" not in e["error"]
    assert e["created"] and e["modified"] and e["attributes"] is not None and e["sddl"]       # metadata is kept
    assert e["unavailable"]["listing"] == e["error"]
    assert r["summary"]["dirs"] == 2 and r["summary"]["failed"] == 1
    assert r["verification"]["status"] == "PASS"


def test_listing_failure_without_a_folder_record_is_still_recorded(tmp_path):
    from simager.logical.engine import LogicalAcquisition
    acq = LogicalAcquisition([str(tmp_path)], None, buffer_mb=16, auto_tune=False)
    acq.enum_failures[os.path.normcase(str(tmp_path / "gone"))] = ("列挙失敗: x", "ACCESS_DENIED", str(tmp_path / "gone"), 0)
    acq._merge_enum_failures()
    (e,) = acq.entries
    assert e["type"] == "directory" and e["status"] == "FAILED" and e["error"] == "列挙失敗: x"
    assert e["unavailable"]["listing"] == "列挙失敗: x"


# ---------------------------------------------------------------- large files: read / hash / compress overlap
def _big_content(size: int) -> bytes:
    out, i = bytearray(), 0
    while len(out) < size:
        out += os.urandom(1 << 20) if i % 3 == 0 else (b"line %08d of compressible text\n" % i) * 30000
        i += 1
    return bytes(out[:size])


def _spec(src, tmp_path, compression="deflate", **perf):
    return {"mode": "logical", "sources": [str(src)],
            "output": {"dest_dir": str(tmp_path / "dest"), "base_name": "LOG01", "compression": compression, "level": 1},
            "perf": dict({"auto_tune": False, "buffer_mb": 256}, **perf), "hashes": ["md5", "sha1", "sha256"],
            "verify": True, "verify_independent": True, "case": {}, "work_dir": str(tmp_path / "work"),
            "log_dir": str(tmp_path / "logs")}


def _live_threads():
    import threading
    return [t.name for t in threading.enumerate() if t.name.split("-")[0] in ("hash", "read", "compress", "aff4l")]


def _run_capture(monkeypatch, spec, src, cancel=None, timeout=90):
    """Run the job in a thread (a hang fails the test); returns (result, acquisition)."""
    import threading
    from simager.logical.engine import LogicalAcquisition
    seen = []
    real = LogicalAcquisition.run

    def run(self, progress=None):
        seen.append(self)
        return real(self, progress)
    monkeypatch.setattr(LogicalAcquisition, "run", run)
    out = []
    th = threading.Thread(target=lambda: out.append(LogicalJob(spec, lambda e: None, cancel=cancel,
                                                                resolver=SplitResolver(src)).run()))
    th.start()
    th.join(timeout)
    assert not th.is_alive(), "job did not finish"
    return out[0], seen[0]


@pytest.mark.parametrize("compression,lookahead,buffer_mb", [("deflate", 3, 256), ("deflate", 1, 64), ("none", 3, 256),
                                                              ("snappy", 3, 256)])
def test_large_file_pipeline_digests(tmp_path, monkeypatch, compression, lookahead, buffer_mb):
    from simager.logical import engine
    monkeypatch.setattr(engine, "LOOKAHEAD", lookahead)
    src = tmp_path / "big"
    data = _big_content((70 << 20) + 12345)          # 3 bevies, the last one is not a multiple of 32 KiB
    write(os.path.join(src, "x.bin"), data)
    write(os.path.join(src, "small.txt"), b"tiny")
    r, acq = _run_capture(monkeypatch, _spec(src, tmp_path, compression, buffer_mb=buffer_mb), src)
    assert r["status"] == "COMPLETE", (r["messages"], r.get("failures"))
    assert r["verification"]["status"] == "PASS", r["verification"]
    assert r["summary"]["bytes"] == len(data) + 4 and r["summary"]["ok"] == 2
    man = json.loads((tmp_path / "dest" / "LOG01.manifest.json").read_bytes())
    e = [x for x in man["entries"] if x["original_path"].endswith("x.bin")][0]
    assert e["size"] == len(data) and e["status"] == "OK"
    for name in ("md5", "sha1", "sha256"):
        assert e["hashes"][name] == hashlib.new(name, data).hexdigest()
    rd = Aff4LReader(str(tmp_path / "dest" / "LOG01.aff4"))
    assert hashlib.sha256(b"".join(rd.iter_content(rd.images[e["original_path"]]))).hexdigest() == e["hashes"]["sha256"]
    rd.close()
    assert acq.budget.used == 0 and acq.moved["hash"] >= len(data) and acq.busy["hash"] > 0
    assert not _live_threads()


def test_large_file_cancel_in_the_middle(tmp_path, monkeypatch):
    import threading
    src = tmp_path / "big"
    write(os.path.join(src, "x.bin"), _big_content(100 << 20))
    cancel, calls, real = threading.Event(), [0], fi.read_into

    def read_into(h, buf, n):
        calls[0] += 1
        if calls[0] == 50:
            cancel.set()
        return real(h, buf, n)
    monkeypatch.setattr(fi, "read_into", read_into)
    r, acq = _run_capture(monkeypatch, _spec(src, tmp_path, buffer_mb=64), src, cancel=cancel)
    assert r["status"] == "CANCELLED", (r["status"], r["messages"])
    assert acq.budget.used == 0
    assert not os.path.exists(tmp_path / "dest" / "LOG01.aff4")
    assert not _live_threads()


@pytest.mark.parametrize("fail_at", [3, 40, 75])
def test_large_file_read_error_in_the_middle(tmp_path, monkeypatch, fail_at):
    src = tmp_path / "big"
    write(os.path.join(src, "x.bin"), _big_content(100 << 20))
    write(os.path.join(src, "ok.txt"), b"fine")
    calls, real = [0], fi.read_into

    def read_into(h, buf, n):
        calls[0] += 1
        if n == 1 << 20 and calls[0] >= fail_at:
            raise OSError(13, "アクセスが拒否されました", None, 5)
        return real(h, buf, n)
    monkeypatch.setattr(fi, "read_into", read_into)
    r, acq = _run_capture(monkeypatch, _spec(src, tmp_path), src)
    assert r["status"] == "PARTIAL", (r["status"], r["messages"])
    bad = [e for e in acq.entries if e["original_path"].endswith("x.bin")][0]
    assert bad["status"] == "FAILED" and "読み取り失敗" in bad["error"]
    assert r["summary"]["failed"] == 1 and r["summary"]["ok"] == 1
    assert acq.budget.used == 0
    assert not _live_threads()


def test_memory_section_in_job_result_and_text_report(tmp_path):
    from simager.logical.job import text_report
    src = tmp_path / "m"
    write(os.path.join(src, "a.bin"), os.urandom(3 << 20))
    r, _ = run_job(src, tmp_path, memory_auto=True)
    mem = r["autotune"]["memory"]
    assert mem["mode"] == "自動" and isinstance(mem["final"], int) and mem["history"] == []
    assert "自動" in r["autotune"]["memory_text"]
    txt = open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert "メモリ上限の方式: 自動" in txt
    r["autotune"]["memory"]["history"] = [{"elapsed": 12.0, "before": 768 << 20, "after": 1152 << 20,
                                           "reason": "上限付近で待ちが続いたため拡大"}]
    out = text_report(r)
    assert "メモリ上限の方式: 自動  最終" in out and "変更 1 回" in out
    assert "+12.0s 768 MiB → 1,152 MiB（上限付近で待ちが続いたため拡大）" in out


def test_manual_memory_mode_in_result(tmp_path):
    src = tmp_path / "m"
    write(os.path.join(src, "a.bin"), os.urandom(3 << 20))
    r, _ = run_job(src, tmp_path)
    assert r["autotune"]["memory"]["mode"] == "手動" and r["autotune"]["memory"]["history"] == []
    assert r["autotune"]["memory"]["final"] > 0


def _file_hashes(path):
    data = open(path, "rb").read()
    return {"md5": hashlib.md5(data).hexdigest(), "sha1": hashlib.sha1(data).hexdigest(), "sha256": sha(data)}


def test_container_hash_recorded_in_log_and_manifest(tmp_path):
    src = tmp_path / "取得 元"
    write(os.path.join(src, "メモ.txt"), "こんにちは".encode())
    write(os.path.join(src, "sub", "b.bin"), os.urandom(70000))
    r, events = run_job(src, tmp_path)
    assert r["status"] == "COMPLETE" and r["verification"]["status"] == "PASS"
    container = str(tmp_path / "dest" / "LOG01.aff4")
    assert r["container_hashes"] == _file_hashes(container)
    assert r["container_size"] == os.path.getsize(container)
    log = json.load(open([f for f in r["log_files"] if f.endswith(".log.json")][0], encoding="utf-8"))
    assert log["container_hashes"] == r["container_hashes"]
    txt = open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert "[コンテナのハッシュ]" in txt and r["container_hashes"]["sha256"] in txt
    man = json.loads((tmp_path / "dest" / "LOG01.manifest.json").read_bytes())
    assert man["container_hashes"] == r["container_hashes"]
    assert any(e.get("type") == "stage" and e.get("stage") == "hash" for e in events)


def _verify_only(files, fmt, tmp_path, expected=None):
    import threading
    from simager.verification import standalone
    return standalone.run_verify_job({"files": files, "format": fmt, "expected": expected or {},
                                      "log_dir": str(tmp_path / "vlogs"), "hashes": ["md5", "sha256"]},
                                     lambda e: None, threading.Event())


def test_image_verification_tab_reads_aff4l(tree, tmp_path):
    from simager.verification import standalone
    src, _files = tree
    r, _ = run_job(src, tmp_path)
    container = str(tmp_path / "dest" / "LOG01.aff4")
    fmt, files = standalone.detect(container)
    assert (fmt, files) == ("AFF4-L", [os.path.normpath(container)])
    ref = standalone.reference_from_log([f for f in r["log_files"] if f.endswith(".log.json")][0])
    assert ref["format"] == "AFF4-L" and ref["files"] == [container]
    assert ref["hashes"] == {k: v for k, v in r["container_hashes"].items()}
    v = _verify_only(files, fmt, tmp_path, ref["hashes"])["verification"]
    assert v["status"] == "PASS", v
    assert len(v["comparisons"]) == 3 and all(c["match"] for c in v["comparisons"])
    assert [x["status"] for x in v["logical"]["readers"]] == ["PASS", "PASS"]
    assert v["logical"]["reference"].endswith("LOG01.manifest.json")
    rep = standalone.text_report(_verify_only(files, fmt, tmp_path, ref["hashes"]))
    assert "AFF4-L" in rep and "dataStream" not in rep
    wrong = dict(ref["hashes"], md5="0" * 32)
    assert _verify_only(files, fmt, tmp_path, wrong)["verification"]["status"] == "FAIL"


def test_aff4l_verification_without_manifest_or_container_hash(tmp_path):
    """Logs from before the container hash existed, and a container copied without its manifest."""
    from simager.verification import standalone
    src = tmp_path / "s"
    write(os.path.join(src, "a.txt"), b"hello")
    write(os.path.join(src, "b.bin"), os.urandom(50000))
    r, _ = run_job(src, tmp_path)
    log_path = [f for f in r["log_files"] if f.endswith(".log.json")][0]
    old = json.load(open(log_path, encoding="utf-8"))
    old.pop("container_hashes")
    old_path = tmp_path / "old.log.json"
    old_path.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    ref = standalone.reference_from_log(str(old_path))
    assert ref["hashes"] == {} and ref["format"] == "AFF4-L"
    os.remove(tmp_path / "dest" / "LOG01.manifest.json")
    container = str(tmp_path / "dest" / "LOG01.aff4")
    v = _verify_only([container], "AFF4-L", tmp_path)["verification"]
    assert v["status"] == "PASS", v
    assert "manifest が見つかりません" in v["logical"]["reference"]
    assert [x["files_expected"] for x in v["logical"]["readers"]] == [2, 2]


def test_physical_aff4_still_detected_as_aff4(tmp_path):
    import hashlib
    import types
    import zipfile as zf
    from simager.engine.formats.aff4 import Aff4Writer
    from simager.engine.reader import SegmentError
    from simager.verification import standalone
    data = bytes(range(256)) * 64
    w = Aff4Writer([str(tmp_path / "phys")], len(data), 512, chunk_size=4096, chunks_per_segment=4)
    w.open()
    blk = types.SimpleNamespace(data=data, offset=0)
    w.write(blk, w.prepare(blk))
    w.finalize({"md5": hashlib.md5(data).hexdigest()}, [])
    w.commit()
    assert standalone.detect(str(tmp_path / "phys.aff4"))[0] == "AFF4"
    p = tmp_path / "broken.aff4"
    with zf.ZipFile(p, "w") as z:
        z.writestr("information.turtle", "<aff4://x> a aff4:ImageStream ; aff4:dataStream <aff4://y> .")
    with pytest.raises(SegmentError, match="AFF4"):
        standalone.detect(str(p))


def test_usb_source_is_recorded_in_logical_log(monkeypatch):
    from simager.logical import job as lj
    from simager.winapi import setupapi
    usb = {"instance_id": r"USB\VID_0781&PID_5581\4C530001", "vid": "0781", "pid": "5581", "serial": "4C530001",
           "serial_from_device": True, "description": "SanDisk Ultra", "location": "Port_#0003.Hub_#0001",
           "service": "USBSTOR"}
    monkeypatch.setattr(setupapi, "disk_interfaces", lambda: {7: {"usb": usb}, 8: {}})
    details = []
    assert lj.usb_devices_of([7, 8], True, details) == [usb]
    assert lj.usb_devices_of([7], False, details) == []
    txt = lj.text_report({"status": "COMPLETE", "media": {"sources": [
        {"path": r"E:\data", "kind": "USB", "detail": "PhysicalDrive7", "usb_devices": [usb]},
        {"path": r"C:\x", "kind": "SSD", "detail": "PhysicalDrive0"}]}})
    assert r"USB\VID_0781&PID_5581\4C530001" in txt and "Port_#0003.Hub_#0001" in txt and "USBSTOR" in txt


def _junction(target, link):
    import _winapi
    _winapi.CreateJunction(str(target), str(link))


def test_a_link_given_as_the_source_counts_the_disk_holding_the_link(tmp_path):
    from simager.logical.job import source_spec
    target = tmp_path / "target"
    target.mkdir()
    holder = tmp_path / "holder"
    holder.mkdir()
    link = holder / "link"
    _junction(target, link)

    class Following(checks.Resolver):
        def resolve(self, path):
            p = os.path.normcase(os.path.abspath(path))
            n = 90 if p.startswith(os.path.normcase(str(link))) else 91 if p.startswith(os.path.normcase(str(holder))) else 92
            return Location(path=path, kind="local", disk_numbers=[n])

    assert source_spec([str(link)], Following()).disk_numbers == [90, 91]
    assert source_spec([str(target)], Following()).disk_numbers == [92]


def test_a_junction_given_as_the_source_is_recorded_not_followed(tmp_path):
    target = tmp_path / "target"
    write(os.path.join(target, "inside.txt"), b"must not be read")
    holder = tmp_path / "holder"
    holder.mkdir()
    link = holder / "link"
    _junction(target, link)
    spec = {"mode": "logical", "sources": [str(link)],
            "output": {"dest_dir": str(tmp_path / "dest"), "base_name": "LOG01", "compression": "deflate", "level": 1},
            "perf": {"auto_tune": False, "buffer_mb": 64}, "hashes": ["sha256"], "verify": False,
            "case": {}, "work_dir": str(tmp_path / "work"), "log_dir": str(tmp_path / "logs")}
    events = []
    r = LogicalJob(spec, events.append, resolver=SplitResolver(holder)).run()
    assert r["status"] == "COMPLETE", (r["messages"], r.get("failures"))
    man = json.loads((tmp_path / "dest" / "LOG01.manifest.json").read_bytes())
    paths = [e["original_path"] for e in man["entries"]]
    assert paths == [str(link)], paths
    assert man["entries"][0]["reparse"]
    assert any("リンク先はたどらず" in (e.get("message") or "") for e in events)
@pytest.mark.parametrize("stage", ["hash", "verify"])
def test_stopping_the_verification_keeps_a_complete_result_without_a_verification_line(tree, tmp_path, stage):
    import threading
    from simager.gui.announce import outcome
    src, _files = tree
    verify_cancel, events = threading.Event(), []

    def emit(e):
        events.append(e)
        if e.get("type") == "stage" and e.get("stage") == stage:
            verify_cancel.set()
    r = LogicalJob(_spec(src, tmp_path), emit, resolver=SplitResolver(src), verify_cancel=verify_cancel).run()
    container = str(tmp_path / "dest" / "LOG01.aff4")
    assert r["status"] == "COMPLETE" and r["verification"] == {"status": "SKIPPED"}, r["messages"]
    assert outcome(r) == "done" and r["output_files"][0] == container
    assert ("container_hashes" in r) == (stage == "verify")
    assert [e["files"] for e in events if e["type"] == "acquired"] == [[container]]
    assert sum(e["type"] == "verify_skipped" for e in events) == 1
    txt = open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert "検証" not in txt and "SKIPPED" not in txt and "中止" not in txt


def test_reader_reads_any_part_of_any_file(tree, tmp_path):
    src, files = tree
    r, _ = run_job(src, tmp_path)
    assert r["status"] == "COMPLETE"
    rd = Aff4LReader(str(tmp_path / "dest" / "LOG01.aff4"))
    try:
        kinds = set()
        for rel, data in files.items():
            rec = rd.images[os.path.normpath(os.path.join(str(src), rel))]
            kinds.add(rec["stream"])
            assert rd.read_at(rec, 0, len(data) + 10) == data
            for off in (0, 1, 32767, 32768, 32769, len(data) // 2, max(len(data) - 3, 0), len(data)):
                assert rd.read_at(rec, off, 70000) == data[off:off + 70000], (rel, off)
            assert rec["modified"] and rec["created"]
        assert kinds == {True, False}
        big = rd.images[os.path.normpath(os.path.join(str(src), "sub/大きい.bin"))]
        assert rd.read_at(big, big["size"] - 4, 100) == b"tail"
    finally:
        rd.close()


def test_folder_tree_of_the_container(tree, tmp_path):
    from simager.gui.aff4l_content import build_tree, local_time
    src, files = tree
    run_job(src, tmp_path)
    rd = Aff4LReader(str(tmp_path / "dest" / "LOG01.aff4"))
    try:
        top = build_tree(rd)
        node = top
        parts = os.path.normpath(str(src)).split("\\")
        node = top.children[parts[0].lower()]
        for p in parts[1:]:
            node = node.children[p.lower()]
        assert node.name == "証拠 src" and node.kind == "dir"
        names = [s.texts[0] for s in node.specs()]
        assert names.index("sub") < names.index("a.txt")
        f = node.children["sub"].children["大きい.bin"]
        assert f.kind == "file" and f.size == len(files["sub/大きい.bin"])
        assert f.read_at(f.size - 4, 10) == b"tail" and f.read_head(5) == files["sub/大きい.bin"][:5]
        assert f.mtime_str == local_time(f.rec["modified"]) and f.mtime_str[:2] == "20"
        assert node.children["a.txt:secret"].read_head(100) == b"hidden ads data"
    finally:
        rd.close()


@pytest.mark.parametrize("this_pc,ntp_on,asked", [(True, True, True), (True, False, False), (False, True, False)])
def test_time_server_is_asked_after_the_container_only_for_sources_on_this_pc(tree, tmp_path, monkeypatch,
                                                                              this_pc, ntp_on, asked):
    from simager.device import ntp
    from simager.logical import job as ljob
    src, _files = tree
    calls, events = [], []
    monkeypatch.setattr(ljob, "on_this_pc", lambda medium: this_pc)
    monkeypatch.setattr(ntp, "check", lambda: (calls.append(os.path.exists(tmp_path / "dest" / "LOG01.aff4")),
                                               {"server": "ntp.test", "address": "192.0.2.1", "stratum": 1,
                                                "server_time": "s", "pc_time": "p", "offset_seconds": 2.0,
                                                "delay_seconds": 0.01})[1])
    spec = dict(_spec(src, tmp_path), ntp=ntp_on)
    r = LogicalJob(spec, events.append, resolver=SplitResolver(src)).run()
    assert r["status"] == "COMPLETE"
    assert calls == ([True] if asked else [])
    stages = [e["stage"] for e in events if e["type"] == "stage"]
    assert ("ntp" in stages) is asked
    if asked:
        assert stages.index("finalize") < stages.index("ntp") < stages.index("verify")
    txt = open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert ("ntp.test" in txt) is asked
