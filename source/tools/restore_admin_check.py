"""復元・複製の実機確認（管理者で実行）。2 つの小さな VHDX だけに書き込み、終わったら切り離して削除する。

  .venv\\Scripts\\python tools\\restore_admin_check.py

1. コピー元 A（256 MiB、GPT + NTFS、既知のファイル入り、読み取り専用属性）と、復元先 B（384 MiB、GPT + NTFS、マウント中）を作る
2. D2D: A → B。結果 COMPLETE・照合 PASS。B を付け直し、先頭 1 MiB（パーティション表）を別の読み方で読んで A と一致、
   A の既知のファイルが同じ内容で見える
3. A を RAW と E01 に読み出し、それぞれ B へ復元して 2 と同じ確認（B のボリュームはマウント中なので、ロックも試す）
4. 書き込み中に中止すると、B の先頭 4 MiB がゼロのまま残る
書き込み後に Windows が B をマウントすると Windows 自身が書き込むため、ディスク全体のハッシュは比べない
（全体の照合は、S-Imager がロック中に行う読み戻し照合）。
結果は logs\\restore_admin_check_<時刻>.txt。
"""
import ctypes
import ctypes.wintypes
import datetime
import hashlib
import os
import shutil
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from simager.device import enumerate as en  # noqa: E402
from simager.device.identity import DiskFingerprint  # noqa: E402
from simager.restore import job  # noqa: E402
from simager.winapi import kernel as k  # noqa: E402

MIB = 1 << 20
LINES: list[str] = []
RESULTS: list[bool] = []


def say(msg: str) -> None:
    print(msg, flush=True)
    LINES.append(msg)


def ok(cond: bool, what: str) -> bool:
    say(f"[{'OK' if cond else 'NG'}] {what}")
    RESULTS.append(bool(cond))
    return cond


def diskpart(script: str, work: str) -> str:
    p = os.path.join(work, "dp.txt")
    with open(p, "w", encoding="cp932") as f:
        f.write(script)
    out = subprocess.run(["diskpart", "/s", p], capture_output=True, text=True, encoding="cp932", errors="replace")
    return out.stdout + out.stderr


def make_vhd(path: str, mib: int, label: str, work: str):
    before = {d.number for d in en.list_disks()}
    diskpart(f'create vdisk file="{path}" maximum={mib} type=fixed\nselect vdisk file="{path}"\nattach vdisk\n'
             f'convert gpt\ncreate partition primary\nformat fs=ntfs quick label={label}\nassign\n', work)
    time.sleep(3)
    new = [d for d in en.list_disks() if d.number not in before]
    if not new:
        raise RuntimeError(f"VHD がディスクとして見えません: {path}")
    return new[0]


def attach(path: str, work: str):
    before = {d.number for d in en.list_disks()}
    diskpart(f'select vdisk file="{path}"\nattach vdisk\n', work)
    time.sleep(4)
    new = [d for d in en.list_disks() if d.number not in before]
    return new[0] if new else None


def detach(path: str, work: str) -> None:
    diskpart(f'select vdisk file="{path}"\ndetach vdisk\n', work)
    time.sleep(2)


def read_hash(path: str, size: int) -> tuple[str, bytes]:
    """S-Imager の復元処理とは別の、同期・キャッシュなしの読み方。"""
    h = k.open_source_readonly(path, overlapped=False, no_buffering=True)
    buf = k.AlignedBuffer(MIB)
    md5 = hashlib.md5()
    head = b""
    try:
        off = 0
        got = ctypes.wintypes.DWORD()
        while off < size:
            n = min(MIB, size - off)
            if not k.ReadFile(h, buf.addr, n, ctypes.byref(got), None) or got.value < n:
                raise OSError(ctypes.get_last_error(), f"read failed at {off}")
            data = bytes(buf.view(n))
            if off < 4 * MIB:
                head += data
            md5.update(data)
            off += n
        return md5.hexdigest(), head[:4 * MIB]
    finally:
        k.close(h)
        buf.free()


def run(spec: dict, cancel=None):
    ev = []
    t0 = time.time()
    r = job.restore(spec, ev.append, cancel)
    say(f"  結果 {r['status']} / 照合 {r.get('verification_result')} / {time.time() - t0:.1f} 秒 / 状態: {r.get('target_state')}")
    for m in r.get("messages", [])[-12:]:
        say("    " + m)
    return r


def spec_for(work: str, target, image: str | None = None, source=None) -> dict:
    s = {"mode": "restore", "target": {"fingerprint": DiskFingerprint.from_disk(target).to_dict()},
         "source": job.target_spec(target, source), "verify": True, "zero_fill": False,
         "case": {"case_number": "RESTORE-CHECK"}, "work_dir": os.path.join(work, "w"), "log_dir": os.path.join(work, "logs")}
    if source is not None:
        s["source_disk"] = {"fingerprint": DiskFingerprint.from_disk(source).to_dict()}
    else:
        s["input"] = image
    return s


def check_b(work: str, vb: str, a_head: bytes, known: str, label: str):
    """B を付け直し、パーティション表と既知のファイルを確かめる（全体のハッシュは Windows のマウントで変わるため比べない）。"""
    detach(vb, work)
    b = attach(vb, work)
    time.sleep(3)
    if b is None:
        ok(False, f"{label}: B を付け直せません")
        return None
    ok(read_hash(b.path, MIB)[1] == a_head, f"{label}: B の先頭 1 MiB（パーティション表）を別の読み方で読むと A と一致")
    ok(file_on(b.number, "known.bin") == known, f"{label}: B のボリュームに A の known.bin が同じ内容で見える")
    return b


def file_on(disk_number: int, name: str):
    for v in en.list_volumes():
        if disk_number in v.disk_numbers and v.mount_points:
            p = os.path.join(v.mount_points[0], name)
            if os.path.exists(p):
                with open(p, "rb") as f:
                    return hashlib.md5(f.read()).hexdigest()
    return None


def main() -> int:
    if not ctypes.windll.shell32.IsUserAnAdmin():
        print("管理者として実行してください")
        return 2
    work = os.path.realpath(os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "SImagerRestoreCheck"))
    os.makedirs(work, exist_ok=True)
    va, vb = os.path.join(work, "src_A.vhdx"), os.path.join(work, "dst_B.vhdx")
    say(f"S-Imager 復元・複製の実機確認  {datetime.datetime.now():%Y-%m-%d %H:%M:%S}  作業: {work}")
    try:
        a = make_vhd(va, 256, "SRC_A", work)
        vol = next(v for v in en.list_volumes() if a.number in v.disk_numbers and v.mount_points)
        payload = os.urandom(32 * MIB)
        with open(os.path.join(vol.mount_points[0], "known.bin"), "wb") as f:
            f.write(payload)
        known = hashlib.md5(payload).hexdigest()
        time.sleep(2)
        diskpart(f"select disk {a.number}\nattributes disk set readonly\n", work)
        time.sleep(2)
        a = en.query_disk(a.number)
        b = make_vhd(vb, 384, "DST_B", work)
        say(f"コピー元 A: PhysicalDrive{a.number} size={a.size}  復元先 B: PhysicalDrive{b.number} size={b.size}")
        a_head = read_hash(a.path, MIB)[1]

        say("\n[1] D2D: A → B")
        r = run(spec_for(work, en.query_disk(b.number), source=a))
        ok(r["status"] == "COMPLETE" and r["verification_result"] == "PASS", "D2D が完了し、読み戻し照合が PASS")
        ok(bool(r.get("locked_volumes")), f"B のボリュームをロックした: {r.get('locked_volumes')}")
        detach(va, work)
        b = check_b(work, vb, a_head, known, "D2D")

        say("\n[2] A を RAW / E01 にして B へ復元")
        a = attach(va, work)
        raw = os.path.join(work, "A.dd")
        hsrc = k.open_source_readonly(a.path, overlapped=False, no_buffering=True)
        buf = k.AlignedBuffer(MIB)
        try:
            with open(raw, "wb") as f:
                got = ctypes.wintypes.DWORD()
                for off in range(0, a.size, MIB):
                    if not k.ReadFile(hsrc, buf.addr, MIB, ctypes.byref(got), None):
                        raise OSError(ctypes.get_last_error(), "read A")
                    f.write(bytes(buf.view(got.value)))
        finally:
            k.close(hsrc)
            buf.free()
        detach(va, work)
        from simager.convert.converter import convert
        cr = convert({"input": raw, "output": {"format": "E01", "dest_dir": work, "base_name": "A_e01"},
                      "hashes": ["md5", "sha256"], "verify": False, "work_dir": os.path.join(work, "w"),
                      "log_dir": os.path.join(work, "logs")})
        e01 = (cr.get("converted_image") or [None])[0]
        ok(bool(e01), f"E01 を作成: {e01}")
        for label, img in (("RAW", raw), ("E01", e01)):
            if not img or b is None:
                continue
            r = run(spec_for(work, en.query_disk(b.number), image=img))
            ok(r["status"] == "COMPLETE" and r["verification_result"] == "PASS", f"{label} の復元が完了し、照合が PASS")
            b = check_b(work, vb, a_head, known, label)

        say("\n[3] 書き込み中に中止")
        if b is None:
            raise RuntimeError("B が見えないため中止の確認はできません")
        b = en.query_disk(b.number)
        cancel = threading.Event()
        spec = spec_for(work, b, image=raw)

        def emit(e):
            if e.get("type") == "restore_progress":
                cancel.set()
        r = job.restore(spec, emit, cancel)
        say(f"  結果 {r['status']} / 状態: {r.get('target_state')}")
        _, head = read_hash(b.path, 4 * MIB)
        ok(r["status"] == "CANCELLED" and head == bytes(4 * MIB), "中止後、B の先頭 4 MiB はゼロのまま")
    except Exception as e:
        import traceback
        say(f"例外: {e}\n{traceback.format_exc()}")
        RESULTS.append(False)
    finally:
        for p in (va, vb):
            detach(p, work)
        say("\n後始末: VHD を切り離しました")
        shutil.rmtree(work, ignore_errors=True)
        if os.path.exists(work):
            say(f"作業フォルダが残っています（手で削除してください）: {work}")
    say(f"\n総合: {'すべて OK' if RESULTS and all(RESULTS) else 'NG あり'}")
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    out = os.path.join(ROOT, "logs", f"restore_admin_check_{datetime.datetime.now():%Y%m%d_%H%M%S}.txt")
    with open(out, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(LINES) + "\n")
    print(f"\n結果: {out}")
    return 0 if RESULTS and all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
