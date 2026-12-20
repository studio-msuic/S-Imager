"""Automount switch check on this PC (run as Administrator).  Uses a test VHD only, never real evidence.

  .venv\\Scripts\\python tools\\automount_admin_check.py [work_dir]

1. state before, read from the mount manager and from the registry value NoAutoMount
2. disable -> the mount manager reports disabled and NoAutoMount=1
3. a VHD created and formatted while disabled gets no drive letter, also after detach and re-attach
4. for reference: the drive letter of that VHD when re-attached after automount is enabled again
5. with that letter remembered, the VHD gets it again while disabled; after forget_absent (mountvol /R) it gets none
6. the state of step 1 is restored (also when stopped halfway); the VHD is detached and deleted; the MountedDevices
   entries of other devices removed by step 5 are written back
The report goes to logs\\automount_admin_check_<time>.txt.
"""
import glob
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from simager.device import automount as am  # noqa: E402
from simager.device import enumerate as en  # noqa: E402
from simager.winapi import kernel as k  # noqa: E402

LINES: list[str] = []


def say(msg: str) -> None:
    print(msg, flush=True)
    LINES.append(msg)


def ok(cond: bool, what: str) -> bool:
    say(f"[{'OK' if cond else 'NG'}] {what}")
    return cond


def diskpart(script: str, work: str) -> str:
    p = os.path.join(work, "dp.txt")
    with open(p, "w", encoding="ascii") as f:
        f.write(script)
    out = subprocess.run(["diskpart", "/s", p], capture_output=True, text=True, encoding="cp932", errors="replace")
    return out.stdout + out.stderr


def raw_registry():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, am.KEY) as key:
            return winreg.QueryValueEx(key, am.VALUE)[0]
    except FileNotFoundError:
        return None


def mounted_devices() -> dict:
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, am.MOUNTED_DEVICES) as key:
        return {n: (d, t) for n, d, t in (winreg.EnumValue(key, i) for i in range(winreg.QueryInfoKey(key)[1]))}


def restore_mounted_devices(saved: dict) -> int:
    import winreg
    gone = {n: v for n, v in saved.items() if n not in mounted_devices()}
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, am.MOUNTED_DEVICES, 0, winreg.KEY_SET_VALUE) as key:
        for n, (d, t) in gone.items():
            winreg.SetValueEx(key, n, 0, t, d)
    return len(gone)


def vhd_letters(disk_no: int) -> list[str] | None:
    vols = [v for v in en.list_volumes() if disk_no in v.disk_numbers]
    return None if not vols else [mp for v in vols for mp in v.mount_points]


def attach(vhd: str, work: str, before: set) -> int | None:
    diskpart(f'select vdisk file="{vhd}"\nattach vdisk\n', work)
    for _ in range(20):
        time.sleep(1)
        new = [d.number for d in en.list_disks() if d.number not in before]
        if new and vhd_letters(new[0]) is not None:
            time.sleep(3)
            return new[0]
    return None


def detach(vhd: str, work: str) -> bool:
    out = ""
    for _ in range(10):
        out = diskpart(f'select vdisk file="{vhd}"\ndetach vdisk\n', work)
        time.sleep(2)
        try:
            with open(vhd, "rb+"):
                return True
        except OSError:
            pass
    say(f"VHD を切り離せませんでした: {vhd}\n{out[-400:]}")
    return False


def remove(vhd: str, work: str) -> None:
    if detach(vhd, work):
        try:
            os.remove(vhd)
        except OSError as e:
            say(f"VHD を削除できませんでした: {e}")


def main() -> int:
    if not k.is_admin():
        print("管理者として実行してください")
        return 2
    work = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(tempfile.gettempdir(), "simager_automount_check"))
    os.makedirs(work, exist_ok=True)
    work = os.path.realpath(work)  # diskpart treats an 8.3 short path as a different vdisk
    results = []
    first = am.status()
    reg_first = raw_registry()
    say(f"実行前: {am.describe(first)}  読み取り元={first['source']}  NoAutoMount={reg_first!r}")
    results.append(ok(first["source"] == "mountmgr", "マウントマネージャーから状態を読めた"))
    for old in glob.glob(os.path.join(work, "automount_*.vhdx")):
        say(f"前回の残り: {old}")
        remove(old, work)
    vhd = os.path.join(work, f"automount_{int(time.time())}.vhdx")
    created = False
    saved = mounted_devices()
    scrubbed = False
    try:
        st = am.disable()
        results.append(ok(st["enabled"] is False, "無効にした後、マウントマネージャーが「無効」を返す"))
        results.append(ok(raw_registry() == 1, f"無効にした後の NoAutoMount=1（実際: {raw_registry()!r}）"))

        before = {d.number for d in en.list_disks()}
        out = diskpart(f'create vdisk file="{vhd}" maximum=64 type=expandable\nselect vdisk file="{vhd}"\nattach vdisk\n'
                       'convert mbr\ncreate partition primary\nformat fs=fat32 quick label=AMTEST\n', work)
        created = os.path.exists(vhd)
        time.sleep(4)
        new = [d.number for d in en.list_disks() if d.number not in before]
        if not ok(bool(new), "テスト用 VHD がディスクとして見える"):
            say(out[-600:])
            return 1
        n = new[0]
        letters = vhd_letters(n)
        say(f"テスト用 VHD: PhysicalDrive{n}  ボリュームのマウント先={letters}")
        results.append(ok(letters == [], "無効のまま作成したボリュームにドライブ文字が付かない"))
        detach(vhd, work)
        n = attach(vhd, work, before)
        letters = vhd_letters(n) if n is not None else None
        say(f"切り離して再接続: PhysicalDrive{n}  マウント先={letters}")
        results.append(ok(letters == [], "再接続してもドライブ文字が付かない"))
        detach(vhd, work)

        st = am.enable()
        results.append(ok(st["enabled"] is True, "有効に戻した後、マウントマネージャーが「有効」を返す"))
        n = attach(vhd, work, before)
        remembered = vhd_letters(n) if n is not None else None
        say(f"参考: 有効に戻して再接続したときのマウント先={remembered}")
        detach(vhd, work)

        if ok(bool(remembered), "有効の間に接続したので、ドライブ文字が記録された"):
            am.disable()
            n = attach(vhd, work, before)
            letters = vhd_letters(n) if n is not None else None
            say(f"記録が残ったまま無効で再接続: マウント先={letters}")
            results.append(ok(bool(letters), "記録が残っていると、無効でもドライブ文字が付く（消す機能が要る理由）"))
            detach(vhd, work)
            scrubbed = True
            res = am.forget_absent()
            say(f"接続していない機器の記録を消した: ドライブ文字={res['letters']}  記録 {res['entries']} 件")
            results.append(ok(remembered[0].rstrip("\\") in res["letters"], "テスト用 VHD のドライブ文字の記録が消えた"))
            n = attach(vhd, work, before)
            letters = vhd_letters(n) if n is not None else None
            say(f"記録を消して無効で再接続: マウント先={letters}")
            results.append(ok(letters == [], "記録を消した後は、無効の間ドライブ文字が付かない"))
            detach(vhd, work)
        else:
            results.append(False)
    finally:
        if scrubbed:
            say(f"ほかの機器の記録を書き戻した: {restore_mounted_devices(saved)} 件")
            results.append(ok(set(saved) <= set(mounted_devices()), "ほかの機器の記録が実行前と同じに戻った"))
        (am.enable if first["enabled"] else am.disable)()
        last = am.status()
        say(f"終了時: {am.describe(last)}  NoAutoMount={raw_registry()!r}")
        results.append(ok(last["enabled"] == first["enabled"], "実行前の状態に戻った"))
        if created:
            remove(vhd, work)
    say("総合: " + ("すべて OK" if all(results) else "NG あり"))
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    out = os.path.join(ROOT, "logs", f"automount_admin_check_{time.strftime('%Y%m%d_%H%M%S')}.txt")
    with open(out, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(LINES) + "\n")
    print(f"\n結果: {out}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
