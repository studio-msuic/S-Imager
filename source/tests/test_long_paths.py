"""Paths over 260 characters (Japanese, spaces) and UNC paths for output, logs and verification.

Windows keeps the 260-character limit unless the registry allows long paths, so every
file operation has to use the extended-length form; the paths shown to the user and
written to the logs stay in the normal form.
"""
import hashlib
import os
import random
import threading

import pytest

from conftest import unc_forms
from simager.convert.converter import convert
from simager.engine.job import Job
from simager.rescue.job import RescueJob
from simager.verification import standalone
from simager.winapi.fileinfo import long_path as L


def make_image(path, size=4 << 20, seed=5):
    rnd = random.Random(seed)
    data = rnd.randbytes(size // 2) + bytes(size // 4) + b"evidence " * (size // 36) + bytes(size // 4 - 9 * (size // 36))
    with open(L(path), "wb") as f:
        f.write(data)
    return {"path": path, "size": len(data), "md5": hashlib.md5(data).hexdigest(),
            "sha256": hashlib.sha256(data).hexdigest()}


def exists(p):
    return os.path.isfile(L(p))


def job_spec(img, root, fmt, **out):
    o = {"format": fmt, "dest_dir": os.path.join(root, "dest"), "base_name": "証拠 01", "segment_size": 0,
         "compression": "deflate", "level": 1}
    o.update(out)
    return {"source": {"kind": "image", "mode": "image", "image_paths": [img["path"]], "label": "src.raw"},
            "output": o, "perf": {"block_size": 1 << 20, "queue_depth": 4, "workers": 2, "buffer_mb": 16},
            "hashes": ["md5", "sha256"], "verify": True, "case": {"case_number": "長いパス"},
            "work_dir": os.path.join(root, "work"), "log_dir": os.path.join(root, "logs")}


def assert_plain(paths):
    for p in paths:
        assert not p.startswith("\\\\?\\"), p
        assert exists(p), p


@pytest.mark.parametrize("fmt,out", [("RAW", {"segment_size": 1 << 20}), ("E01", {}), ("AFF4", {})])
def test_acquisition_to_long_path(long_dir, fmt, out):
    img = make_image(os.path.join(long_dir, "取得元 イメージ.raw"))
    r = Job(job_spec(img, long_dir, fmt, **out), lambda e: None).run()
    assert r["status"] == "COMPLETE", r["messages"]
    assert r["verification"]["status"] == "PASS", r["verification"]
    assert r["acquisition_hashes"]["sha256"] == img["sha256"]
    assert_plain(r["output_files"] + r["log_files"])
    if fmt == "RAW":
        assert len(r["output_files"]) == 4


@pytest.mark.parametrize("fmt", ["RAW", "E01", "AFF4"])
def test_conversion_between_long_paths(long_dir, fmt):
    img = make_image(os.path.join(long_dir, "変換元.raw"))
    spec = {"mode": "convert", "input": img["path"],
            "output": {"format": fmt, "dest_dir": os.path.join(long_dir, "変換先"), "base_name": "派生 01",
                       "compression": "deflate", "level": 1},
            "hashes": ["md5", "sha256"], "verify": True, "verify_workers": 1,
            "perf": {"block_size": 1 << 20, "workers": 2}, "work_dir": os.path.join(long_dir, "work"),
            "log_dir": os.path.join(long_dir, "logs"), "case": {}}
    r = convert(spec, lambda e: None, None)
    assert r["status"] == "COMPLETE", r["messages"]
    assert r["verification_result"] == "PASS", r["verification"]
    assert r["input_unchanged"] is True
    assert_plain(r["converted_image"] + r["log_files"])


def test_rescue_to_long_path(long_dir):
    img = make_image(os.path.join(long_dir, "障害媒体.raw"), 2 << 20)
    spec = job_spec(img, long_dir, "RAW")
    spec.update(mode="rescue", rescue={"block_size": 64 << 10, "retries": 1, "reverse": True})
    r = RescueJob(spec, lambda e: None).run()
    assert r["status"] == "COMPLETE", r["messages"]
    assert r["verification"]["status"] == "PASS", r["verification"]
    assert_plain(r["output_files"] + r["log_files"])


@pytest.fixture(scope="module")
def images(tmp_path_factory):
    """RAW (split), E01 and AFF4 images of the same data, stored under a long path."""
    from conftest import LONG_PART
    root = os.path.join(str(tmp_path_factory.mktemp("lp")), *[LONG_PART] * 4)
    os.makedirs(L(root))
    img = make_image(os.path.join(root, "元.raw"))
    out = {}
    for fmt, extra in (("RAW", {"segment_size": 1 << 20}), ("E01", {}), ("AFF4", {})):
        r = Job(job_spec(img, os.path.join(root, fmt), fmt, **extra), lambda e: None).run()
        assert r["status"] == "COMPLETE", r["messages"]
        out[fmt] = r["output_files"]
    return root, img, out


@pytest.mark.parametrize("fmt", ["RAW", "E01", "AFF4"])
@pytest.mark.parametrize("form", ["local", "unc_backslash", "unc_slash"])
def test_standalone_verification_long_and_unc(images, fmt, form):
    root, img, out = images
    files = out[fmt]
    if form != "local":
        files = [unc_forms(p)[0 if form == "unc_backslash" else 1] for p in files]
        if not exists(files[0]):
            pytest.skip("\\\\localhost\\C$ is not reachable on this PC")
    r = standalone.run_verify_job({"files": files, "format": fmt, "expected": {"sha256": img["sha256"]},
                                   "log_dir": os.path.join(root, "検証ログ " + form), "hashes": ["md5", "sha256"]},
                                  lambda e: None, threading.Event())
    assert r["verification"]["status"] == "PASS", r["verification"]
    assert r["unchanged"] is True
    assert_plain(r["log_files"])


def test_detect_finds_all_segments_under_long_path(images):
    _root, _img, out = images
    fmt, files = standalone.detect(out["RAW"][0])
    assert fmt == "RAW" and files == out["RAW"]
