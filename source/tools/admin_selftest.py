"""Real-device self test (run as Administrator).  Uses test VHDs only, never real evidence.

  python tools\\admin_selftest.py <work_dir_on_a_disk_other_than_the_VHD>

1. creates and attaches a 512 MiB VHDX (diskpart), GPT + NTFS, writes known files
2. physical disk acquisition RAW / E01 / AFF4  -> hash vs. an independent direct read of \\\\.\\PhysicalDriveN
3. volume acquisition (\\\\.\\Volume{GUID}) RAW -> hash vs. direct read of the volume
4. safety: destination on the VHD itself must be UNSAFE
5. disconnect: VHD detached during acquisition -> INCOMPLETE, no finished image
6. BitLocker state reported by the tool for every volume (no BitLocker media is created)
Results are written to <work_dir>\\admin_selftest_report.txt
"""
import ctypes
import ctypes.wintypes
import hashlib
import os
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from simager.device import enumerate as en  # noqa: E402
from simager.device.identity import DiskFingerprint, VolumeFingerprint  # noqa: E402
from simager.engine.job import Job  # noqa: E402
from simager.safety import checks  # noqa: E402

REPORT: list[str] = []


def say(msg):
    print(msg, flush=True)
    REPORT.append(msg)


def diskpart(script: str, work: str) -> str:
    p = os.path.join(work, "dp.txt")
    with open(p, "w", encoding="ascii") as f:
        f.write(script)
    out = subprocess.run(["diskpart", "/s", p], capture_output=True, text=True, encoding="cp932", errors="replace")
    return out.stdout + out.stderr


def direct_md5(path: str, size: int) -> str:
    """Independent simple synchronous read (no pipeline, no overlapped I/O)."""
    from simager.winapi import kernel as k, storage
    h = k.open_source_readonly(path, overlapped=False)
    try:
        try:
            k.ioctl(h, storage.FSCTL_ALLOW_EXTENDED_DASD_IO, None, 0, grow=False)
        except OSError:
            pass
        buf = ctypes.create_string_buffer(1 << 20)
        got = ctypes.wintypes.DWORD()
        md5, left = hashlib.md5(), size
        while left:
            n = min(1 << 20, left)
            if not k.ReadFile(h, buf, n, ctypes.byref(got), None) or got.value == 0:
                raise OSError(ctypes.get_last_error(), "direct read failed")
            md5.update(buf.raw[:got.value])
            left -= got.value
        return md5.hexdigest()
    finally:
        k.close(h)


def spec_for(source, work, fmt, comp, name):
    return {"source": source, "output": {"format": fmt, "dest_dir": os.path.join(work, "out"), "base_name": name,
                                         "compression": comp, "level": 1, "segment_size": 0},
            "perf": {"block_size": 4 << 20, "queue_depth": 8, "workers": 4, "buffer_mb": 256},
            "hashes": ["md5", "sha256"], "verify": True, "verify_independent": True, "case": {"case_number": "SELFTEST"},
            "work_dir": os.path.join(work, "w"), "log_dir": os.path.join(work, "logs")}


def disk_source(d):
    return {"kind": "disk", "mode": "disk", "device_path": d.path, "fingerprint": DiskFingerprint.from_disk(d).to_dict(),
            "size": d.size, "model": d.model, "serial": d.serial, "buses": [d.bus_type], "label": d.display_name}


def main():
    work = os.path.abspath(sys.argv[1])
    os.makedirs(work, exist_ok=True)
    if not ctypes.windll.shell32.IsUserAnAdmin():
        print("管理者として実行してください")
        return 2
    vhd = os.path.join(work, f"selftest_{int(time.time())}.vhdx")
    before = {d.number for d in en.list_disks()}
    say(diskpart(f'create vdisk file="{vhd}" maximum=512 type=expandable\nselect vdisk file="{vhd}"\nattach vdisk\n'
                 'convert gpt\ncreate partition primary\nformat fs=ntfs quick label=SELFTEST\nassign\n', work)[-400:])
    time.sleep(3)
    disks = en.list_disks()
    new = [d for d in disks if d.number not in before]
    if not new:
        say("VHD がディスクとして見えません")
        return 1
    d = new[0]
    say(f"テスト媒体: PhysicalDrive{d.number} {d.model} serial={d.serial!r} size={d.size} bus={d.bus_type} "
        f"logical/physical={d.logical_sector_size}/{d.physical_sector_size}")
    vol = next(v for v in en.list_volumes() if d.number in v.disk_numbers and v.filesystem == "NTFS")
    mp = vol.mount_points[0]
    with open(os.path.join(mp, "known.bin"), "wb") as f:
        f.write(os.urandom(64 << 20))
    say(f"ボリューム {mp} {vol.guid_path} size={vol.size}")
    # make the test disk read-only so Windows cannot change it between the reference read and the acquisition
    time.sleep(2)
    say(diskpart(f"select disk {d.number}\nattributes disk set readonly\n", work)[-200:])
    time.sleep(2)
    ok = True

    ref_disk = direct_md5(d.path, d.size)
    say(f"直接読み取り MD5 (PhysicalDrive{d.number}): {ref_disk}")
    for fmt, comp in (("RAW", "none"), ("E01", "deflate"), ("AFF4", "snappy")):
        r = Job(spec_for(disk_source(d), work, fmt, comp, f"disk_{fmt}"), lambda e: None).run()
        good = r["status"] == "COMPLETE" and r["verification"]["status"] == "PASS" and \
            r["acquisition_hashes"].get("md5") == ref_disk
        ok &= good
        say(f"[{'OK' if good else 'NG'}] 物理ディスク {fmt}/{comp}: status={r['status']} verify={r['verification']['status']} "
            f"md5={r['acquisition_hashes'].get('md5')} reader={r['verification'].get('reader')} "
            f"{r['pipeline'].get('bytes_read', 0) / max(r['pipeline'].get('elapsed', 1), 1e-6) / 1e6:.0f} MB/s"
            if r.get("pipeline") else f"[NG] {fmt}: {r['status']} {r['messages'][-3:]}")

    vsrc = {"kind": "volume", "mode": "volume", "device_path": vol.device_path,
            "volume_fingerprint": VolumeFingerprint.from_volume(vol).to_dict(),
            "member_fingerprints": [DiskFingerprint.from_disk(d).to_dict()], "size": vol.size, "buses": [d.bus_type],
            "label": vol.display_name}
    r = Job(spec_for(vsrc, work, "RAW", "none", "vol_RAW"), lambda e: None).run()
    ref_vol = direct_md5(vol.device_path, vol.size)
    good = r["status"] == "COMPLETE" and r["verification"]["status"] == "PASS" and r["acquisition_hashes"].get("md5") == ref_vol
    ok &= good
    say(f"[{'OK' if good else 'NG'}] ボリューム RAW: status={r['status']} verify={r['verification']['status']} "
        f"md5={r['acquisition_hashes'].get('md5')} direct={ref_vol} size={r.get('source_size')}")

    src_spec = checks.SourceSpec("disk", "vhd", [d.number], buses=[d.bus_type], identity_status=checks.SAFE)
    rep = checks.run_checks(src_spec, [os.path.join(mp, "out")], {"作業": os.path.join(work, "w")})
    dest_item = [i for i in rep.items if i.category == "保存先"][0]
    good = dest_item.status == checks.UNSAFE
    ok &= good
    say(f"[{'OK' if good else 'NG'}] 保存先=取得元VHD上: {dest_item.status} {dest_item.message}")

    # log / work folder on the source: nothing may be written there, not even the crash log
    from simager import crashlog
    from simager.engine.main import prepare_crash_log
    on_src = spec_for(disk_source(d), work, "RAW", "none", "logs_on_source")
    on_src["log_dir"], on_src["work_dir"] = os.path.join(mp, "logs"), os.path.join(mp, "work")
    ev = []
    crash = prepare_crash_log(on_src, ev.append)
    if crash is not None:
        crashlog.disable()
        crash.close()
    r = Job(on_src, ev.append).run()
    tried = [m for m in r["messages"] if "ログ書き込み失敗" in m]
    unchanged = direct_md5(d.path, d.size) == ref_disk
    good = (crash is None and any(e.get("type") == "log_dir_unsafe" for e in ev) and r["status"] == "BLOCKED"
            and not r.get("log_files") and not tried and not os.path.exists(os.path.join(mp, "logs")) and unchanged)
    ok &= good
    say(f"[{'OK' if good else 'NG'}] ログ・作業フォルダ=取得元VHD上: クラッシュログ={'作らない' if crash is None else '作った'} "
        f"status={r['status']} log_files={r.get('log_files')} 書き込み試行={tried} VHD全体MD5不変={unchanged}")

    # abort on a real device handle: CANCELLED, no finished image, .partial kept, prompt stop
    d = next(x for x in en.list_disks() if x.number == d.number)
    spec = spec_for(disk_source(d), work, "RAW", "none", "disk_cancel")
    spec["perf"].update(queue_depth=4, workers=1, block_size=1 << 20, buffer_mb=16)
    cancel, events, stop_at = threading.Event(), [], {}

    def fire(e):
        events.append(e)
        if not cancel.is_set() and e.get("type") == "progress" and e.get("bytes_done", 0) > (64 << 20):
            stop_at["t"] = time.perf_counter()
            cancel.set()
    r = Job(spec, fire, cancel).run()
    waited = time.perf_counter() - stop_at.get("t", time.perf_counter())
    out = os.path.join(work, "out", "disk_cancel.dd")
    good = (r["status"] == "CANCELLED" and not os.path.exists(out) and os.path.exists(out + ".partial")
            and not r.get("read_errors") and waited < 5.0)
    ok &= good
    say(f"[{'OK' if good else 'NG'}] 取得中の中止（実デバイス）: status={r['status']} 中止から停止まで {waited:.2f} 秒 "
        f"完成名={os.path.exists(out)} partial={os.path.exists(out + '.partial')} 読み取りエラー={len(r.get('read_errors') or [])}")

    from simager.device import bitlocker
    for v in en.list_volumes():
        say(f"BitLocker 判定 {v.mount_points or v.guid_path}: {bitlocker.volume_status(v).get('text')}")

    # disconnect during acquisition
    d = next(x for x in en.list_disks() if x.number == d.number)
    events = []
    spec = spec_for(disk_source(d), work, "E01", "deflate", "disk_disconnect")
    spec["perf"].update(queue_depth=1, workers=1, block_size=1 << 20, buffer_mb=8)
    job = Job(spec, events.append)

    def detach():
        while not any(e.get("type") == "progress" and e.get("bytes_done", 0) > (32 << 20) for e in events):
            time.sleep(0.05)
        diskpart(f'select vdisk file="{vhd}"\ndetach vdisk\n', work)
    t = threading.Thread(target=detach, daemon=True)
    t.start()
    r = job.run()
    finished = os.path.exists(os.path.join(work, "out", "disk_disconnect.E01"))
    good = r["status"] in ("INCOMPLETE", "CANCELLED") and not finished
    ok &= good
    say(f"[{'OK' if good else 'NG'}] 取得中の切断: status={r['status']} 完成イメージ有無={finished} {r['messages'][-2:]}")
    diskpart(f'select vdisk file="{vhd}"\ndetach vdisk\n', work)
    say("総合: " + ("すべて OK" if ok else "NG あり"))
    with open(os.path.join(work, "admin_selftest_report.txt"), "w", encoding="utf-8-sig") as f:
        f.write("\n".join(REPORT) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
