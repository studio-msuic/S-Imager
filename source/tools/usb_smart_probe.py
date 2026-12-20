"""USB SSD: what S-Imager reads today vs. what an NVMe pass-through through the USB bridge would read.
Run as Administrator, on a disk that is NOT evidence (it opens the disk with read/write access).

  .venv\\Scripts\\python tools\\usb_smart_probe.py

1. today's method (query-only handle, no data access): device descriptor, SMART/TRIM section
2. Realtek RTL9210/9220 bridge only: the disk is opened with GENERIC_READ|GENERIC_WRITE and two read-only
   NVMe admin commands are sent through the bridge's vendor SCSI command (0xE4, as smartmontools "sntrealtek"):
   Identify Controller (opcode 0x06, CNS 1) and Get Log Page 0x02 (SMART / Health Information, 512 bytes).
   No write command is sent.  Other bridge chips are not touched.
The report goes to logs\\usb_smart_probe_<time>.txt and .json.
"""
import ctypes
import json
import os
import struct
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from simager.device import enumerate as en  # noqa: E402
from simager.device import smart  # noqa: E402
from simager.winapi import kernel as k  # noqa: E402

IOCTL_SCSI_PASS_THROUGH = 0x4D004
SCSI_IOCTL_DATA_IN = 1
SPT_LEN = 56
SENSE_LEN = 32
DATA_OFF = 96
REALTEK_IDS = ("USB\\VID_0BDA&PID_9210", "USB\\VID_0BDA&PID_9220")
GENERIC_RW = 0xC0000000

LINES: list[str] = []


def say(msg: str = "") -> None:
    print(msg, flush=True)
    LINES.append(msg)


def realtek_cdb(opcode: int, cdw10: int, size: int) -> bytes:
    cdb = bytearray(16)
    cdb[0] = 0xE4
    struct.pack_into("<H", cdb, 1, size)
    cdb[3] = opcode
    cdb[4] = cdw10 & 0xFF
    return bytes(cdb)


def pass_through_in(h: int, cdb: bytes, size: int) -> tuple[bytes, int, bytes]:
    spt = struct.pack("<HBBBBBBB3xII4xQI16s4x", SPT_LEN, 0, 0, 0, 0, len(cdb), SENSE_LEN, SCSI_IOCTL_DATA_IN,
                      size, 10, DATA_OFF, SPT_LEN, cdb)
    buf = spt + b"\0" * (DATA_OFF - SPT_LEN) + b"\0" * size
    out = k.ioctl(h, IOCTL_SCSI_PASS_THROUGH, buf, len(buf), grow=False)
    status = out[2]
    got = struct.unpack_from("<I", out, 12)[0]
    sense = out[SPT_LEN:SPT_LEN + SENSE_LEN]
    return out[DATA_OFF:DATA_OFF + min(got, size)], status, sense


def ascii_field(b: bytes) -> str:
    return b.decode("ascii", "replace").strip(" \0")


def probe_realtek(number: int) -> dict:
    res: dict = {"opened_with": "GENERIC_READ|GENERIC_WRITE", "commands": []}
    path = "\\\\.\\PhysicalDrive%d" % number
    h = k.CreateFileW(path, GENERIC_RW, k.FILE_SHARE_READ | k.FILE_SHARE_WRITE, None, k.OPEN_EXISTING, 0, None)
    if h == k.INVALID_HANDLE_VALUE or h is None:
        res["error"] = f"CreateFileW(read/write) {path}: WinError {ctypes.get_last_error()}"
        return res
    try:
        for name, opcode, cdw10, size in (("Identify Controller", 0x06, 0x01, 4096),
                                          ("Get Log Page 0x02 (SMART / Health)", 0x02, 0x02, 512)):
            cdb = realtek_cdb(opcode, cdw10, size)
            entry = {"name": name, "cdb": cdb.hex(" ")}
            try:
                data, status, sense = pass_through_in(h, cdb, size)
                entry.update(scsi_status=status, bytes=len(data), sense=sense[:18].hex(" "))
                if status == 0 and len(data) == size:
                    if opcode == 0x06:
                        entry["serial"] = ascii_field(data[4:24])
                        entry["model"] = ascii_field(data[24:64])
                        entry["firmware"] = ascii_field(data[64:72])
                    else:
                        entry["health"] = smart.parse_nvme_health(data)
                        entry["raw_head"] = data[:32].hex(" ")
            except OSError as e:
                entry["error"] = str(e)
            res["commands"].append(entry)
    finally:
        k.close(h)
    return res


def main() -> int:
    say(f"S-Imager USB SSD probe  {time.strftime('%Y-%m-%d %H:%M:%S')}  admin={k.is_admin()}")
    if not k.is_admin():
        say("[NG] Not running as Administrator: only part 1 can be shown.")
    out = []
    for d in en.list_disks():
        if d.bus_type != "USB":
            continue
        say()
        say("=" * 72)
        say(f"PhysicalDrive{d.number}  bus={d.bus_type}  bridge={d.parent_instance_id}")
        say("-" * 72)
        say("1. Today's method (query-only handle, no data access)")
        say(f"  vendor / model / serial : {d.vendor} / {d.model} / {d.serial}")
        st = smart.read_disk(d)
        for line in smart.report_lines(st):
            say(line)
        rec = {"disk": d.number, "bridge": d.parent_instance_id, "descriptor": {"vendor": d.vendor, "model": d.model,
                                                                                "serial": d.serial},
               "today": st}
        say("-" * 72)
        say("2. NVMe pass-through through the USB bridge (read/write handle, read-only NVMe commands)")
        if not any(d.parent_instance_id.upper().startswith(x) for x in REALTEK_IDS):
            say("  skipped: not a Realtek RTL9210/9220 bridge")
        elif not k.is_admin():
            say("  skipped: needs Administrator")
        else:
            pt = probe_realtek(d.number)
            rec["pass_through"] = pt
            say(f"  opened with            : {pt['opened_with']}")
            if pt.get("error"):
                say(f"  error                  : {pt['error']}")
            for c in pt["commands"]:
                say(f"  {c['name']}")
                say(f"    CDB                  : {c['cdb']}")
                if c.get("error"):
                    say(f"    error                : {c['error']}")
                    continue
                say(f"    SCSI status / bytes  : {c.get('scsi_status')} / {c.get('bytes')}  sense {c.get('sense')}")
                if "model" in c:
                    say(f"    model / serial / FW  : {c['model']} / {c['serial']} / {c['firmware']}")
                if "health" in c:
                    for i in smart.nvme_items(c["health"]):
                        say(f"    {smart.LEVEL_MARK.get(i['level'], '')}{i['label']}: {i['value']}")
                    say(f"    raw (first 32 bytes) : {c['raw_head']}")
        out.append(rec)
    if not out:
        say("No USB disk found.")
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    base = os.path.join(ROOT, "logs", f"usb_smart_probe_{time.strftime('%Y%m%d_%H%M%S')}")
    with open(base + ".txt", "w", encoding="utf-8-sig") as f:
        f.write("\n".join(LINES) + "\n")
    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2, default=str)
    say()
    say(f"report: {base}.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
