"""Where the time goes in direct (sector-level) logical reading (run as Administrator).

  .venv\\Scripts\\python tools\\logical_direct_profile.py

Creates C:\\SImager_profile_<time> with 3,000 small files, then times each step of the direct read on C:
(opening the volume, a second handle as another thread would, listing, reading the files on one and on
four threads) with a profile of the slowest step, and deletes the folder.
The report goes to logs\\logical_direct_profile_<time>.txt.
"""
import cProfile
import ctypes
import io
import os
import pstats
import shutil
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from simager.logical import rawsource as rs  # noqa: E402
from simager.winapi import kernel as k  # noqa: E402

LINES: list[str] = []


def say(msg: str = "") -> None:
    print(msg, flush=True)
    LINES.append(msg)


def save() -> str:
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    path = os.path.join(ROOT, "logs", f"logical_direct_profile_{time.strftime('%Y%m%d_%H%M%S')}.txt")
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(LINES) + "\n")
    return path


def read_all(f, buf):
    n = total = 0
    while True:
        n = f.read_into(buf, len(buf))
        if not n:
            return total
        total += n


def timed(label, fn):
    t = time.perf_counter()
    out = fn()
    say(f"{label}: {time.perf_counter() - t:.2f} 秒")
    return out


def profiled(label, fn, top=25):
    pr = cProfile.Profile()
    t = time.perf_counter()
    pr.enable()
    out = fn()
    pr.disable()
    say(f"{label}: {time.perf_counter() - t:.2f} 秒（プロファイル付き）")
    s = io.StringIO()
    pstats.Stats(pr, stream=s).sort_stats("cumulative").print_stats(top)
    LINES.append(s.getvalue())
    return out


def main() -> int:
    say(f"S-Imager 直接読みの時間の内訳  {time.strftime('%Y-%m-%d %H:%M:%S')}  管理者={k.is_admin()}")
    if not k.is_admin():
        say("[NG] 管理者として実行されていません。logical_direct_profile.bat を右クリック →「管理者として実行」")
        return 1
    folder = f"C:\\SImager_profile_{time.strftime('%Y%m%d_%H%M%S')}"
    os.makedirs(folder)
    try:
        for i in range(3000):
            with open(os.path.join(folder, f"f{i:05d}.txt"), "wb") as f:
                f.write(os.urandom(4096))
        time.sleep(10)
        root, device, fs_name, serial = rs.volume_for(folder)
        say(f"ボリューム: {root} {device} {fs_name}")
        vol = timed("ボリュームを開く（1 本目のハンドルと TSK）", lambda: rs.RawVolume(root, device, rs.RAW_KINDS[fs_name], serial))
        th = threading.Thread(target=lambda: timed("別スレッドでの 2 本目（読み取りスレッドごとに 1 回）", vol._ctx))
        th.start()
        th.join()
        item = timed("取得元をたどる（lookup）", lambda: vol.lookup(folder))
        items = profiled("一覧（3,000 件）", lambda: vol.list_dir(item.inode))
        say(f"  一覧の件数 {len(items)}  セクタ読み取り回数 {vol._ctx().reader.raw_reads}")
        buf = (ctypes.c_char * (1 << 20))()
        r0 = vol._ctx().reader.raw_reads

        def one_thread():
            return sum(read_all(vol.open_file(x.inode, x.seq), buf) for x in items[:1500])
        n = profiled("読み取り 1,500 件（1 スレッド）", one_thread)
        say(f"  {n:,} バイト  セクタ読み取り回数 {vol._ctx().reader.raw_reads - r0}")
        rest = items[1500:]
        parts = [rest[i::4] for i in range(4)]

        def worker(part):
            b = (ctypes.c_char * (1 << 20))()
            for x in part:
                read_all(vol.open_file(x.inode, x.seq), b)
        ths = [threading.Thread(target=worker, args=(p,)) for p in parts]
        t = time.perf_counter()
        for x in ths:
            x.start()
        for x in ths:
            x.join()
        say(f"読み取り 1,500 件（4 スレッド、各スレッドの初回のハンドルを含む）: {time.perf_counter() - t:.2f} 秒")
        t = time.perf_counter()
        for x in items[:1500]:
            with open(os.path.join(folder, x.name), "rb") as f:
                f.read()
        say(f"参考: Windows で同じ 1,500 件を読む: {time.perf_counter() - t:.2f} 秒")
        vol.close()
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    say("試験フォルダは削除しました")
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        import traceback
        say(traceback.format_exc())
        code = 3
    say(f"記録: {save()}")
    sys.exit(code)
