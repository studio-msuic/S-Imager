"""Verification must report FAIL (never PASS) for a damaged or mismatching image."""
import os

import pytest

from simager.engine.job import Job
from simager.verification.verify import FAIL, INCOMPLETE, PASS, verify


def acquire(tmp_path, img, fmt, comp="deflate"):
    spec = {"source": {"kind": "image", "image_paths": [img["path"]], "label": "t"},
            "output": {"format": fmt, "dest_dir": str(tmp_path / "d"), "base_name": "V", "compression": comp,
                       "level": 1, "segment_size": 0},
            "perf": {"block_size": 1 << 20, "queue_depth": 4, "workers": 2, "buffer_mb": 16},
            "hashes": ["md5", "sha256"], "verify": True, "case": {},
            "work_dir": str(tmp_path / "w"), "log_dir": str(tmp_path / "l")}
    r = Job(spec, lambda e: None).run()
    assert r["verification"]["status"] == PASS
    return r


def flip(path, offset):
    with open(path, "r+b") as f:
        f.seek(offset)
        b = f.read(1)
        f.seek(offset)
        f.write(bytes([b[0] ^ 0xFF]))


@pytest.mark.parametrize("fmt,comp", [("RAW", "none"), ("E01", "deflate"), ("E01", "none"), ("AFF4", "deflate"),
                                      ("AFF4", "none")])
def test_single_byte_damage_is_fail(image_file, tmp_path, fmt, comp):
    img = image_file(4 << 20, seed=3)
    r = acquire(tmp_path, img, fmt, comp)
    files = r["output_files"]
    flip(files[0], os.path.getsize(files[0]) // 2)
    v = verify(fmt, files, r["acquisition_hashes"], img["size"], ("md5", "sha256"))
    assert v["status"] == FAIL, v


def test_hash_mismatch_is_fail(image_file, tmp_path):
    img = image_file(2 << 20)
    r = acquire(tmp_path, img, "E01")
    wrong = dict(r["acquisition_hashes"], md5="0" * 32)
    v = verify("E01", r["output_files"], wrong, img["size"])
    assert v["status"] == FAIL and any("MD5" in m for m in v["messages"])


def test_missing_segment_is_incomplete(image_file, tmp_path):
    img = image_file(2 << 20)
    r = acquire(tmp_path, img, "RAW")
    os.remove(r["output_files"][0])
    v = verify("RAW", r["output_files"], r["acquisition_hashes"], img["size"])
    assert v["status"] == INCOMPLETE
