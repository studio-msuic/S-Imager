"""USB write blocker check on this PC (run as Administrator, with a USB memory that is NOT evidence).

  .venv\\Scripts\\python tools\\usb_writeblock_admin_check.py

1. registry state before (must not be enabled already)
2. enable -> WriteProtect=1 and the previous state is recorded
3. user re-plugs the USB memory -> the disk reports "not writable" (IOCTL_DISK_IS_WRITABLE)
4. user confirms the S-Imager tab shows "禁止"; optional: creating a file on it is refused
5. disable -> registry is back to the state of step 1
6. user re-plugs again -> the disk is writable again
Even when stopped halfway the blocker is disabled again. The report goes to logs\\usb_writeblock_admin_check_<time>.txt.
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from simager.device import enumerate as en  # noqa: E402
from simager.device import usb_writeblock as wb  # noqa: E402
from simager.winapi import kernel as k  # noqa: E402

LINES: list[str] = []


def say(msg: str) -> None:
    print(msg, flush=True)
    LINES.append(msg)


def ok(cond: bool, what: str) -> bool:
    say(f"[{'OK' if cond else 'NG'}] {what}")
    return cond


def ask(prompt: str) -> str:
    ans = input(prompt).strip()
    LINES.append(f"{prompt}{ans}")
    return ans


def raw_state() -> dict:
    b = wb.WinregBackend()
    return {"WriteProtect": b.get(wb.VALUE), "SImagerPreviousWriteProtect": b.get(wb.PREV_VALUE)}


def usb_disks():
    return [d for d in en.list_disks() if d.bus_type == "USB"]


def show(disks) -> None:
    if not disks:
        say("  USB 記憶装置: なし")
    for d in disks:
        w = {True: "可", False: "禁止"}.get(d.writable, "不明")
        say(f"  PhysicalDrive{d.number}  {d.model}  serial={d.serial}  書き込み={w}")


def wait_replug(before: set, timeout: int = 120):
    """Wait until a USB disk disappears and comes back (or a new one appears). Returns the disks after."""
    say("  USB メモリを抜いて、もう一度差してください（最大 120 秒待ちます）")
    gone = False
    end = time.time() + timeout
    while time.time() < end:
        now = {(d.serial, d.model) for d in usb_disks()}
        if not gone and (before - now or not before):
            gone = True
            say("  取り外しを確認")
        if gone and now:
            time.sleep(3)
            return usb_disks()
        time.sleep(1)
    say("  時間切れ")
    return usb_disks()


def volumes_of(d) -> list[str]:
    return [mp for v in en.list_volumes() if d.number in v.disk_numbers for mp in v.mount_points]


def write_test(d) -> bool | None:
    mps = volumes_of(d)
    if not mps:
        say("  ドライブレターが無いため書き込み試験は省略")
        return None
    path = os.path.join(mps[0], f"simager_writeblock_test_{os.getpid()}.txt")
    try:
        with open(path, "w") as f:
            f.write("test")
            f.flush()
            os.fsync(f.fileno())
    except OSError as e:
        say(f"  {path} の作成は拒否された: {e}")
        return True
    say(f"  {path} を作成できてしまった（削除します）")
    try:
        os.remove(path)
    except OSError as e:
        say(f"  削除できません: {e}")
    return False


def main() -> int:
    say(f"USB ライトブロッカー実機確認  {time.strftime('%Y-%m-%d %H:%M:%S')}")
    if not k.is_admin():
        say("管理者として実行してください（バッチを右クリック →「管理者として実行」）")
        return 2
    results = []
    before = raw_state()
    say(f"実行前のレジストリ: {before}")
    if wb.status()["enabled"]:
        say("既に有効になっています（他のツール等）。解除してから実行してください。")
        return 2
    say("実行前の USB 記憶装置:")
    first = usb_disks()
    show(first)
    if not first:
        say("テスト用の USB メモリを差してから実行してください。")
        return 2
    enabled = False
    try:
        st = wb.enable()
        enabled = True
        after_on = raw_state()
        say(f"有効化後のレジストリ: {after_on}")
        results.append(ok(st["enabled"] and after_on["WriteProtect"] == 1, "有効化で WriteProtect=1"))
        results.append(ok(after_on["SImagerPreviousWriteProtect"] is not None, "有効化前の状態を記録"))
        say("有効化の直後（抜き差し前）:")
        show(usb_disks())
        disks = wait_replug({(d.serial, d.model) for d in first})
        say("抜き差し後:")
        show(disks)
        blocked = [d for d in disks if d.writable is False]
        results.append(ok(bool(blocked), "抜き差し後の USB 記憶装置が書き込み禁止になった"))
        a = ask("S-Imager を管理者で起動し、「USBライトブロッカー」タブで「有効」と「禁止」が表示されていますか？ [y/n] ")
        results.append(ok(a.lower().startswith("y"), "画面に「有効」「禁止」が表示された（目視）"))
        if blocked and ask("証拠ではないテスト用 USB メモリですか？ ファイル作成が拒否されるか試します [y/N] ").lower().startswith("y"):
            r = write_test(blocked[0])
            if r is not None:
                results.append(ok(r, "ファイル作成が Windows に拒否された"))
    finally:
        if enabled:
            st = wb.disable()
            after_off = raw_state()
            say(f"解除後のレジストリ: {after_off}")
            results.append(ok(not st["enabled"] and after_off == before, "解除で実行前の状態に戻った"))
    disks = wait_replug({(d.serial, d.model) for d in usb_disks()})
    say("解除して抜き差し後:")
    show(disks)
    results.append(ok(bool(disks) and all(d.writable is True for d in disks), "解除後は書き込み可に戻った"))
    say("総合: " + ("すべて OK" if all(results) else "NG あり"))
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    out = os.path.join(ROOT, "logs", f"usb_writeblock_admin_check_{time.strftime('%Y%m%d_%H%M%S')}.txt")
    with open(out, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(LINES) + "\n")
    print(f"\n結果: {out}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
