"""Direct (sector-level) logical acquisition check on this PC's C: drive (run as Administrator).

  .venv\\Scripts\\python tools\\logical_direct_admin_check.py

Creates a test folder and an identical control folder (not acquired) at C:\\, marked "not content indexed",
then runs the logical acquisition job on the test folder and the user's NTUSER.DAT (in use by Windows) and checks:
  - the start-of-acquisition record: $MFT / $LogFile / $UsnJrnl:$J stored, times from the saved $MFT
  - content read directly from the sectors (hashes of the written data), including a file locked without sharing
    and NTUSER.DAT; a WOF-compressed file read through Windows
  - access times: a change in the test folder that also happened in the control folder was made by another
    program; only changes in the test folder alone count against S-Imager
  - the direct listing has the same names as the Windows listing
  - speed with many small files: direct (without and with the $MFT record) and through Windows
The PC is kept awake while the check runs. The folders and the acquired containers (which hold NTUSER.DAT and the
$MFT) are deleted at the end. The report goes to logs\\logical_direct_admin_check_<time>.txt.
"""
import ctypes
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
os.environ.setdefault("SIMAGER_NO_SOUND", "1")
os.environ.setdefault("SIMAGER_LANG", "ja")

from simager.logical.job import LogicalJob, last_access_setting  # noqa: E402
from simager.safety import checks  # noqa: E402
from simager.safety.paths import Location  # noqa: E402
from simager.winapi import kernel as k  # noqa: E402

LINES: list[str] = []
NG: list[str] = []
EPOCH_FT = 116444736000000000
ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001


def say(msg: str = "") -> None:
    print(msg, flush=True)
    LINES.append(msg)


def check(ok: bool, what: str) -> None:
    say(f"[{'OK' if ok else 'NG'}] {what}")
    if not ok:
        NG.append(what)


def save() -> str:
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    path = os.path.join(ROOT, "logs", f"logical_direct_admin_check_{time.strftime('%Y%m%d_%H%M%S')}.txt")
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(LINES) + "\n")
    return path


class Resolver(checks.Resolver):
    """The sources count as disk 90, the outputs as disk 91 (this PC usually has one disk)."""

    def __init__(self, sources):
        self.src = [os.path.normcase(os.path.abspath(s)) for s in sources]

    def resolve(self, path):
        p = os.path.normcase(os.path.abspath(path))
        inside = any(p == s or p.startswith(s.rstrip("\\") + "\\") for s in self.src)
        return Location(path=path, kind="local", disk_numbers=[90 if inside else 91])

    def runtime_paths(self):
        return [checks.runtime.RuntimePath("exe", "Z:\\prog\\S-Imager.exe", "app")]

    def is_admin(self):
        return True


def now_ft():
    return int(time.time() * 10_000_000) + EPOCH_FT


def ft_text(ft):
    return datetime.datetime.fromtimestamp((ft - EPOCH_FT) / 10_000_000).strftime("%H:%M:%S")


def atime_ft(p):
    return os.stat(p).st_atime_ns // 100 + EPOCH_FT


def set_old(p, ft):
    st = os.stat(p)
    os.utime(p, ns=((ft - EPOCH_FT) * 100, st.st_mtime_ns))


def tree(root):
    out = [root]
    for d, dirs, files in os.walk(root):
        out += [os.path.join(d, n) for n in dirs + files]
    return out


def run_job(sources, out, name, direct=True, record=True):
    spec = {"mode": "logical", "sources": sources, "direct_read": direct, "start_record": record,
            "output": {"dest_dir": out, "base_name": name, "compression": "deflate", "level": 1},
            "perf": {"auto_tune": True, "buffer_mb": 512}, "hashes": ["sha256"], "verify": True,
            "verify_independent": False, "work_dir": os.path.join(out, "work"), "log_dir": os.path.join(out, "logs")}
    t = time.perf_counter()
    r = LogicalJob(spec, lambda e: None, resolver=Resolver(sources)).run()
    sec = time.perf_counter() - t
    path = os.path.join(out, name + ".manifest.json")
    man = json.load(open(path, encoding="utf-8"))["entries"] if os.path.exists(path) else []
    return r, man, sec


def build(root, expect):
    os.makedirs(os.path.join(root, "sub", "深い"), exist_ok=True)
    subprocess.run(["attrib", "+I", root], capture_output=True)
    rnd = hashlib.sha256(b"seed").digest()
    files = {"small.txt": b"hello direct read",
             "大きい.bin": rnd * (20 << 15),
             os.path.join("sub", "深い", "日本語.txt"): "日本語の中身".encode("utf-8"),
             "locked.bin": rnd[:16] * 18_750,
             "wof.dll": b"compressible data " * 50_000}
    for rel, data in files.items():
        with open(os.path.join(root, rel), "wb") as f:
            f.write(data)
        expect[rel] = hashlib.sha256(data).hexdigest()
    with open(os.path.join(root, "small.txt") + ":secret", "wb") as f:
        f.write(b"ads content")
    cp = subprocess.run(["compact.exe", "/c", "/exe:xpress4k", os.path.join(root, "wof.dll")], capture_output=True)
    os.makedirs(os.path.join(root, "many"))
    for i in range(3000):
        with open(os.path.join(root, "many", f"f{i:05d}.txt"), "wb") as f:
            f.write(hashlib.sha256(str(i).encode()).digest() * 128)
    subprocess.run(["attrib", "+I", os.path.join(root, "*"), "/S", "/D"], capture_output=True)
    return cp.returncode == 0


def main() -> int:
    say(f"S-Imager 論理保全のセクタ直接読み 確認  {time.strftime('%Y-%m-%d %H:%M:%S')}  管理者={k.is_admin()}")
    if not k.is_admin():
        say("[NG] 管理者として実行されていません。logical_direct_admin_check.bat を右クリック →「管理者として実行」")
        return 1
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    say(last_access_setting()["text"])
    stamp = time.strftime("%Y%m%d_%H%M%S")
    base = f"C:\\SImager_direct_check_{stamp}"
    src, ctl, out = base + "_src", base + "_control", base + "_out"
    os.makedirs(out)
    expect: dict = {}
    wof = build(src, expect)
    build(ctl, {})
    say(f"WOF 圧縮の準備: {'OK' if wof else 'compact.exe が失敗（WOF の確認は省略）'}")
    say("作ったファイルへの他のプログラム（ウイルス対策など）の読み取りが落ち着くまで 30 秒待ちます…")
    time.sleep(30)
    old = atime_ft(src) - 40 * 86400 * 10_000_000
    for p in tree(src) + tree(ctl):
        set_old(p, old)
    before = {p: atime_ft(p) for p in tree(src) + tree(ctl)}
    ntuser = os.path.join(os.environ["USERPROFILE"], "NTUSER.DAT")

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = ctypes.c_void_p
    h = k32.CreateFileW(os.path.join(src, "locked.bin"), 0x80000000, 0, None, 3, 0, None)
    say("取得中（$MFT の写しを含むため、数分かかることがあります）…")
    t_start = now_ft()
    try:
        r, man, sec = run_job([src, ntuser], out, "DIRECT")
    finally:
        k32.CloseHandle(ctypes.c_void_p(h))
    t_end = now_ft()
    after = {p: atime_ft(p) for p in before}

    say(f"結果: {r['status']}  検証: {r['verification'].get('status')}  所要 {sec:.1f} 秒")
    check(r["status"] == "COMPLETE", "取得が完了した（失敗なし）" + ("" if r["status"] == "COMPLETE" else f": {r.get('failures', [])[:5]}"))
    check(r["verification"].get("status") == "PASS", "コンテナの再読込検証が PASS")
    dr = r.get("direct_read", {})
    vols = dr.get("volumes", [])
    check(any(v.get("mft_size") for v in vols), f"取得開始時の $MFT を保存した: {[(v['volume'], v.get('mft_size'), v.get('seconds')) for v in vols]}")
    by = {e["original_path"]: e for e in man}
    rel = {os.path.relpath(p, src): e for p, e in by.items() if p.startswith(src + "\\")}
    for name, h_ in expect.items():
        e = rel.get(name, {})
        if name == "wof.dll" and wof:
            check(e.get("read_via") == "windows" and "WOF" in (e.get("read_note") or ""), "WOF 圧縮ファイルは Windows 経由で読んだ")
        else:
            check(e.get("read_via") == "raw", f"{name}: セクタ直接読み")
        check(e.get("hashes", {}).get("sha256") == h_, f"{name}: 中身が書いた内容と一致")
        check(bool(e.get("disk_modified") and e.get("fn_created") and e.get("mft_record")), f"{name}: 取得開始時の日時と $FILE_NAME を記録")
    a = rel.get("small.txt:secret", {})
    check(a.get("read_via") == "raw" and a.get("hashes", {}).get("sha256") == hashlib.sha256(b"ads content").hexdigest(),
          "ADS をセクタ直接読みし、中身が一致")
    nt = by.get(ntuser, {})
    check(nt.get("status") == "OK" and nt.get("read_via") == "raw" and (nt.get("size") or 0) > 0,
          f"使用中の NTUSER.DAT を取得した（{nt.get('status')}, {nt.get('read_via')}, {nt.get('size')} バイト）")
    sysf = [p for p in by if p.endswith(("\\$MFT", "\\$LogFile", ":$J"))]
    check(len(sysf) >= 2, f"$MFT・$LogFile・$UsnJrnl:$J をコンテナに格納: {sysf}")

    def changed(root):
        return {os.path.relpath(p, root): after[p] for p in before if p.startswith(root) and after[p] != before[p]}
    cs, cc = changed(src), changed(ctl)
    expected_win = {"wof.dll"} if wof else set()
    own = {p: t for p, t in cs.items() if p not in cc and p not in expected_win}
    say(f"アクセス日時が変わったもの: 取得元 {len(cs)} 件 / 取得しなかった対照フォルダ {len(cc)} 件（取得 {ft_text(t_start)}〜{ft_text(t_end)}）")
    for p, t in list(cc.items())[:5]:
        say(f"  対照フォルダでも変化（他のプログラム）: {p} → {ft_text(t)}")
    check(not own, "取得元だけで変わったアクセス日時がない（Windows 経由で読む WOF 圧縮ファイルを除く）"
          + ("" if not own else f": {[(p, ft_text(t), t_start <= t <= t_end) for p, t in list(own.items())[:10]]}"))

    names = {os.path.relpath(p, src) for p in by
             if (p == src or p.startswith(src + "\\")) and ":" not in os.path.basename(p)}
    walk = {os.path.relpath(p, src) for p in tree(src)}
    check(names == walk, f"直接読みの一覧と Windows の一覧が同じ（{len(names)} 件。差: {sorted(names ^ walk)[:10]}）")

    v0 = vols[0] if vols else {}
    say(f"速度: 全体 {sec:.1f} 秒（{len(man)} 件。うち $MFT {v0.get('mft_size', 0):,} バイトの写しに {v0.get('seconds')} 秒、"
        "その写しのコンテナへの格納も含む）")
    many = os.path.join(src, "many")
    r3, _, sec3 = run_job([many], out, "RAWMANY", direct=True, record=False)
    r2, _, sec2 = run_job([many], out, "WINMANY", direct=False)
    say(f"小さいファイル 3,000 件（$MFT の記録なし）: セクタ直接読み {sec3:.1f} 秒 / Windows 経由 {sec2:.1f} 秒"
        "（Windows 経由はファイルキャッシュに載っている状態）")
    check(r2["status"] == "COMPLETE" and r3["status"] == "COMPLETE", "小さいファイルの取得がどちらも完了")

    for p in (src, ctl, out):
        shutil.rmtree(p, ignore_errors=True)
    say("試験フォルダ・対照フォルダと取得したコンテナ（NTUSER.DAT・$MFT を含む）は削除しました")
    say("")
    say("すべて OK" if not NG else f"NG {len(NG)} 件: {NG}")
    return 0 if not NG else 2


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        import traceback
        say(traceback.format_exc())
        code = 3
    finally:
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
    say(f"記録: {save()}")
    sys.exit(code)
