"""読めていない範囲に当たるファイルの一覧（合成した FAT / NTFS イメージで確認）。"""
import csv
import io
import os

import fsimages as F
from simager.rescue import affected as A
from simager.rescue.job import RescueJob, text_report
from test_rescue import job_spec, patch_open

TREE = {"A.TXT": b"a" * 5000, "DIR": {"B.BIN": b"b" * 20000, "C.TXT": b"c" * 100}, "big.dat": b"x" * 70000}


def disk(tmp_path, kind="fat", name="d.img"):
    vol = F.build_ntfs(TREE) if kind == "ntfs" else F.build_fat(TREE)
    data, spans = F.build_mbr_disk([(0x07 if kind == "ntfs" else 0x0C, vol)])
    p = tmp_path / name
    p.write_bytes(data)
    return str(p), data, spans


def runs_of(path, data_len):
    a = A.find_affected(path, 512, [{"offset": 0, "length": data_len, "state": "BAD"}])
    return {f["path"]: f for f in a["files"]}


def test_partial_hit_names_only_that_file(tmp_path):
    p, data, _ = disk(tmp_path)
    whole = runs_of(p, len(data))
    b = whole["/DIR/B.BIN"]
    bad = [{"offset": b["first_offset"] + 4096, "length": 1024, "state": "NON_SCRAPED"},
           {"offset": len(data) - 4096, "length": 4096, "state": "BAD"}]
    a = A.find_affected(p, 512, bad)
    assert [(f["path"], f["affected"], f["states"]) for f in a["files"]] == [("/DIR/B.BIN", 1024, ["NON_SCRAPED"])]
    part = a["partitions"][0]
    assert part["fs"].startswith("FAT") and part["unread"] == 5120 and part["in_files"] == 1024 and part["files"] == 1
    lines = A.summary_lines(a, lambda n: f"{n:,} B")
    assert any("1 件に当たる" in s and "4,096 B" in s for s in lines)


def test_slack_after_end_of_file_is_not_counted(tmp_path):
    p, data, _ = disk(tmp_path)
    a_txt = runs_of(p, len(data))["/A.TXT"]
    a = A.find_affected(p, 512, [{"offset": a_txt["first_offset"] + 5000, "length": 1000, "state": "BAD"}])
    assert all(f["path"] != "/A.TXT" for f in a["files"])
    a = A.find_affected(p, 512, [{"offset": a_txt["first_offset"] + 4608, "length": 1000, "state": "BAD"}])
    assert [(f["path"], f["affected"]) for f in a["files"]] == [("/A.TXT", 392)]


def test_ntfs_reports_unread_mft_records_and_skips_clean_partitions(tmp_path):
    p, data, spans = disk(tmp_path, "ntfs")
    whole = runs_of(p, len(data))
    mft = whole["/$MFT"]
    a = A.find_affected(p, 512, [{"offset": mft["first_offset"] + 16 * 4096, "length": 8192, "state": "BAD"},
                                 {"offset": 0, "length": 512, "state": "BAD"}])
    part = a["partitions"][0]
    assert part["fs"] == "NTFS" and part["mft_records_unread"] == 2
    assert a["outside_partitions"] == 512
    assert any("約 2 件分のファイル記録" in s for s in A.summary_lines(a, str))
    a = A.find_affected(p, 512, [{"offset": 0, "length": 512, "state": "BAD"}])
    assert a["partitions"][0]["status"] == "skipped" and a["files"] == []


def test_bitlocker_and_unknown_partitions_are_reported_not_scanned(tmp_path):
    data, spans = F.build_mbr_disk([(0x07, F.fake_bitlocker(1 << 20)), (0x83, bytes(1 << 20))])
    p = tmp_path / "bl.img"
    p.write_bytes(data)
    a = A.find_affected(str(p), 512, [{"offset": s + 4096, "length": 512, "state": "BAD"} for s, _ in spans])
    assert [x["status"] for x in a["partitions"]] == ["bitlocker", "unsupported"]
    lines = A.summary_lines(a, str)
    assert any("BitLocker" in s for s in lines) and any("認識できない" in s for s in lines)


def test_rescue_job_lists_affected_files_in_logs(tmp_path, monkeypatch):
    p, data, _ = disk(tmp_path, name="src.img")
    big = runs_of(p, len(data))["/big.dat"]
    sector = big["first_offset"] // 512 + 3
    patch_open(monkeypatch, p, {sector})
    r = RescueJob(job_spec({"path": p}, tmp_path, "E01"), lambda e: None).run()
    assert r["status"] == "COMPLETE_WITH_BAD_SECTORS", r["messages"]
    assert [(f["path"], f["affected"]) for f in r["affected"]["files"]] == [("/big.dat", 512)]
    csv_path = r["affected"]["csv"]
    assert csv_path in r["log_files"] and os.path.isfile(csv_path)
    rows = list(csv.reader(io.StringIO(open(csv_path, encoding="utf-8-sig").read())))
    assert rows[1][2] == "/big.dat" and rows[1][6] == "512"
    txt = open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert "[読めていない範囲に当たるファイル]" in txt and "/big.dat" in txt and csv_path in txt
    assert "[読めていない範囲に当たるファイル]" in text_report(r)


def test_rescue_job_without_bad_sectors_skips_file_check(tmp_path, monkeypatch):
    p, _, _ = disk(tmp_path, name="src.img")
    patch_open(monkeypatch, p, set())
    r = RescueJob(job_spec({"path": p}, tmp_path), lambda e: None).run()
    assert r["status"] == "COMPLETE" and "affected" not in r
    assert "[読めていない範囲に当たるファイル]" not in text_report(r)


def test_affected_csv_escapes_cells_excel_would_run():
    text = A.to_csv([{"partition": 1, "fs": "NTFS", "path": "=HYPERLINK(\"x\")", "stream": "", "kind": "file",
                      "size": 1, "affected": 1, "first_offset": 0, "states": ["-bad"], "inode": 5}])
    row = list(csv.reader(io.StringIO(text)))[1]
    assert row[2] == "'=HYPERLINK(\"x\")" and row[8] == "'-bad"
