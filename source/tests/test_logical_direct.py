"""論理保全のセクタ直接読みと取得開始時の $MFT 記録。

実ボリュームの代わりに、Windows 側のフォルダと同じ構成の NTFS イメージを「ボリューム」として読ませる。
中身だけ変えておき、manifest のハッシュでどちらの経路で読んだかを確かめる。
"""
import ctypes
import hashlib
import os
import struct
import time

import pytest

from fsimages import NtfsFile, Reparse, build_ntfs
from simager.device import rawfs
from simager.logical import job as logical_job
from simager.logical import rawsource as rs
from simager.winapi import fileinfo as fi
from simager.winapi import kernel as k
from test_logical import SplitResolver, lp, write

EPOCH_FT = 116444736000000000


def T(n):
    return 133000000000000000 + n * 10_000_000


SI_A, FN_A = (T(1), T(2), T(3), T(4)), (T(11), T(12), T(13), T(14))
LOG, USN = b"L" * 9000, b"U" * 5000
IMAGE_TREE = {
    "a.txt": NtfsFile(b"RAW-aaaa", si=SI_A, fn=FN_A, ads={"secret": b"RAW-ads"}, seq=3),
    "big.bin": NtfsFile(b"R" * 5000, si=SI_A, fn=FN_A),
    "locked.txt": NtfsFile(b"RAW-lock", si=SI_A, fn=FN_A),
    "stale.txt": NtfsFile(b"RAW-stale-longer", si=SI_A, fn=FN_A),
    "Dir": {"x.txt": NtfsFile(b"RAW-x", si=SI_A, fn=FN_A)},
    "wof.bin": Reparse(tag=0x80000017),     # Windows hides the WOF tag: only the disk shows it
}
WIN_TREE = {"a.txt": b"WIN-aaaa", "big.bin": b"W" * 5000, "locked.txt": b"WIN-lock", "stale.txt": b"WIN-stale",
            "Dir/x.txt": b"WIN-x", "wof.bin": b"WIN-wo"}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def ft_of(p):
    return os.stat(lp(p)).st_atime_ns // 100 + EPOCH_FT


def set_times(p, atime_ft, mtime_ft=None):
    st = os.stat(lp(p))
    m = (mtime_ft - EPOCH_FT) * 100 if mtime_ft else st.st_mtime_ns
    os.utime(lp(p), ns=((atime_ft - EPOCH_FT) * 100, m))


def file_id(p):
    h = fi.open_object(str(p), want_data=False)
    try:
        return fi.handle_metadata(h)["file_id"]
    finally:
        k.close(h)


@pytest.fixture
def image(tmp_path):
    p = tmp_path / "vol.img"
    p.write_bytes(build_ntfs(IMAGE_TREE, logfile=LOG, usn=(5, USN)))
    return p


def volume(src, image):
    return rs.RawVolume(str(src) + "\\", "test-image", "NTFS", None, opener=lambda: rawfs.ImageReader(str(image)))


# ---------------------------------------------------------------- rawsource alone
def test_listing_lookup_and_reads(tmp_path, image):
    v = volume(tmp_path / "X", image)
    try:
        root = {i.name for i in v.list_dir(v.root_inum)}
        assert root == {"a.txt", "big.bin", "locked.txt", "stale.txt", "Dir", "wof.bin"}
        assert next(i for i in v.list_dir(v.root_inum) if i.name == "wof.bin").reparse_tag == 0x80000017
        assert next(i for i in v.list_dir(v.root_inum) if i.name == "a.txt").reparse_tag is None
        assert "$MFT" in {i.name for i in v.list_dir(v.root_inum, system=True)}
        it = v.lookup(str(tmp_path / "X" / "dir" / "X.TXT"))
        assert (it.size, it.is_dir) == (5, False)
        a = v.lookup(str(tmp_path / "X" / "a.txt"))
        assert a.seq == 3 and a.times["modified"] == SI_A[1]

        def read_all(f):
            buf, out = (ctypes.c_char * 4096)(), b""
            while True:
                n = f.read_into(buf, 4096)
                if not n:
                    return out
                out += bytes(buf[:n])
        assert read_all(v.open_file(a.inode, a.seq)) == b"RAW-aaaa"
        assert read_all(v.open_file(a.inode, a.seq, "secret")) == b"RAW-ads"
        b = v.lookup(str(tmp_path / "X" / "big.bin"))
        assert read_all(v.open_file(b.inode, b.seq)) == b"R" * 5000
        with pytest.raises(rs.RawError):
            read_all(v.open_file(a.inode, a.seq + 1))
        uj = v.lookup(str(tmp_path / "X" / "$Extend" / "$UsnJrnl"))
        size, skip = v.stream_layout(uj.inode, "$J")
        assert (size, skip) == (5 * 4096 + len(USN), 5 * 4096)
        assert read_all(v.open_file(uj.inode, None, "$J", skip)) == USN
    finally:
        v.close()


def test_mft_copy_and_record_times(tmp_path, image):
    v = volume(tmp_path / "X", image)
    try:
        dest = tmp_path / "mft.bin"
        size = rs.copy_mft(v, str(dest))
        assert size == dest.stat().st_size == 32 * 4096
        snap = rs.MftSnapshot(str(dest), v.record_size)
        a = v.lookup(str(tmp_path / "X" / "a.txt"))
        r = snap.record(a.inode)
        assert (r["seq"], r["in_use"], r["torn"]) == (3, True, False)
        assert r["si"] == SI_A and r["fn"] == FN_A and r["fn_name"] == "a.txt"
        assert snap.record(10_000) is None
        snap.close()
        raw = bytearray(dest.read_bytes()[a.inode * 4096:(a.inode + 1) * 4096])
        raw[1022:1024] = b"\x99\x99"
        assert rs.parse_record(raw)["torn"] is True
    finally:
        v.close()


def test_parse_file_id():
    assert rs.parse_file_id("6344867B093D715D:0000000000000000007500000006C38F") == (0x093D715D, 0x6C38F, 0x75)
    assert rs.parse_file_id(None) is None and rs.parse_file_id("bad") is None


def test_prepare_falls_back_with_a_reason():
    logs = []

    def resolve(p):
        if p.startswith("\\\\"):
            raise OSError("no volume")
        return ("D:\\", "dev-" + p[0], "ReFS" if p[0] == "E" else "NTFS", 1)

    def make(root, device, kind, serial):
        raise rs.RawError("denied")
    out = rs.prepare(["\\\\srv\\share\\x", "E:\\a", "D:\\b"], logs.append, resolve=resolve, make=make)
    assert out == [None, None, None]
    assert len(logs) == 3 and "ReFS" in logs[1] and "denied" in logs[2]


# ---------------------------------------------------------------- whole job
def _windows_side(tmp_path):
    src = tmp_path / "vol"
    for rel, data in WIN_TREE.items():
        write(os.path.join(src, rel), data)
    with open(lp(src / "a.txt") + ":secret", "wb") as f:
        f.write(b"WIN-ads")
    return src


def test_job_reads_the_disk_directly_and_keeps_access_times(tmp_path, image, monkeypatch):
    src = _windows_side(tmp_path)
    v0 = volume(src, image)
    ids = {}
    for p in [src, src / "Dir"] + [src / rel for rel in WIN_TREE]:
        it = v0.lookup(str(p))
        ids[file_id(p)] = (0, it.inode, it.seq)
    v0.close()
    real_parse = rs.parse_file_id
    monkeypatch.setattr(rs, "parse_file_id", lambda f: ids.get(f) or real_parse(f))
    monkeypatch.setattr(logical_job.rawsource, "prepare", lambda sources, log: [volume(src, image)])

    old = T(-86400 * 40)
    for rel in WIN_TREE:
        set_times(src / rel, old, SI_A[1])
    for d in (src / "Dir", src):
        set_times(d, old)
    before = {p: ft_of(p) for p in [src, src / "Dir"] + [src / rel for rel in WIN_TREE]}

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = ctypes.c_void_p
    h = k32.CreateFileW(str(src / "locked.txt"), 0x80000000, 0, None, 3, 0, None)
    spec = {"mode": "logical", "sources": [str(src)],
            "output": {"dest_dir": str(tmp_path / "dest"), "base_name": "RAW01", "compression": "deflate", "level": 1},
            "perf": {"auto_tune": False, "buffer_mb": 256}, "hashes": ["md5", "sha256"], "verify": True,
            "verify_independent": True, "work_dir": str(tmp_path / "work"), "log_dir": str(tmp_path / "logs")}
    try:
        r = logical_job.LogicalJob(spec, lambda e: None, resolver=SplitResolver(src)).run()
    finally:
        k32.CloseHandle(ctypes.c_void_p(h))

    assert r["status"] == "COMPLETE", r.get("failures") or r["messages"]
    assert r["verification"]["status"] == "PASS"
    import json
    man = json.loads((tmp_path / "dest" / "RAW01.manifest.json").read_text(encoding="utf-8"))["entries"]
    by = {e["original_path"][len(str(src)) + 1:]: e for e in man}
    assert by["a.txt"]["read_via"] == "raw" and by["a.txt"]["hashes"]["sha256"] == sha(b"RAW-aaaa")
    assert by["a.txt:secret"]["read_via"] == "raw" and by["a.txt:secret"]["hashes"]["sha256"] == sha(b"RAW-ads")
    assert by["big.bin"]["hashes"]["sha256"] == sha(b"R" * 5000)
    assert by["locked.txt"]["status"] == "OK" and by["locked.txt"]["hashes"]["sha256"] == sha(b"RAW-lock")
    assert by["Dir\\x.txt"]["hashes"]["sha256"] == sha(b"RAW-x")
    w = by["wof.bin"]
    assert w["read_via"] == "windows" and "WOF" in w["read_note"] and w["hashes"]["sha256"] == sha(b"WIN-wo")
    st = by["stale.txt"]
    assert st["read_via"] == "windows" and "ディスク上の記録" in st["read_note"]
    assert st["hashes"]["sha256"] == sha(b"WIN-stale")

    a = by["a.txt"]
    assert a["mft_record"].endswith("-3")
    assert (a["disk_created"], a["disk_modified"], a["disk_changed"], a["disk_accessed"]) == tuple(
        fi.filetime_iso(t) for t in SI_A)
    assert (a["fn_created"], a["fn_modified"], a["fn_changed"], a["fn_accessed"]) == tuple(
        fi.filetime_iso(t) for t in FN_A)
    assert by["a.txt:secret"]["fn_created"] == a["fn_created"]

    assert by["$MFT"]["read_via"] == "raw" and by["$MFT"]["size"] == 32 * 4096
    img = image.read_bytes()
    assert by["$MFT"]["hashes"]["sha256"] == sha(img[4 * 4096:36 * 4096])
    assert by["$LogFile"]["hashes"]["sha256"] == sha(LOG)
    j = by["$Extend\\$UsnJrnl:$J"]
    assert j["type"] == "ads" and j["size"] == len(USN) and j["hashes"]["sha256"] == sha(USN)
    assert "20,480" in j["read_note"]

    after = {p: ft_of(p) for p in before}
    changed = {os.path.relpath(p, src) for p in before if after[p] != before[p]}
    assert changed <= {"stale.txt", "wof.bin"}, changed
    if logical_job.last_access_setting().get("enabled"):
        assert changed == {"stale.txt", "wof.bin"}

    assert not list((tmp_path / "dest").glob("*.tmp"))
    txt = next((tmp_path / "logs").glob("*.log.txt")).read_text(encoding="utf-8-sig")
    assert "[セクタ直接読みと取得開始時の記録]" in txt and "$MFT" in txt
    assert "セクタ直接読み 8 件" in txt and "Windows 経由 2 件" in txt
    csv = (tmp_path / "dest" / "RAW01.manifest.csv").read_bytes().decode("utf-8-sig")
    assert "$FILE_NAME 作成日時(UTC)" in csv and "セクタ直接読み" in csv


def test_windows_listing_records_folder_times_before_listing(tmp_path):
    src = tmp_path / "srcw"
    write(os.path.join(src, "d1", "d2", "f.txt"), b"x")
    old = T(-86400 * 40)
    for d in (src / "d1" / "d2", src / "d1", src):
        set_times(d, old)
    spec = {"mode": "logical", "sources": [str(src)], "direct_read": False,
            "output": {"dest_dir": str(tmp_path / "dest"), "base_name": "W01", "compression": "deflate", "level": 1},
            "perf": {"auto_tune": False, "buffer_mb": 256, "enumerate_workers": 4, "metadata_workers": 4},
            "hashes": ["sha256"], "verify": False, "work_dir": str(tmp_path / "work"),
            "log_dir": str(tmp_path / "logs")}
    r = logical_job.LogicalJob(spec, lambda e: None, resolver=SplitResolver(src)).run()
    assert r["status"] == "COMPLETE"
    import json
    man = json.loads((tmp_path / "dest" / "W01.manifest.json").read_text(encoding="utf-8"))["entries"]
    dirs = {e["original_path"]: e["accessed"] for e in man if e["type"] == "directory"}
    assert set(dirs.values()) == {fi.filetime_iso(old)}, dirs
    assert all(e["read_via"] == "windows" for e in man if e["type"] == "file")
    if logical_job.last_access_setting().get("enabled"):
        assert ft_of(src / "d1") != old     # the Windows listing did update it, after the time was recorded


def test_job_on_fat_reads_directly_without_mft(tmp_path, monkeypatch):
    from fsimages import build_fat
    src = tmp_path / "fatvol"
    write(os.path.join(src, "readme.txt"), b"WIN-read")
    write(os.path.join(src, "SUB", "a.bin"), b"WIN")
    img = tmp_path / "fat.img"
    img.write_bytes(build_fat({"readme.txt": b"RAW-read", "SUB": {"a.bin": b"RAW"}}))
    monkeypatch.setattr(logical_job.rawsource, "prepare", lambda sources, log: [
        rs.RawVolume(str(src) + "\\", "fat", "FAT", None, opener=lambda: rawfs.ImageReader(str(img)))])
    spec = {"mode": "logical", "sources": [str(src)],
            "output": {"dest_dir": str(tmp_path / "dest"), "base_name": "FAT01", "compression": "deflate", "level": 1},
            "perf": {"auto_tune": False, "buffer_mb": 256}, "hashes": ["sha256"], "verify": True,
            "verify_independent": False, "work_dir": str(tmp_path / "work"), "log_dir": str(tmp_path / "logs")}
    r = logical_job.LogicalJob(spec, lambda e: None, resolver=SplitResolver(src)).run()
    assert r["status"] == "COMPLETE", r.get("failures") or r["messages"]
    import json
    man = json.loads((tmp_path / "dest" / "FAT01.manifest.json").read_text(encoding="utf-8"))["entries"]
    by = {os.path.relpath(e["original_path"], src): e for e in man}
    assert by["readme.txt"]["read_via"] == "raw" and by["readme.txt"]["hashes"]["sha256"] == sha(b"RAW-read")
    assert by[os.path.join("SUB", "a.bin")]["hashes"]["sha256"] == sha(b"RAW")
    assert by["readme.txt"]["disk_modified"] and by["readme.txt"]["mft_record"] is None
    assert not any("$MFT" in p for p in by) and r["direct_read"]["volumes"] == []


def _record(attrs: bytes, size: int = 512) -> bytearray:
    rec = bytearray(size)
    rec[:4] = b"FILE"
    struct.pack_into("<HH", rec, 4, 0x30, 1)
    struct.pack_into("<H", rec, 0x14, 0x38)
    rec[0x38:0x38 + len(attrs)] = attrs
    return rec


def test_parse_record_stops_at_a_resident_header_too_short_for_its_value_fields():
    short = struct.pack("<II", 0x30, 16) + b"\0" * 8
    rec = _record(b"", 0x38 + 16)
    rec[0x38:0x38 + 16] = short
    out = rs.parse_record(rec)
    assert out is not None and out["fn"] is None
    body = struct.pack("<4Q", 1, 2, 3, 4)
    over = struct.pack("<IIBBHHH", 0x10, 24, 0, 0, 0, 0, 0) + struct.pack("<IH", 400, 24) + b"\0\0"
    out = rs.parse_record(_record(over + struct.pack("<I", 0xFFFFFFFF)))
    assert out["si"] is None
    good = struct.pack("<IIBBHHH", 0x10, 24 + 32, 0, 0, 0, 0, 0) + struct.pack("<IH", 32, 24) + b"\0\0" + body
    assert rs.parse_record(_record(good + struct.pack("<I", 0xFFFFFFFF)))["si"] == (1, 2, 3, 4)
