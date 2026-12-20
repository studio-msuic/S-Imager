"""Drive the built S-Imager.exe in --engine mode with a Python-free environment.

usage: python tools/test_frozen_engine.py <dist\\S-Imager\\S-Imager.exe> <work_dir>
"""
import hashlib
import json
import os
import subprocess
import sys


def run(exe, spec, env):
    p = subprocess.Popen([exe, "--engine"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env,
                         cwd=os.path.dirname(exe))
    p.stdin.write((json.dumps(spec) + "\n").encode("utf-8"))
    p.stdin.flush()
    res = None
    for line in p.stdout:
        ev = json.loads(line.decode("utf-8"))
        if ev["type"] == "result":
            res = ev["result"]
            break
    p.stdin.close()
    p.wait(120)
    return res


def main():
    exe, work = sys.argv[1], sys.argv[2]
    import ctypes
    if not ctypes.windll.shell32.IsUserAnAdmin():
        print("S-Imager.exe は管理者権限を要求するマニフェストを持つため、この試験は管理者として実行してください")
        return 2
    os.makedirs(work, exist_ok=True)
    img = os.path.join(work, "src.raw")
    data = (os.urandom(3 << 20) + bytes(3 << 20) + b"evidence" * (1 << 18))
    with open(img, "wb") as f:
        f.write(data)
    md5 = hashlib.md5(data).hexdigest()
    sysroot = os.environ.get("SystemRoot", r"C:\Windows")
    env = {"SystemRoot": sysroot, "PATH": rf"{sysroot}\System32;{sysroot}", "TEMP": os.path.join(work, "tmp"),
           "TMP": os.path.join(work, "tmp"), "USERPROFILE": os.environ.get("USERPROFILE", ""),
           "COMPUTERNAME": os.environ.get("COMPUTERNAME", "")}
    os.makedirs(env["TEMP"], exist_ok=True)
    ok = True
    for fmt, comp in (("RAW", "none"), ("E01", "deflate"), ("AFF4", "deflate"), ("AFF4", "snappy"), ("AFF4", "lz4")):
        name = f"F_{fmt}_{comp}"
        spec = {"source": {"kind": "image", "image_paths": [img], "label": "src.raw"},
                "output": {"format": fmt, "dest_dir": os.path.join(work, "out"), "base_name": name,
                           "compression": comp, "level": 1, "segment_size": 0},
                "perf": {"block_size": 1 << 20, "queue_depth": 4, "workers": 4, "buffer_mb": 32},
                "hashes": ["md5", "sha256"], "verify": True, "verify_independent": True,
                "case": {"case_number": "FROZEN"}, "work_dir": os.path.join(work, "w"), "log_dir": os.path.join(work, "logs")}
        r = run(exe, spec, env)
        v = (r or {}).get("verification", {})
        good = r and r["status"] == "COMPLETE" and v.get("status") == "PASS" and r["acquisition_hashes"]["md5"] == md5
        ok &= bool(good)
        print(f"{fmt:<5} {comp:<8} status={r and r['status']} verify={v.get('status')} reader={v.get('reader')} "
              f"md5_ok={r and r['acquisition_hashes'].get('md5') == md5}", r and r.get("messages")[-2:] if not good else "")
    print("ALL OK" if ok else "FAILURES")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
