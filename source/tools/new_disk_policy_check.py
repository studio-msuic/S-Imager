"""Does the new-disk policy (OfflineAll) cover a disk this PC has never seen?  Run as Administrator, with a USB disk
that is NOT evidence.

  .venv\\Scripts\\python tools\\new_disk_policy_check.py

To make the connected USB disk "never seen", its disk device record is removed from this PC (pnputil /remove-device,
which also drops Device Parameters\\Partmgr) and Windows is asked to detect devices again (pnputil /scan-devices).
Nothing is written to the disk itself.
  1. enable the USB write blocker (WriteProtect=1, new-disk policy OfflineAll) - the disk itself is NOT protected by hand
  2. remove the disk's device record, re-detect -> is the disk offline / read-only / not writable by policy?
  3. disable, bring the disk back online and writable (it was before), check it is mounted again
Everything is restored even when stopped halfway.  Report: logs\\new_disk_policy_check_<time>.txt/.json
"""
import json
import os
import subprocess
import sys
import time
import traceback
import winreg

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


def run_cmd(args: list[str]) -> int:
    r = subprocess.run(args, capture_output=True, text=True, errors="replace")
    say(f"  > {' '.join(args)}  (終了コード {r.returncode})")
    for line in (r.stdout + r.stderr).strip().splitlines()[-6:]:
        say(f"    {line}")
    return r.returncode


def partmgr_attributes(instance_id: str):
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            rf"SYSTEM\CurrentControlSet\Enum\{instance_id}\Device Parameters\Partmgr") as key:
            return winreg.QueryValueEx(key, "Attributes")[0]
    except OSError:
        return None


def get_disk(number: int):
    out = wb.StorageBackend()._ps(
        f"Get-Disk -Number {number} | Select-Object IsOffline,IsReadOnly,OfflineReason | ConvertTo-Json -Compress")
    return json.loads(out) if out else None


def find(usb_instance_id: str):
    return next((d for d in en.list_disks() if d.usb.get("instance_id") == usb_instance_id), None)


def show(label: str, usb_id: str):
    say()
    say(f"--- {label}  {time.strftime('%H:%M:%S')}")
    d = find(usb_id)
    rec: dict = {"label": label}
    if d is None:
        say("  ディスクが見つかりません")
    else:
        mounted = [m for v in en.list_volumes() if d.number in v.disk_numbers for m in v.mount_points]
        data, err = bitlocker._read_first_sector(d.path)
        rec.update(number=d.number, instance_id=d.instance_id, attributes=partmgr_attributes(d.instance_id),
                   storage=get_disk(d.number), writable=d.writable, offline=d.offline, read_only=d.os_read_only,
                   mounted=mounted, raw_read=data is not None)
        say(f"  PhysicalDrive{d.number}  ディスクのインスタンスID: {d.instance_id}")
        say(f"  Partmgr Attributes（この PC の記録）: {rec['attributes']}   Get-Disk: {rec['storage']}")
        say(f"  書き込み={'可' if d.writable else '禁止' if d.writable is False else '不明'}  オフライン={d.offline}"
            f"  読み取り専用={d.os_read_only}  マウント={', '.join(mounted) or 'なし'}"
            f"  セクタ 0 の読み取り={'できた' if data else f'できない({err})'}")
    RESULT["steps"].append(rec)
    return d, rec


def wait_for(usb_id: str, timeout: int) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if find(usb_id) is not None:
            time.sleep(5)
            return True
        time.sleep(1)
    return False


def write_report() -> str:
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    base = os.path.join(ROOT, "logs", f"new_disk_policy_check_{time.strftime('%Y%m%d_%H%M%S')}")
    with open(base + ".txt", "w", encoding="utf-8-sig") as f:
        f.write("\n".join(LINES) + "\n")
    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump(RESULT, f, ensure_ascii=False, indent=2, default=str)
    return base


def run() -> int:
    say(f"新しいディスクのポリシー（OfflineAll）が初めて見るディスクに効くか  {time.strftime('%Y-%m-%d %H:%M:%S')}")
    if not k.is_admin():
        say("管理者として実行してください（バッチを右クリック →「管理者として実行」）")
        return 2
    st0 = wb.status()
    if st0["enabled"] or st0["san_managed"] or st0["disks"]:
        say(f"USB ライトブロッカーが既に有効、または前回の設定が残っています: {st0}。S-Imager のタブで解除してから実行してください。")
        return 2
    usb = [d for d in en.list_disks() if d.bus_type == "USB"]
    if len(usb) != 1 or not usb[0].usb.get("instance_id"):
        say(f"USB ディスクを 1 台だけ接続して実行してください（今 {len(usb)} 台）")
        return 2
    d0 = usb[0]
    usb_id = d0.usb["instance_id"]
    if not ask(f"PhysicalDrive{d0.number} {d0.model} は証拠ではなく、ファイルを閉じてありますか？ この PC からディスクの記録を"
               "削除して検出し直します（ディスクには書き込みません）。続けるなら y を入力して Enter（Enter だけだと中止）: "
               ).lower().startswith("y"):
        say("中止しました（何も変更していません）")
        return 2
    _, before = show("0. 変更前", usb_id)
    disk_iid = d0.instance_id
    try:
        st = wb.enable()
        say()
        say(f"USB ライトブロッカーを有効化: WriteProtect={st['value']} 新しいディスクのポリシー={st['san']}")
        ok(st["san"] == wb.OFFLINE_ALL, "新しいディスクのポリシーが OfflineAll")
        say()
        say("この PC からディスクの記録を削除して、検出し直します")
        run_cmd(["pnputil", "/remove-device", disk_iid])
        ok(partmgr_attributes(disk_iid) is None, "ディスクの記録（Partmgr Attributes）が消えた")
        run_cmd(["pnputil", "/scan-devices"])
        if not wait_for(usb_id, 60):
            say("  自動では再検出されませんでした。USB ディスクを抜いて、もう一度差してください（最大 300 秒待ちます）")
            wait_for(usb_id, 300)
        d, rec = show("1. 記録を消して検出し直した後（S-Imager はこのディスクに何もしていない）", usb_id)
        ok(d is not None, "ディスクが再検出された")
        ok(d is not None and d.writable is False and bool(d.offline) and bool(d.os_read_only),
           "初めて見るディスクとして、ポリシーでオフライン・読み取り専用・書き込み禁止になった")
        ok((rec.get("storage") or {}).get("OfflineReason") in ("Policy", 1, "1"), "オフラインの理由が「ポリシー」")
        ok(not rec.get("mounted"), "ボリュームがマウントされていない")
        ok(bool(rec.get("raw_read")), "読み取り専用ハンドルでセクタを読める（S-Imager の取得は可能）")
    finally:
        say()
        say("元に戻します")
        res = wb.disable()
        say(f"  WriteProtect={res['value']} 新しいディスクのポリシー={res['san']}")
        d = find(usb_id)
        if d is not None and (d.offline or d.os_read_only):
            wb.release_disk(d)
            say("  ディスクをオンライン・書き込み可に戻しました")
        elif d is None:
            say("  ディスクが見つかりません。差し直して Windows の「ディスクの管理」でオンラインにしてください")
    time.sleep(5)
    d, rec = show("2. 元に戻した後", usb_id)
    ok(res["value"] == st0["value"] and res["san"] == st0["san"],
       "WriteProtect と新しいディスクのポリシーが実行前と同じ")
    ok(d is not None and d.writable is True and not d.offline and not d.os_read_only, "ディスクが書き込み可・オンラインに戻った")
    ok(sorted(rec.get("mounted") or []) == sorted(before.get("mounted") or []), "マウント先（ドライブ文字）が実行前と同じ")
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
