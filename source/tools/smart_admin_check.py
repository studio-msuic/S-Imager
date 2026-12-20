"""SMART / NVMe health / TRIM check on this PC (run as Administrator).  Reads only.

  .venv\\Scripts\\python tools\\smart_admin_check.py

For every physical disk: the SMART section as written to the acquisition logs, plus checks that
  - the WMI routes (FailurePredict*, MSFT_StorageReliabilityCounter) answered for internal SATA/NVMe disks
  - no disk handle with write access was opened (the module opens query handles only)
Each step is time-stamped (a click in the console window pauses the script until Esc is pressed).
The report goes to logs\\smart_admin_check_<time>.txt and .json.
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from simager.device import enumerate as en  # noqa: E402
from simager.device import smart  # noqa: E402
from simager.winapi import kernel as k  # noqa: E402

LINES: list[str] = []


T0 = time.time()


def say(msg: str) -> None:
    print(msg, flush=True)
    LINES.append(msg)


def mark(what: str) -> None:
    """Time stamps per step, so a stall (WMI, console selection mode, ...) can be located afterwards."""
    say(f"  [{time.strftime('%H:%M:%S')} +{time.time() - T0:.1f} s] {what}")


def main() -> int:
    say(f"S-Imager SMART check  {time.strftime('%Y-%m-%d %H:%M:%S')}  admin={k.is_admin()}")
    if not k.is_admin():
        say("[NG] Not running as Administrator. Right-click smart_admin_check.bat and choose 'Run as administrator'.")
    opened = []
    real_open = k.CreateFileW

    def spy(path, access, *a):
        opened.append((path, access))
        return real_open(path, access, *a)
    k.CreateFileW = spy
    results = []
    mark("listing disks")
    disks = en.list_disks()
    mark(f"listed {len(disks)} disk(s)")
    for d in disks:
        say("")
        say(f"PhysicalDrive{d.number}  {d.model}  bus={d.bus_type}  instance={d.instance_id}")
        t0 = time.time()
        mark("reading SMART / TRIM")
        st = smart.read_disk_with_timeout(d, 120)
        mark("read finished")
        st["elapsed"] = round(time.time() - t0, 2)
        results.append(st)
        for line in smart.report_lines(st):
            say(line)
        say(f"  elapsed {st['elapsed']} s / methods: {', '.join(st.get('methods') or []) or '-'}")
        if d.bus_type in ("SATA", "ATA", "NVMe", "SAS", "SCSI", "RAID") and k.is_admin():
            wmi = [m for m in st.get("methods") or [] if m.startswith("WMI")]
            say(f"[{'OK' if wmi else 'NG'}] WMI route answered for an internal disk")
    k.CreateFileW = real_open
    writes = [(p, a) for p, a in opened if a & 0x40000000 or a & 0x80000000]
    say("")
    say(f"[{'OK' if not writes else 'NG'}] handles opened by SMART: {len(opened)}, with data access: {len(writes)}")
    for p, a in writes:
        say(f"    {p} access=0x{a:08X}")
    mark("writing report")
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    base = os.path.join(ROOT, "logs", f"smart_admin_check_{time.strftime('%Y%m%d_%H%M%S')}")
    with open(base + ".txt", "w", encoding="utf-8-sig") as f:
        f.write("\n".join(LINES) + "\n")
    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)
    say(f"report: {base}.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
