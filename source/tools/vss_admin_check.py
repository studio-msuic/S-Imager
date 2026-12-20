"""VSS info check on this PC (run as Administrator).  Compares S-Imager's direct parse with what Windows reports.

  .venv\\Scripts\\python tools\\vss_admin_check.py

1. every NTFS volume is read the same way as the "VSS info" button (physical disk region, or the decrypted
   volume device for an unlocked BitLocker volume)
2. Windows' view: Win32_ShadowCopy / Win32_ShadowStorage (WMI) and the text of `vssadmin list shadows`
3. per shadow copy: ID, set ID, creation time, originating / service machine, attributes must match
4. if this PC has no shadow copies, it asks before creating one on the system drive; that one is deleted at the end
The report goes to logs\\vss_admin_check_<time>.txt.
"""
import datetime
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from simager.device import enumerate as en  # noqa: E402
from simager.device import vss  # noqa: E402
from simager.winapi import kernel as k  # noqa: E402

LINES: list[str] = []
WMI_FLAGS = [("Persistent", 0x1, True), ("ClientAccessible", 0x4, True), ("NoAutoRelease", 0x8, True),
             ("NoWriters", 0x10, True), ("Differential", 0x20000, True), ("Transportable", 0x20, False),
             ("NotSurfaced", 0x40, False), ("HardwareAssisted", 0x10000, False), ("Plex", 0x40000, False),
             ("Imported", 0x80000, False), ("ExposedLocally", 0x100000, False), ("ExposedRemotely", 0x200000, False)]


def say(msg: str) -> None:
    print(msg, flush=True)
    LINES.append(msg)


def ok(cond: bool, what: str) -> bool:
    say(f"[{'OK' if cond else 'NG'}] {what}")
    return cond


def powershell(script: str):
    out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                          "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + script],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    txt = out.stdout.strip()
    if out.returncode or not txt:
        if out.stderr.strip():
            say(out.stderr.strip()[-600:])
        return []
    data = json.loads(txt)
    return data if isinstance(data, list) else [data]


def wmi_shadows() -> list[dict]:
    props = ",".join(["ID", "SetID", "VolumeName", "DeviceObject", "OriginatingMachine", "ServiceMachine",
                      "ProviderID", "State"] + [n for n, _, _ in WMI_FLAGS])
    return powershell("Get-CimInstance Win32_ShadowCopy | ForEach-Object { $o = $_ | Select-Object " + props +
                      "; $o | Add-Member Created $_.InstallDate.ToUniversalTime().ToString('o'); $o }"
                      " | ConvertTo-Json -Depth 3")


def wmi_storage() -> list[dict]:
    return powershell("Get-CimInstance Win32_ShadowStorage | ForEach-Object { [pscustomobject]@{"
                      "Volume=$_.Volume.DeviceID; DiffVolume=$_.DiffVolume.DeviceID; MaxSpace=$_.MaxSpace;"
                      "AllocatedSpace=$_.AllocatedSpace; UsedSpace=$_.UsedSpace} } | ConvertTo-Json -Depth 3")


def vssadmin() -> str:
    out = subprocess.run(["vssadmin", "list", "shadows"], capture_output=True, text=True, encoding="cp932",
                         errors="replace")
    return (out.stdout + out.stderr).strip()


def create_shadow(volume: str) -> str | None:
    rows = powershell(f"$r = Invoke-CimMethod -ClassName Win32_ShadowCopy -MethodName Create -Arguments "
                      f"@{{Volume='{volume}'; Context='ClientAccessible'}}; [pscustomobject]@{{rv=$r.ReturnValue; "
                      f"id=$r.ShadowID}} | ConvertTo-Json")
    if not rows or rows[0].get("rv") != 0:
        say(f"シャドウコピーを作成できませんでした: {rows}")
        return None
    return rows[0]["id"]


def delete_shadow(sid: str) -> None:
    powershell(f"Get-CimInstance Win32_ShadowCopy | Where-Object {{ $_.ID -eq '{sid}' }} | Remove-CimInstance; "
               "'[]'")
    say(f"作成したシャドウコピーを削除しました: {sid}")


def target_of(v: en.VolumeInfo) -> dict | None:
    bl = v.bitlocker or {}
    if bl.get("encrypted"):
        return None if bl.get("locked") else {"volume_path": v.device_path, "volumes": [v]}
    if len(v.extents or []) != 1:
        return None
    e = v.extents[0]
    return {"disk_number": e["disk_number"], "volumes": [v], "region": (e["offset"], e["length"])}


def norm(g: str | None) -> str:
    return (g or "").strip("{}").lower()


def parse_time(s: str) -> datetime.datetime:
    s = s.rstrip("Z")
    if "." in s:
        head, frac = s.split(".", 1)
        tz = ""
        for sep in ("+", "-"):
            if sep in frac:
                frac, tz = frac.split(sep, 1)
                tz = sep + tz
        s = f"{head}.{frac[:6]}{tz}"
    t = datetime.datetime.fromisoformat(s)
    return t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)


def compare(v: en.VolumeInfo, parsed: vss.VolumeVss, wmi: list[dict], storage: list[dict]) -> list[bool]:
    results = []
    mine = [w for w in wmi if norm(w.get("VolumeName")) == norm(v.guid_path) or
            (w.get("VolumeName") or "").lower().rstrip("\\") == v.guid_path.lower().rstrip("\\")]
    by_id = {norm(s.shadow_id): s for s in parsed.shadows}
    results.append(ok({norm(w["ID"]) for w in mine} == set(by_id),
                      f"シャドウコピーの ID の集合が一致（直接解析 {len(by_id)} 個 / Windows {len(mine)} 個）"))
    for w in mine:
        s = by_id.get(norm(w["ID"]))
        if s is None:
            say(f"  直接解析に無い: {w['ID']}  {w.get('DeviceObject')}")
            continue
        say(f"  No.{s.number} {s.shadow_id}  Windows 側の名前: {w.get('DeviceObject')}")
        results.append(ok(norm(w.get("SetID")) == norm(s.set_id), f"    セット ID {s.set_id}"))
        diff = abs((parse_time(w["Created"]) - s.creation_time).total_seconds()) if s.creation_time else None
        results.append(ok(diff is not None and diff < 1.0,
                          f"    作成時刻 {vss.utc_time(s.creation_time)} / Windows {w['Created']}（差 {diff} 秒）"))
        results.append(ok((w.get("OriginatingMachine") or "").lower() == s.originating_machine.lower(),
                          f"    元のコンピューター {s.originating_machine!r} / Windows {w.get('OriginatingMachine')!r}"))
        results.append(ok((w.get("ServiceMachine") or "").lower() == s.service_machine.lower(),
                          f"    サービス コンピューター {s.service_machine!r} / Windows {w.get('ServiceMachine')!r}"))
        for name, bit, strict in WMI_FLAGS:
            mine_flag, win_flag = bool((s.attributes or 0) & bit), bool(w.get(name))
            if strict:
                results.append(ok(mine_flag == win_flag, f"    属性 {name}: 直接解析={mine_flag} Windows={win_flag}"))
            elif mine_flag != win_flag:
                say(f"    [参考] 属性 {name}: 直接解析={mine_flag} Windows={win_flag}（実行時の状態のため不一致はありうる）")
        say(f"    種類 {vss.context_text(s.context)}  属性 {', '.join(vss.attribute_names(s.attributes))}  "
            f"[参考] カタログの Allocated size {s.allocated_size}（表示には使わない）")
    for st in storage:
        if norm(st.get("Volume")) == norm(v.guid_path) or (st.get("Volume") or "").lower() == v.guid_path.lower():
            say(f"  [参考] Win32_ShadowStorage: MaxSpace={st.get('MaxSpace')} AllocatedSpace={st.get('AllocatedSpace')} "
                f"UsedSpace={st.get('UsedSpace')} DiffVolume={st.get('DiffVolume')} / VSS ヘッダーの最大サイズ={parsed.max_size}")
    return results


def main() -> int:
    if not k.is_admin():
        print("管理者として実行してください")
        return 2
    say(f"VSS 情報の照合  {time.strftime('%Y-%m-%d %H:%M:%S')}  {os.environ.get('COMPUTERNAME', '')}")
    created = None
    results = []
    try:
        if not wmi_shadows():
            ans = input("この PC にシャドウコピーがありません。システムドライブに一時的に作成して照合し、"
                        "終了時に削除しますか？ [y/N] ").strip().lower()
            if ans == "y":
                created = create_shadow(os.environ.get("SystemDrive", "C:") + "\\")
                if created:
                    say(f"照合用にシャドウコピーを作成しました: {created}")
        wmi, storage = wmi_shadows(), wmi_storage()
        say(f"Windows（WMI）のシャドウコピー: {len(wmi)} 個")
        checked = 0
        for v in en.list_volumes():
            if (v.filesystem or "").upper() != "NTFS":
                continue
            t = target_of(v)
            if t is None:
                say(f"\n{v.display_name}: 対象外（複数ディスクにまたがる、またはロック中）")
                continue
            say(f"\n== {v.display_name}  {v.guid_path}")
            t0 = time.monotonic()
            parsed = vss.scan(t)[0]
            say(f"  直接解析: {parsed.message}（{time.monotonic() - t0:.2f} 秒）")
            for line in vss.volume_lines(parsed)[2:]:
                say(line)
            results += compare(v, parsed, wmi, storage)
            checked += 1
        results.append(ok(checked > 0, f"NTFS ボリュームを {checked} 個照合した"))
        results.append(ok(len(wmi) > 0, "Windows 側にシャドウコピーがあり、中身の照合ができた"))
        say("\n---- vssadmin list shadows ----")
        say(vssadmin())
    finally:
        if created:
            delete_shadow(created)
    ng = results.count(False)
    say(f"\n結果: OK {results.count(True)} / NG {ng}")
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    path = os.path.join(ROOT, "logs", time.strftime("vss_admin_check_%Y%m%d_%H%M%S.txt"))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(LINES) + "\n")
    print(f"記録: {path}")
    return 1 if ng else 0


if __name__ == "__main__":
    sys.exit(main())
