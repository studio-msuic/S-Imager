"""Intella 取込試験用の合成テストツリー（証拠ではない）と期待値ファイルを作る。

使い方: python tools\\intella_fixture.py <出力フォルダ> [--small-files 1000] [--large-mib 8]
"""
from __future__ import annotations

import argparse
import csv
import datetime
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from simager.winapi.fileinfo import long_path  # noqa: E402

MIB = 1 << 20
UTC = datetime.timezone.utc
FIXED_TIME = datetime.datetime(2001, 2, 3, 4, 5, 6, tzinfo=UTC).timestamp()
FIXED_TIME_2 = datetime.datetime(2015, 11, 30, 23, 59, 58, tzinfo=UTC).timestamp()


def det_bytes(seed: str, n: int) -> bytes:
    return hashlib.shake_256(seed.encode("utf-8")).digest(n) if n else b""


def _iso(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts, UTC).isoformat()


def _ensure_empty(out_dir: str) -> None:
    if os.path.exists(out_dir) and (not os.path.isdir(out_dir) or os.listdir(out_dir)):
        raise FileExistsError(f"出力フォルダが既に存在し空ではありません: {out_dir}")


def create_fixture(out_dir: str, small_files: int = 1000, large_mib: int = 8) -> dict:
    out_dir = os.path.abspath(str(out_dir))
    _ensure_empty(out_dir)
    root = os.path.join(out_dir, "fixture")
    os.makedirs(root, exist_ok=True)
    files: dict[str, bytes] = {}
    ads: dict[str, bytes] = {}
    times: dict[str, tuple[float, float]] = {}

    def text(s: str) -> bytes:
        return s.encode("utf-8")

    files["報告書_最終版.txt"] = text("これは最終版の報告書です。\n日本語の内容。\n")
    files["名前に 空白 が ある.txt"] = text("spaces in name\n")
    files["絵文字_😀🎉_Ω.txt"] = text("emoji and omega\n")
    files["unicode/Ω_オメガ.txt"] = text("omega\n")
    files["unicode/한국어.txt"] = text("한국어 내용\n")
    files["unicode/العربية.txt"] = text("محتوى عربي\n")
    files["unicode/é_combining.txt"] = text("combining accent\n")
    files["literal%20percent.txt"] = text("percent twenty literal\n")
    files["記号 & # % [ ] ( ) ~ ; = , @.txt"] = text("symbols\n")
    files["空ファイル.txt"] = b""
    files["same_name/a/重複.txt"] = text("duplicate name in a\n")
    files["same_name/b/重複.txt"] = text("duplicate name in b (different content)\n")
    files["same_name/c/重複.txt"] = text("duplicate name in a\n")
    deep = "/".join(f"深い階層{i:02d}" for i in range(1, 36))
    files[deep + "/最深.txt"] = text("deepest\n")
    long_dir = "/".join(["L" * 100, "長" * 100, "M" * 100])
    files[long_dir + "/長いパス_over300.txt"] = text("path longer than 300 characters\n")
    files["ads_host.txt"] = text("file with an alternate data stream\n")
    ads["ads_host.txt:隠しストリーム"] = text("alternate data stream content\n")
    files["large/large.bin"] = det_bytes("large", large_mib * MIB)
    for i in range(small_files):
        files[f"small/s{i % 20:02d}/f{i:05d}.txt"] = text(f"small file {i}\n") + det_bytes(f"s{i}", i % 50)
    times["報告書_最終版.txt"] = (FIXED_TIME, FIXED_TIME)
    times["unicode/한국어.txt"] = (FIXED_TIME_2, FIXED_TIME)
    times["名前に 空白 が ある.txt"] = (FIXED_TIME, FIXED_TIME_2)

    def real(rel: str) -> str:
        return os.path.join(root, rel.replace("/", os.sep))

    for rel, data in files.items():
        os.makedirs(long_path(os.path.dirname(real(rel))), exist_ok=True)
        with open(long_path(real(rel)), "wb") as f:
            f.write(data)
    for rel, data in ads.items():
        with open(long_path(real(rel)), "wb") as f:
            f.write(data)
    os.makedirs(long_path(real("空フォルダ")), exist_ok=True)
    for rel, (at, mt) in times.items():
        os.utime(long_path(real(rel)), (at, mt))

    folders = sum(len(names) for _c, names, _f in os.walk(long_path(root)))

    def entry(rel: str, data: bytes, kind: str, host_rel: str) -> dict:
        st = os.stat(long_path(real(host_rel)))
        return {"type": kind, "relative_path": rel.replace("/", "\\"), "absolute_path": os.path.normpath(real(rel)),
                "size": len(data), "md5": hashlib.md5(data).hexdigest(), "sha256": hashlib.sha256(data).hexdigest(),
                "mtime": _iso(st.st_mtime), "atime": _iso(st.st_atime), "ctime": _iso(st.st_ctime)}

    entries = [entry(rel, data, "file", rel) for rel, data in files.items()]
    entries += [entry(rel, data, "ads", rel.split(":")[0]) for rel, data in ads.items()]
    summary = {"files": len(files), "ads": len(ads), "folders": folders,
               "total_bytes": sum(map(len, files.values())), "ads_bytes": sum(map(len, ads.values())),
               "longest_absolute_path": max(len(e["absolute_path"]) for e in entries),
               "intella_interoperability": "NOT_TESTED"}
    expected = {"note": "試験用の合成データ（証拠ではない）", "fixture_root": root,
                "timestamp_note": "ctime は Windows では作成日時（os.stat の st_ctime）。ADS の時刻は所属ファイルのもの",
                "summary": summary, "entries": entries}
    with open(os.path.join(out_dir, "expected.json"), "w", encoding="utf-8") as f:
        json.dump(expected, f, ensure_ascii=False, indent=1)
    cols = ["type", "relative_path", "absolute_path", "size", "md5", "sha256", "mtime", "atime", "ctime"]
    with open(os.path.join(out_dir, "expected.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows([[e[c] for c in cols] for e in entries])
    return expected


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Intella 取込試験用の合成テストツリーを作る")
    ap.add_argument("output_folder")
    ap.add_argument("--small-files", type=int, default=1000)
    ap.add_argument("--large-mib", type=int, default=8)
    a = ap.parse_args(argv)
    try:
        exp = create_fixture(a.output_folder, a.small_files, a.large_mib)
    except FileExistsError as e:
        print(e, file=sys.stderr)
        return 1
    s = exp["summary"]
    out = os.path.abspath(a.output_folder)
    print(f"作成しました: {out}")
    print(f"  ファイル {s['files']} 件 / ADS {s['ads']} 件 / フォルダ {s['folders']} 件 / 合計 {s['total_bytes']} バイト")
    print(f"  取得対象: {exp['fixture_root']}")
    print(f"  期待値: {os.path.join(out, 'expected.json')} , expected.csv")
    print("次の手順: fixture フォルダを S-Imager で論理保全し、出力の .aff4 を Intella に取り込んで")
    print("  docs\\Intella互換試験手順.md の項目を expected.json と照合してください。")
    print("Intella 互換は、Intella で実際に確認するまで NOT_TESTED です。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
