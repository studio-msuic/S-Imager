"""The reworked USB write blocker on this PC (run as Administrator, with a USB disk that is NOT evidence).

  .venv\\Scripts\\python tools\\writeblock_disk_admin_check.py

Runs exactly what the "USB Write Blocker" tab runs (simager.device.usb_writeblock):
  1. enable  -> WriteProtect=1 and new-disk policy OfflineAll, previous values recorded
  2. protect_disk on the connected USB disk -> offline, read-only, recorded in SImagerReadOnlyDisks
  3. user re-plugs the disk -> still offline / read-only / not writable; sector 0 readable with a read-only handle
  4. disable -> WriteProtect, new-disk policy and the disk back to the state of step 0
Everything is restored even when stopped halfway.  Report: logs\\writeblock_disk_admin_check_<time>.txt/.json
"""
import json
import os
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from simager.device import bitlocker  # noqa: E402
from simager.device import enumerate as en  # noqa: E402
from simager.device import usb_writeblock as wb  # noqa: E402
from simager.winapi import kernel as k  # noqa: E402

LINES: list[str] = []
RESULT: dict = {"steps": [], "checks": []}


def say(msg: str = "") -> None:
    print(msg, flush=True)
    LINES.append(msg)


def ask(prompt: str) -> str:
    ans = input(prompt).strip()
    LINES.append(f"{prompt}{ans}")
    return ans


def ok(cond: bool, what: str) -> bool:
    say(f"[{'OK' if cond else 'NG'}] {what}")
    RESULT["checks"].append({"ok": bool(cond), "what": what})
    return bool(cond)


def find(instance_id: str):
    return next((d for d in en.list_disks() if d.instance_id == instance_id), None)


def show(label: str, instance_id: str):
    say()
    say(f"--- {label}  {time.strftime('%H:%M:%S')}")
    st = wb.status()
    say(f"  WriteProtect={st['value']}  新しいディスクのポリシー={st['san']}  記録した元の値: "
        f"WriteProtect={st['managed']} ポリシー={st['san_managed']}  S-Imager が読み取り専用にしたディスク={len(st['disks'])} 台")
    d = find(instance_id)
    rec = {"label": label, "status": st}
    if d is None:
        say("  ディスクが見つかりません")
    else:
        data, err = bitlocker._read_first_sector(d.path)
        rec.update(number=d.number, writable=d.writable, offline=d.offline, read_only=d.os_read_only,
                   raw_read=data is not None, usb=d.usb)
        say(f"  PhysicalDrive{d.number}  書き込み={'可' if d.writable else '禁止' if d.writable is False else '不明'}"
            f"  オフライン={d.offline}  読み取り専用={d.os_read_only}  セクタ 0 の読み取り={'できた' if data else f'できない({err})'}")
        say(f"  USB 機器のインスタンスID: {d.usb.get('instance_id', '-')}")
    RESULT["steps"].append(rec)
    return d, st


def wait_replug(instance_id: str, timeout: int = 300) -> None:
    say("  USB ディスクを抜いて、もう一度差してください（最大 300 秒待ちます）")
    gone = False
    end = time.time() + timeout
    while time.time() < end:
        here = find(instance_id) is not None
        if not gone and not here:
            gone = True
            say("  取り外しを確認")
        if gone and here:
            time.sleep(5)
            return
        time.sleep(1)
    say("  時間切れ（抜き差しを確認できませんでした）")


def write_report() -> str:
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    base = os.path.join(ROOT, "logs", f"writeblock_disk_admin_check_{time.strftime('%Y%m%d_%H%M%S')}")
    with open(base + ".txt", "w", encoding="utf-8-sig") as f:
        f.write("\n".join(LINES) + "\n")
    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump(RESULT, f, ensure_ascii=False, indent=2, default=str)
    return base


def run() -> int:
    say(f"USB ライトブロッカー（ディスク単位）実機確認  {time.strftime('%Y-%m-%d %H:%M:%S')}")
    if not k.is_admin():
        say("管理者として実行してください（バッチを右クリック →「管理者として実行」）")
        return 2
    st0 = wb.status()
    if st0["enabled"] or st0["san_managed"] or st0["disks"]:
        say(f"USB ライトブロッカーが既に有効、または前回の設定が残っています: {st0}。S-Imager のタブで解除してから実行してください。")
        return 2
    usb = [d for d in en.list_disks() if d.bus_type == "USB"]
    if len(usb) != 1:
        say(f"USB ディスクを 1 台だけ接続して実行してください（今 {len(usb)} 台）")
        return 2
    d0 = usb[0]
    iid = d0.instance_id
    if not ask(f"PhysicalDrive{d0.number} {d0.model}（{', '.join(m for v in en.list_volumes() if d0.number in v.disk_numbers for m in v.mount_points) or 'ドライブなし'}）"
               "は証拠ではなく、ファイルを閉じてありますか？ 続けるなら y を入力して Enter（Enter だけだと中止）: ").lower().startswith("y"):
        say("中止しました（何も変更していません）")
        return 2
    _, before = show("0. 変更前", iid)
    try:
        st = wb.enable()
        ok(st["enabled"] and st["value"] == 1, "有効化で WriteProtect=1")
        ok(st["san"] == wb.OFFLINE_ALL and st["san_managed"], "有効化で新しいディスクのポリシーが OfflineAll、元の値を記録")
        d = find(iid)
        wb.protect_disk(d)
        d, st = show("1. 有効化して、選んだ機器を読み取り専用にした直後", iid)
        ok(d is not None and d.writable is False and d.offline and d.os_read_only, "書き込み禁止・オフライン・読み取り専用になった")
        ok(len(st["disks"]) == 1 and st["disks"][0]["instance_id"] == iid, "S-Imager が読み取り専用にしたディスクとして記録")
        wait_replug(iid)
        d, st = show("2. 抜き差し後", iid)
        ok(d is not None and d.writable is False and d.offline and d.os_read_only, "抜き差し後も書き込み禁止・オフライン・読み取り専用")
        ok(d is not None and RESULT["steps"][-1].get("raw_read"), "読み取り専用ハンドルでセクタを読める（S-Imager の取得は可能）")
    finally:
        res = wb.disable()
        say()
        say(f"解除: 接続されていないため戻せなかったディスク={len(res.get('pending') or [])} 台")
    time.sleep(3)
    d, st = show("3. 解除後", iid)
    ok(st["value"] == before["value"] and st["san"] == before["san"], "WriteProtect と新しいディスクのポリシーが実行前と同じ")
    ok(not st["managed"] and not st["san_managed"] and not st["disks"], "記録した元の値・ディスクの一覧が消えた")
    ok(d is not None and d.writable is True and not d.offline and not d.os_read_only, "ディスクが書き込み可・オンラインに戻った")
    say("総合: " + ("すべて OK" if all(c["ok"] for c in RESULT["checks"]) else "NG あり"))
    return 0 if all(c["ok"] for c in RESULT["checks"]) else 1


def main() -> int:
    """Always leaves a report, also when stopped at the prompt or by an error."""
    rc = 1
    try:
        rc = run()
    except BaseException:
        say()
        say("異常終了:")
        for line in traceback.format_exc().splitlines():
            say("  " + line)
        raise
    finally:
        RESULT["exit_code"] = rc
        say()
        say(f"結果: {write_report()}.txt")
    return rc


if __name__ == "__main__":
    sys.exit(main())
