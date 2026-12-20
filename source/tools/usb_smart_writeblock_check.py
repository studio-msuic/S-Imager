"""Does the NVMe pass-through of a USB SSD (Realtek RTL9210/9220) still work while S-Imager's USB write blocker is on?
Run as Administrator, with a USB SSD that is NOT evidence.

  .venv\\Scripts\\python tools\\usb_smart_writeblock_check.py

1. write blocker off: disk writable?, read/write open + Identify / Health log (baseline)
2. write blocker on (StorageDevicePolicies\\WriteProtect=1), user re-plugs the SSD: disk writable?,
   read/write open allowed?, Identify / Health log answered?
3. write blocker off again (back to the state before), user re-plugs: writable again?
The write blocker is turned off again even when stopped halfway.  Report: logs\\usb_smart_writeblock_check_<time>.txt/.json
"""
import json
import os
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import usb_smart_probe as probe  # noqa: E402
from simager.device import enumerate as en  # noqa: E402
from simager.device import usb_writeblock as wb  # noqa: E402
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


def realtek_disks():
    return [d for d in en.list_disks()
            if d.bus_type == "USB" and any(d.parent_instance_id.upper().startswith(x) for x in probe.REALTEK_IDS)]


def raw_state() -> dict:
    b = wb.WinregBackend()
    return {"WriteProtect": b.get(wb.VALUE), "SImagerPreviousWriteProtect": b.get(wb.PREV_VALUE)}


def wait_replug(timeout: int = 300):
    say("  USB SSD を「ハードウェアの安全な取り外し」で外してから抜き、もう一度差してください（最大 300 秒待ちます）")
    say("  BitLocker のロック解除を求められたら解除してください（SMART の確認には不要ですが、普段どおりの状態にするため）")
    gone = False
    end = time.time() + timeout
    while time.time() < end:
        now = realtek_disks()
        if not gone and not now:
            gone = True
            say("  取り外しを確認")
        if gone and now:
            time.sleep(5)
            return realtek_disks()
        time.sleep(1)
    say("  時間切れ（抜き差しを確認できませんでした）")
    return realtek_disks()


def step(label: str, disks) -> dict:
    say()
    say(f"--- {label}  {time.strftime('%H:%M:%S')}")
    rec: dict = {"label": label, "disks": []}
    if not disks:
        say("  Realtek 変換チップの USB SSD が見つかりません")
    for d in disks:
        w = {True: "可", False: "禁止"}.get(d.writable, "不明")
        say(f"  PhysicalDrive{d.number}  {d.model}  書き込み={w}  OS読み取り専用属性={d.os_read_only}")
        pt = probe.probe_realtek(d.number)
        opened = not pt.get("error")
        say(f"  書き込み権限付きで開く : {'できた' if opened else '拒否された'}" + (f"（{pt['error']}）" if not opened else ""))
        for c in pt["commands"]:
            if c.get("error"):
                say(f"  {c['name']}: 失敗 {c['error']}")
            elif c.get("scsi_status") == 0 and c.get("bytes"):
                extra = ""
                if "serial" in c:
                    extra = f"  シリアル {c['serial']}"
                if "health" in c:
                    h = c["health"]
                    extra = (f"  温度 {h['temperature_k'] - 273} °C / 寿命の使用率 {h['percentage_used']} % / "
                             f"通電 {h['power_on_hours']} 時間")
                say(f"  {c['name']}: 応答あり（{c['bytes']} バイト）{extra}")
            else:
                say(f"  {c['name']}: 応答なし（SCSI 状態 {c.get('scsi_status')}、sense {c.get('sense')}）")
        rec["disks"].append({"number": d.number, "writable": d.writable, "os_read_only": d.os_read_only,
                             "pass_through": pt})
    RESULT["steps"].append(rec)
    return rec


def write_report() -> str:
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    base = os.path.join(ROOT, "logs", f"usb_smart_writeblock_check_{time.strftime('%Y%m%d_%H%M%S')}")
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
    say(f"USB SSD の SMART 読み出し × USB ライトブロッカー  {time.strftime('%Y-%m-%d %H:%M:%S')}")
    if not k.is_admin():
        say("管理者として実行してください（バッチを右クリック →「管理者として実行」）")
        return 2
    before = raw_state()
    say(f"実行前のレジストリ: {before}")
    if wb.status()["enabled"]:
        say("USB ライトブロッカーが既に有効です。S-Imager の「USBライトブロッカー」タブで解除してから実行してください。")
        return 2
    disks = realtek_disks()
    if not disks:
        say("Realtek 変換チップの USB SSD を差してから実行してください。")
        return 2
    if not ask("D ドライブのファイルを閉じましたか？ 確認の途中で 2 回抜き差しします。"
               "続けるなら y を入力して Enter（Enter だけだと中止）: ").lower().startswith("y"):
        say("中止しました（何も変更していません）")
        return 2
    step("1. ライトブロッカー無効（基準）", disks)
    enabled = False
    try:
        st = wb.enable()
        enabled = True
        say()
        say(f"ライトブロッカーを有効化: {raw_state()}  enabled={st['enabled']}")
        step("2. ライトブロッカー有効・抜き差し後", wait_replug())
    finally:
        if enabled:
            wb.disable()
            after = raw_state()
            say()
            say(f"ライトブロッカーを解除: {after}  実行前と同じ={after == before}")
            RESULT["restored"] = after == before
    step("3. ライトブロッカー解除・抜き差し後", wait_replug())
    return 0


if __name__ == "__main__":
    sys.exit(main())
