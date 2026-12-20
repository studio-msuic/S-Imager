"""Files hit by unread ranges inside a BitLocker partition: opened with a key, and the ranges followed into the
decrypted volume (the first sectors live where BitLocker moved them)."""
import csv
import os
import struct

import fsimages
from simager.device import bitlocker_fve as BF
from simager.rescue import affected as A
from test_bitlocker_fve import RP, SS, ccm_entry, encrypt, entry, key_entry, vmk_entry

MiB = 1 << 20
TREE = {"A.TXT": b"a" * 5000, "DIR": {"B.BIN": b"b" * 20000, "C.TXT": b"c" * 100}, "big.dat": b"x" * 70000}
HDR_SECTORS = 64              # 32 KiB: the $MFT of the test volume (cluster 4) is among the moved sectors


def bitlocker_around(plain: bytes, rp: str = RP, method: int = 0x8004, seed: int = 5):
    """The NTFS ``plain`` as BitLocker writes it: encrypted, first sectors moved to the end, metadata blocks."""
    import random
    rnd = random.Random(seed)
    size = len(plain)
    hdr_off, blocks = size - 4 * MiB, (size - 3 * MiB, size - 2 * MiB, size - MiB)
    assert not any(plain[hdr_off:])
    fvek = bytes(rnd.getrandbits(8) for _ in range(BF.KEY_BYTES[method]))
    vmk = bytes(rnd.getrandbits(8) for _ in range(32))
    salt = bytes(rnd.getrandbits(8) for _ in range(16))
    sk = BF.recovery_password_key(rp, salt)
    entries = vmk_entry(0x0800, entry(0, BF.V_STRETCH, struct.pack("<I", 0x1000) + salt)
                        + ccm_entry(sk, key_entry(0x2000, vmk), counter=2), guid=b"\x22" * 16)
    entries += ccm_entry(vmk, key_entry(method, fvek), etype=BF.ENTRY_FVEK, counter=3)
    meta = struct.pack("<IIII", 48 + len(entries), 1, 48, 48 + len(entries)) + b"\x33" * 16 + \
        struct.pack("<IHH", 4, method, 0) + b"\0" * 8 + entries
    raw = bytearray(encrypt(method, fvek, 0, plain))
    head_bytes = HDR_SECTORS * SS
    raw[hdr_off:hdr_off + head_bytes] = encrypt(method, fvek, hdr_off, plain[:head_bytes])
    vh = bytearray(SS)
    vh[3:11] = BF.SIGNATURE
    struct.pack_into("<H", vh, 11, SS)
    struct.pack_into("<QQQ", vh, 0xB0, *blocks)
    raw[0:SS] = vh
    for b in blocks:
        h = bytearray(64)
        h[0:8] = BF.SIGNATURE
        struct.pack_into("<HH", h, 8, 64, 2)
        struct.pack_into("<Q", h, 16, size)
        struct.pack_into("<I", h, 28, HDR_SECTORS)
        struct.pack_into("<QQQQ", h, 32, *blocks, hdr_off)
        raw[b:b + 64 + len(meta)] = bytes(h) + meta
    return bytes(raw), hdr_off


def make(tmp_path, name="RS01.dd"):
    plain = fsimages.build_ntfs(TREE, total_clusters=4096)
    raw, hdr_off = bitlocker_around(plain)
    data, spans = fsimages.build_mbr_disk([(0x07, raw)])
    p = tmp_path / name
    p.write_bytes(data)
    plain_disk, _ = fsimages.build_mbr_disk([(0x07, plain)])
    q = tmp_path / "plain.dd"
    q.write_bytes(plain_disk)
    return str(p), str(q), spans[0][0], hdr_off


def where(plain_path, size, name):
    a = A.find_affected(plain_path, 512, [{"offset": 0, "length": size, "state": "BAD"}])
    return {f["path"]: f for f in a["files"]}[name]["first_offset"]


def test_without_a_key_the_partition_is_reported_as_encrypted(tmp_path):
    img, plain, part, _ = make(tmp_path)
    b = where(plain, os.path.getsize(plain), "/DIR/B.BIN")
    a = A.find_affected(img, 512, [{"offset": b, "length": 4096, "state": "BAD"}])
    p = a["partitions"][0]
    assert p["fs"] == "BitLocker" and p["status"] == "bitlocker" and a["files"] == []
    assert A.needs_key(a) and any("暗号化" in s for s in A.summary_lines(a, str))


def test_a_recovery_password_finds_the_files_at_the_same_places(tmp_path):
    img, plain, part, hdr_off = make(tmp_path)
    b = where(plain, os.path.getsize(plain), "/DIR/B.BIN")
    bad = [{"offset": b + 4096, "length": 1024, "state": "NON_SCRAPED"},
           {"offset": part, "length": 512, "state": "BAD"}]
    keys, _ = A.keys_from([], texts=[f"回復キー {RP}"])
    a = A.find_affected(img, 512, bad, keys=keys)
    p = a["partitions"][0]
    assert p["status"] == "ok" and p["fs"] == "NTFS" and p["bitlocker"] == "回復パスワード"
    assert [(f["path"], f["affected"], f["first_offset"]) for f in a["files"]] == [("/DIR/B.BIN", 1024, b + 4096)]
    assert p["header_unread"] == 512 and not A.needs_key(a)
    lines = A.summary_lines(a, lambda n: f"{n:,} B")
    assert any("回復パスワードで復号" in s for s in lines) and any("管理領域" in s and "512 B" in s for s in lines)


def test_unread_moved_first_sectors_are_the_start_of_the_volume(tmp_path):
    img, plain, part, hdr_off = make(tmp_path)
    keys, _ = A.keys_from([], texts=[RP])
    moved = part + hdr_off + 4 * 4096 + 2 * 1024                  # $MFT record 2, as BitLocker moved it
    a = A.find_affected(img, 512, [{"offset": moved, "length": 1024, "state": "BAD"},
                                   {"offset": part + 4 * 4096, "length": 1024, "state": "BAD"}], keys=keys)
    files = {f["path"]: f for f in a["files"]}
    assert files["/$MFT"]["first_offset"] == moved and files["/$MFT"]["affected"] == 1024
    assert a["partitions"][0]["header_unread"] == 1024 and a["partitions"][0]["mft_records_unread"] == 1


def test_a_wrong_key_says_so(tmp_path):
    img, plain, part, _ = make(tmp_path)
    keys, _ = A.keys_from([], texts=["-".join(["111111"] * 8)])
    a = A.find_affected(img, 512, [{"offset": part + 2 * MiB, "length": 512, "state": "BAD"}], keys=keys)
    p = a["partitions"][0]
    assert p["status"] == "bitlocker" and "開けません" in p["message"]


SOURCE_ELSEWHERE = {"mode": "rescue", "source": {"kind": "disk", "fingerprint": {"number": 99}}}


def test_recheck_with_a_key_file_found_later_writes_a_new_csv(tmp_path):
    img, plain, part, _ = make(tmp_path)
    b = where(plain, os.path.getsize(plain), "/A.TXT")
    log = str(tmp_path / "RS01.log.json")
    open(log, "w").close()
    open(str(tmp_path / "RS01.affected_files.csv"), "w").close()
    result = {"output_files": [img], "sector_size": 512, "bad_ranges": [{"offset": b, "length": 512, "state": "BAD"}],
              "spec": SOURCE_ELSEWHERE}
    keyfile = tmp_path / "見つかった鍵" / "回復キー.txt"
    keyfile.parent.mkdir()
    keyfile.write_text(f"BitLocker 回復キー\n{RP}\n", encoding="utf-16")
    a = A.recheck(result, log, [str(keyfile)])
    assert a["key_files"] == ["回復キー.txt"] and a["csv"].endswith("RS01.affected_files_recheck.csv")
    rows = list(csv.reader(open(a["csv"], encoding="utf-8-sig")))
    assert rows[1][2] == "/A.TXT" and int(rows[1][7]) == b
    assert A.recheck(result, log, [str(keyfile)])["csv"].endswith("RS01.affected_files_recheck_2.csv")
    assert os.path.getsize(tmp_path / "RS01.affected_files.csv") == 0


def test_recheck_writes_nothing_where_the_source_disk_may_be(tmp_path, monkeypatch):
    from simager.safety import checks
    img, plain, part, _ = make(tmp_path)
    b = where(plain, os.path.getsize(plain), "/A.TXT")
    logs = tmp_path / "logs"
    logs.mkdir()
    log = str(logs / "RS01.rescue.log.json")
    result = {"output_files": [img], "sector_size": 512, "bad_ranges": [{"offset": b, "length": 512, "state": "BAD"}],
              "spec": SOURCE_ELSEWHERE}
    a = A.recheck(result, log, texts=[RP])                                  # the log is not there (another disk now)
    assert [f["path"] for f in a["files"]] == ["/A.TXT"] and a["csv_withheld"] == str(logs) and "csv" not in a
    open(log, "w").close()
    seen = []
    monkeypatch.setattr(checks, "safe_to_write_logs", lambda spec, *a: seen.append(spec) or False)
    a = A.recheck(result, log, texts=[RP])
    assert a["csv_withheld"] == str(logs) and seen[0]["log_dir"] == str(logs)
    assert seen[0]["source"] == SOURCE_ELSEWHERE["source"]
    assert os.listdir(logs) == ["RS01.rescue.log.json"]


def test_rescue_job_opens_bitlocker_with_a_key_file_it_is_given(tmp_path, monkeypatch):
    from simager.rescue.job import RescueJob, text_report
    from test_rescue import job_spec, patch_open
    (tmp_path / "src").mkdir()
    img, plain, part, _ = make(tmp_path / "src")
    b = where(plain, os.path.getsize(plain), "/DIR/B.BIN")
    patch_open(monkeypatch, img, {b // 512})
    keyfile = tmp_path / "鍵.bitlocker.txt"
    keyfile.write_text(f"回復パスワード: {RP}\n", encoding="utf-8-sig")
    spec = job_spec({"path": img}, tmp_path, bitlocker_key_files=[str(keyfile)])
    r = RescueJob(spec, lambda e: None).run()
    assert r["status"] == "COMPLETE_WITH_BAD_SECTORS"
    a = r["affected"]
    assert [f["path"] for f in a["files"]] == ["/DIR/B.BIN"] and a["partitions"][0]["bitlocker"] == "回復パスワード"
    assert "回復パスワードで復号" in text_report(r)
    rows = list(csv.reader(open(a["csv"], encoding="utf-8-sig")))
    assert rows[1][2] == "/DIR/B.BIN"
    assert RP not in open([f for f in r["log_files"] if f.endswith(".log.json")][0], encoding="utf-8").read()


# ---------------------------------------------------------------- 2026-12-19: management areas counted once
def test_moved_header_maps_only_to_the_start_and_metadata_is_a_management_area():
    from types import SimpleNamespace
    md = SimpleNamespace(header_sectors=16, sector_size=512, header_offset=40 * MiB,
                         block_offsets=(10 * MiB, 20 * MiB, 30 * MiB))
    head = 16 * 512
    bad = [{"offset": 0, "length": head, "state": "-"},                                   # the BitLocker header
           {"offset": md.header_offset, "length": head, "state": "-"},                   # the moved first sectors
           {"offset": 20 * MiB - 4096, "length": 8192, "state": "-"},                    # into a metadata block
           {"offset": 50 * MiB, "length": 4096, "state": "-"}]                           # file data
    out, managed = A.volume_ranges(A._Ranges(bad), 0, 60 * MiB, md)
    got = sorted((o["offset"], o["length"]) for o in out)
    assert got == [(0, head), (20 * MiB - 4096, 4096), (50 * MiB, 4096)]
    assert managed == head + 4096


def test_summary_does_not_count_the_management_area_twice():
    a = {"unread_total": 3 * 4096, "outside_partitions": 0, "files": [],
         "partitions": [{"number": 1, "fs": "NTFS", "offset": 0, "unread": 3 * 4096, "status": "ok",
                         "bitlocker": "回復パスワード", "header_unread": 2 * 4096, "files": 1, "in_files": 4096}]}
    text = "\n".join(A.summary_lines(a, lambda n: f"{n} B"))
    assert "管理領域（ヘッダー・メタデータ）" in text and "どのファイルにも当たらない 0 B" in text
    a["partitions"][0].update(header_unread=4096, in_files=3 * 4096)
    assert "どのファイルにも当たらない 0 B" in "\n".join(A.summary_lines(a, lambda n: f"{n} B"))
