import hashlib
import json
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_logical import run_job  # noqa: E402

slow = pytest.mark.skipif(os.environ.get("SIMAGER_SLOW") != "1", reason="SIMAGER_SLOW=1 のときだけ実行")
CHUNK = 8 << 20


@slow
def test_100k_small_files(tmp_path):
    src = tmp_path / "src100k"
    for d in range(100):
        os.makedirs(src / f"d{d:03d}")
    for i in range(100_000):
        n = 1 + i % 200
        (src / f"d{i % 100:03d}" / f"f{i:06d}.bin").write_bytes(hashlib.sha256(str(i).encode()).digest()[:1] * n)
    t0 = time.perf_counter()
    r, _ = run_job(src, tmp_path, auto_tune=True)
    dt = time.perf_counter() - t0
    print(f"SLOW 100k: {dt:.1f} s")
    assert r["status"] == "COMPLETE", (r["messages"], r.get("failures", [])[:5])
    assert r["summary"]["files"] == 100_000
    assert r["verification"]["status"] == "PASS", r["verification"]


@slow
def test_1gib_plus_file(tmp_path):
    src = tmp_path / "src1g"
    os.makedirs(src)
    size = (1 << 30) + 12345
    h = hashlib.sha256()
    left, i = size, 0
    with open(src / "big.bin", "wb") as f:
        while left:
            n = min(CHUNK, left)
            data = hashlib.shake_256(f"big{i}".encode()).digest(n)
            f.write(data)
            h.update(data)
            left -= n
            i += 1
    t0 = time.perf_counter()
    r, _ = run_job(src, tmp_path)
    dt = time.perf_counter() - t0
    print(f"SLOW 1GiB: {dt:.1f} s")
    assert r["status"] == "COMPLETE", (r["messages"], r.get("failures", [])[:5])
    assert r["verification"]["status"] == "PASS", r["verification"]
    man = json.loads((tmp_path / "dest" / "LOG01.manifest.json").read_bytes())
    ent = [e for e in man["entries"] if e["original_path"].endswith("big.bin")][0]
    assert ent["size"] == size and ent["hashes"]["sha256"] == h.hexdigest()
