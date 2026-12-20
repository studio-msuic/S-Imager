"""Pass-through / SCT ERC check for the rescue "enhanced read" mode (run as Administrator).

  .venv\\Scripts\\python tools\\passthrough_admin_check.py [disk number]

For the chosen disk (never the system disk):
  - opens it with a write-capable handle, sends only READ CAPACITY / READ(16) / IDENTIFY / SCT ERC
  - compares sectors read by pass-through with the normal read-only handle, and times a 4 MiB read both ways
  - shows the SCT ERC read timer; only after a "y" it sets 2.0 s and restores the old value (volatile setting)
The report goes to logs\\passthrough_admin_check_<time>.txt.
"""
import hashlib
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from simager.device import enumerate as en  # noqa: E402
from simager.device import sct_erc  # noqa: E402
from simager.engine import reader as rd  # noqa: E402
from simager.rescue import passthrough_reader as ptr  # noqa: E402
from simager.winapi import kernel as k  # noqa: E402

LINES: list[str] = []


def say(msg: str = "") -> None:
    print(msg, flush=True)
    LINES.append(msg)


def save() -> str:
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    path = os.path.join(ROOT, "logs", f"passthrough_admin_check_{time.strftime('%Y%m%d_%H%M%S')}.txt")
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(LINES) + "\n")
    return path


def timed_read(fn, off, n):
    buf = k.AlignedBuffer(n)
    slot = rd._Slot()
    t = time.perf_counter()
    err = fn(off, buf.addr, n, slot)
    sec = time.perf_counter() - t
    digest = hashlib.sha256(bytes(buf.view(n))).hexdigest() if not err else None
    buf.free()
    k.close(slot.event)
    return err, sec, digest


def main() -> int:
    say(f"S-Imager パススルー確認  {time.strftime('%Y-%m-%d %H:%M:%S')}  管理者={k.is_admin()}")
    if not k.is_admin():
        say("[NG] 管理者として実行されていません。passthrough_admin_check.bat を右クリック →「管理者として実行」")
        return 1
    disks = en.list_disks()
    for d in disks:
        size = f"{d.size / 1e9:,.1f} GB" if d.size else "?"
        say(f"  PhysicalDrive{d.number}  {d.model}  {size}  接続={d.bus_type}{'  [システムディスク・対象外]' if d.is_system else ''}")
    arg = sys.argv[1] if len(sys.argv) > 1 else input("確かめるディスクの番号（証拠ではないディスク）: ").strip()
    d = next((x for x in disks if str(x.number) == arg), None)
    if d is None:
        say(f"[NG] PhysicalDrive{arg} が見つかりません")
        return 1
    if d.is_system:
        say("[NG] システムディスクは対象外です")
        return 1
    say(f"\n対象: PhysicalDrive{d.number}  {d.model}  serial={d.serial}  接続={d.bus_type}  usb={d.usb or '-'}")
    src = rd.open_device(d.path, "disk")
    say(f"通常の読み取り: 容量 {src.size:,} B / セクタ {src.sector_size} B")
    rec = ptr.attach(src, d.path, 10, None, say)
    say(f"転送の上限（アダプタ）: {rec.get('limits')}")
    for line in rec.get("checks", []):
        say(f"  {line}")
    if not rec["used"]:
        say(f"[NG] パススルーを使えません: {rec['reason']}")
        src.close()
        return 2
    reader = rec["reader"]
    say(f"[OK] パススルーで読めます（1 命令の上限 {reader.max_bytes:,} B）")
    off = (src.size // 2) // (1 << 20) * (1 << 20)
    e1, s1, h1 = timed_read(reader.orig_read, off, 4 << 20)
    e2, s2, h2 = timed_read(reader.read_sync, off, 4 << 20)
    say(f"4 MiB 読み比べ（位置 {off:,}）: 通常 {s1:.3f} 秒 err={e1} / パススルー {s2:.3f} 秒 err={e2}")
    say(f"[{'OK' if h1 and h1 == h2 else 'NG'}] 内容 {'一致' if h1 and h1 == h2 else '不一致または読めず'}  {h2 or ''}")
    ch = reader.ch
    ident, msg = sct_erc.identify(ch)
    say(f"ATA の通り道: {ch.ata_mode or '-'}")
    if ident is None:
        say(f"[--] IDENTIFY DEVICE が通りません（ATA 命令を通さない接続、または ATA ではない媒体）: {msg}")
    else:
        cap = sct_erc.capabilities(ident)
        say(f"IDENTIFY: SMART 対応={cap['smart_supported']} 有効={cap['smart_enabled']}  SCT={cap['sct']}  SCT ERC={cap['erc']}")
        if cap["erc"] and cap["smart_enabled"]:
            now, msg = sct_erc.get_read_timer(ch)
            say(f"SCT ERC（読み取り）の今の値: {sct_erc.fmt(now)} {msg}")
            if now is not None:
                ans = input("SCT ERC を 2.0 秒に設定して元に戻す試験をしますか（電源を切ると戻る設定）? [y/N]: ").strip()
                if ans.lower() == "y":
                    st = sct_erc.apply(ch, 20)
                    say(f"設定: 前 {sct_erc.fmt(st['before'])} → 後 {sct_erc.fmt(st['set'])}")
                    sct_erc.restore(ch, st)
                    say(f"[{'OK' if st['restored'] else 'NG'}] 元に戻す: {st['restored']}  {' / '.join(st['messages'])}")
                    after, _ = sct_erc.get_read_timer(ch)
                    say(f"終了時の値: {sct_erc.fmt(after)}")
                else:
                    say("設定の試験はしませんでした")
    ptr.detach(src, rec, say)
    src.close()
    say(f"読み取り命令 {rec.get('reads')} 回 / 待ち時間切れ {rec.get('timeouts')} 回 / センス {rec.get('sense')}")
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except Exception as e:  # report everything; this is a field check
        import traceback
        say(f"[NG] 例外: {type(e).__name__}: {e}")
        say(traceback.format_exc())
        rc = 3
    say(f"\n結果を保存しました: {save()}")
    sys.exit(rc)
