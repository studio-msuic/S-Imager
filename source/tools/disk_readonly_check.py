"""Can a USB SSD that ignores the USB write-protect policy (UAS) be made read-only with Windows' own disk state?
Run as Administrator, with a USB SSD that is NOT evidence.

  .venv\\Scripts\\python tools\\disk_readonly_check.py

Uses the Windows Storage cmdlets (no third-party tool):
  - new-disk policy (SAN policy) OfflineAll: newly discovered disks come up offline and read-only (Microsoft docs, diskpart "san")
  - Set-Disk -IsOffline / -IsReadOnly on the test disk (state kept by this PC: Enum\\<disk>\\Device Parameters\\Partmgr\\Attributes)
Checks after setting, after re-plugging, and after restoring:
  Partmgr Attributes, IOCTL_DISK_IS_WRITABLE, disk attributes, mounted volumes, reading sector 0 with a read-only handle,
  and the NVMe Health log through the Realtek bridge (read/write handle; S-Imager's acquisition does not need this).
Everything is put back to the state before, even when stopped halfway.  Report: logs\\disk_readonly_check_<time>.txt/.json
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
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import usb_smart_probe as probe  # noqa: E402
from simager.device import bitlocker  # noqa: E402
from simager.device import enumerate as en  # noqa: E402
from simager.winapi import kernel as k  # noqa: E402

LINES: list[str] = []
RESULT: dict = {"steps": []}


def say(msg: str = "") -> None:
    print(msg, flush=True)
    LINES.append(msg)


def ask(prompt: str) -> str:
    ans = input(prompt).strip()
    LINES.append(f"{prompt}{ans}")
    return ans


def ps(cmd: str) -> str:
    r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", cmd],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"PowerShell: {cmd}\n{r.stderr.strip()}")
    return r.stdout.strip()


def ps_json(cmd: str):
    out = ps("[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + cmd + " | ConvertTo-Json -Compress")
    return json.loads(out) if out else None


def find_disk(model: str):
    return next((d for d in en.list_disks() if d.bus_type == "USB" and d.model == model), None)


def partmgr_attributes(instance_id: str):
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            rf"SYSTEM\CurrentControlSet\Enum\{instance_id}\Device Parameters\Partmgr") as key:
            return winreg.QueryValueEx(key, "Attributes")[0]
    except OSError:
        return None


def mounted(number: int) -> list[str]:
    return [mp for v in en.list_volumes() if number in v.disk_numbers for mp in v.mount_points]


def check(label: str, model: str) -> dict:
    say()
    say(f"--- {label}  {time.strftime('%H:%M:%S')}")
    d = find_disk(model)
    rec: dict = {"label": label}
    if d is None:
        say("  ディスクが見つかりません")
        RESULT["steps"].append(rec)
        return rec
    st = ps_json(f"Get-Disk -Number {d.number} | Select-Object IsOffline,IsReadOnly,OfflineReason,OperationalStatus")
    rec.update(number=d.number, storage=st, partmgr_attributes=partmgr_attributes(d.instance_id),
               writable=d.writable, os_read_only=d.os_read_only, offline=d.offline, mounted=mounted(d.number))
    say(f"  PhysicalDrive{d.number}  Get-Disk: {st}")
    say(f"  Partmgr Attributes（この PC のレジストリ）: {rec['partmgr_attributes']}")
    say(f"  IOCTL_DISK_IS_WRITABLE: {'書き込み可' if d.writable else '書き込み禁止' if d.writable is False else '不明'}"
        f"  / ディスク属性 読み取り専用={d.os_read_only} オフライン={d.offline}")
    say(f"  マウントされたボリューム: {', '.join(rec['mounted']) or 'なし'}")
    data, err = bitlocker._read_first_sector(d.path)
    rec["raw_read"] = data is not None
    say(f"  読み取り専用ハンドルでセクタ 0 を読む: {'読めた（' + str(len(data)) + ' バイト）' if data is not None else f'読めない（WinError {err}）'}")
    if any(d.parent_instance_id.upper().startswith(x) for x in probe.REALTEK_IDS):
        pt = probe.probe_realtek(d.number)
        rec["pass_through"] = pt
        ok = [c for c in pt["commands"] if c.get("scsi_status") == 0 and c.get("bytes")]
        say(f"  変換チップ経由の SMART: {'読めた' if len(ok) == 2 else '読めない'}"
            + (f"（{pt['error']}）" if pt.get("error") else ""))
    RESULT["steps"].append(rec)
    return rec


def wait_replug(model: str, timeout: int = 300) -> None:
    say("  USB SSD を抜いて、もう一度差してください（最大 300 秒待ちます）")
    gone = False
    end = time.time() + timeout
    while time.time() < end:
        here = find_disk(model) is not None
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
    base = os.path.join(ROOT, "logs", f"disk_readonly_check_{time.strftime('%Y%m%d_%H%M%S')}")
    with open(base + ".txt", "w", encoding="utf-8-sig") as f:
        f.write("\n".join(LINES) + "\n")
    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump(RESULT, f, ensure_ascii=False, indent=2, default=str)
    return base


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


def run() -> int:
    say(f"USB SSD をディスク単位で読み取り専用にできるか  {time.strftime('%Y-%m-%d %H:%M:%S')}")
    if not k.is_admin():
        say("管理者として実行してください（バッチを右クリック →「管理者として実行」）")
        return 2
    usb = [d for d in en.list_disks() if d.bus_type == "USB"]
    if len(usb) != 1:
        say(f"USB ディスクを 1 台だけ接続して実行してください（今 {len(usb)} 台）")
        return 2
    d = usb[0]
    model = d.model
    policy = ps("(Get-StorageSetting).NewDiskPolicy")
    before = ps_json(f"Get-Disk -Number {d.number} | Select-Object IsOffline,IsReadOnly")
    RESULT.update(model=model, policy_before=policy, disk_before=before)
    say(f"対象: PhysicalDrive{d.number}  {d.vendor} {model}  （ドライブ {', '.join(mounted(d.number)) or 'なし'}）")
    say(f"実行前: 新しいディスクのポリシー={policy}  ディスク={before}")
    if not ask("このディスクは証拠ではなく、ファイルを閉じてありますか？ 一時的にオフラインにします。"
               "続けるなら y を入力して Enter（Enter だけだと中止）: ").lower().startswith("y"):
        say("中止しました（何も変更していません）")
        return 2
    check("1. 変更前", model)
    try:
        ps("Set-StorageSetting -NewDiskPolicy OfflineAll")
        ps(f"Set-Disk -Number {d.number} -IsOffline $true")
        ps(f"Set-Disk -Number {d.number} -IsReadOnly $true")
        say()
        say(f"変更: 新しいディスクのポリシー={ps('(Get-StorageSetting).NewDiskPolicy')}、ディスクをオフライン・読み取り専用に")
        check("2. オフライン・読み取り専用にした直後", model)
        wait_replug(model)
        check("3. 抜き差し後（状態が保たれるか）", model)
    finally:
        say()
        say("元に戻します")
        cur = find_disk(model)
        if cur is not None:
            ps(f"Set-Disk -Number {cur.number} -IsReadOnly ${str(bool(before['IsReadOnly'])).lower()}")
            ps(f"Set-Disk -Number {cur.number} -IsOffline ${str(bool(before['IsOffline'])).lower()}")
        else:
            say("  ディスクが見つからないため、ディスクの状態は戻せていません。差し直してからもう一度実行してください")
        ps(f"Set-StorageSetting -NewDiskPolicy {policy}")
        RESULT["policy_after"] = ps("(Get-StorageSetting).NewDiskPolicy")
        say(f"  新しいディスクのポリシー: {RESULT['policy_after']}（実行前と同じ={RESULT['policy_after'] == policy}）")
    check("4. 元に戻した後", model)
    return 0


if __name__ == "__main__":
    sys.exit(main())
