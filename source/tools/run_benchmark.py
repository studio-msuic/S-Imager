"""Command-line benchmark on a RAW image file (same code path as the GUI benchmark tab).

usage: python tools/run_benchmark.py <image.raw> <dest_dir> <log_dir> [limit_MiB] [workers,..]
Creates a mixed-content test image first when <image.raw> does not exist.
"""
import json
import os
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests"))

from simager.benchmark.bench import run_benchmark  # noqa: E402


def main():
    img, dest, logs = sys.argv[1:4]
    limit = int(sys.argv[4]) << 20 if len(sys.argv) > 4 else 0
    workers = [int(x) for x in sys.argv[5].split(",")] if len(sys.argv) > 5 else [1, 4, 8]
    if not os.path.exists(img):
        from conftest import make_test_image
        make_test_image(img, 1 << 30, seed=7)
    spec = {"source": {"kind": "image", "image_paths": [img], "label": os.path.basename(img)},
            "output": {"format": "RAW", "dest_dir": dest, "base_name": "bench"},
            "perf": {"block_size": 4 << 20, "queue_depth": 8, "buffer_mb": 512},
            "hashes": ["md5", "sha256"], "work_dir": os.path.join(logs, "work"), "log_dir": logs,
            "limit_bytes": limit, "workers_list": workers}
    os.makedirs(dest, exist_ok=True)

    def emit(ev):
        if ev["type"] == "bench_row":
            r = ev["row"]
            print(f"{r['format']:<5} {r['compression']:<8} L{r.get('level')} w={r.get('workers')}: "
                  f"{r.get('seconds')} s  {r.get('MBps')} MB/s  cpu={r.get('cpu_cores')}  ratio={r.get('ratio')}  "
                  f"{r.get('status', r.get('error'))}", flush=True)
        elif ev["type"] == "bench_env":
            print(json.dumps(ev["env"], ensure_ascii=False))
        elif ev["type"] == "bench_done":
            print("done:", ev.get("file"), ev.get("error", ""), "MD5 一致:", (ev.get("result") or {}).get("consistent_md5"))

    run_benchmark(spec, emit, threading.Event())


if __name__ == "__main__":
    main()
