"""The image must not change while it is verified or converted, and any change or size mismatch is a FAIL."""
import os
import threading

import pytest

from simager.convert import converter
from simager.engine.formats import raw as raw_fmt
from simager.verification import standalone
from simager.verification.verify import FAIL, INCOMPLETE, NOT_VERIFIED, PASS, verify


class NoHold:
    """Stand-in for HoldFiles so that a test can change the file while it is being read."""

    def __init__(self, files):
        self.files = files

    def open(self):
        return self

    def close(self):
        pass


def verify_job(img, tmp_path, expected=None):
    return standalone.run_verify_job({"files": [img["path"]], "format": "RAW",
                                      "expected": expected if expected is not None else {"sha256": img["sha256"]},
                                      "log_dir": str(tmp_path / "vlogs"), "hashes": ["md5", "sha256"]},
                                     lambda e: None, threading.Event())


def try_write(path):
    blocked = []
    for action in (lambda: open(path, "r+b").close(), lambda: os.rename(path, path + ".x"), lambda: os.remove(path)):
        try:
            action()
            blocked.append(False)
        except PermissionError:
            blocked.append(True)
    return blocked


def test_image_cannot_be_written_renamed_or_deleted_while_verifying(image_file, tmp_path, monkeypatch):
    img = image_file(2 << 20)
    seen = {}
    real = standalone.verify

    def during(*a, **kw):
        seen["blocked"] = try_write(img["path"])
        return real(*a, **kw)
    monkeypatch.setattr(standalone, "verify", during)
    r = verify_job(img, tmp_path)
    assert seen["blocked"] == [True, True, True]
    assert r["verification"]["status"] == PASS and r["unchanged"] is True
    open(img["path"], "r+b").close()  # released after verification


def test_change_during_verification_is_fail(image_file, tmp_path, monkeypatch):
    img = image_file(2 << 20)
    real = standalone.verify

    def during(*a, **kw):
        res = real(*a, **kw)
        st = os.stat(img["path"])
        os.utime(img["path"], ns=(st.st_atime_ns, st.st_mtime_ns + 10_000_000_000))
        return res
    monkeypatch.setattr(standalone.fi, "HoldFiles", NoHold)
    monkeypatch.setattr(standalone, "verify", during)
    r = verify_job(img, tmp_path)
    assert r["verification"]["status"] == FAIL
    assert r["unchanged"] is False
    assert any("検証中にイメージが変わった" in m for m in r["verification"]["messages"])
    txt = open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert "不合格" in txt


def test_image_open_for_writing_elsewhere_is_not_verified(image_file, tmp_path):
    img = image_file(2 << 20)
    with open(img["path"], "r+b"):
        r = verify_job(img, tmp_path)
    assert r["verification"]["status"] == INCOMPLETE
    assert any("固定できない" in m for m in r["verification"]["messages"])
    assert r["unchanged"] is None
    assert all(os.path.isfile(f) for f in r["log_files"])


def test_size_mismatch_without_reference_hash_is_fail(image_file):
    img = image_file(2 << 20)
    v = verify("RAW", [img["path"]], {}, img["size"] + 512, ("md5", "sha256"))
    assert v["status"] == FAIL
    assert v["comparisons"][0]["match"] is False
    v = verify("RAW", [img["path"]], {}, img["size"], ("md5", "sha256"))
    assert v["status"] == NOT_VERIFIED


def test_acquisition_verification_holds_the_output(image_file, tmp_path, monkeypatch):
    from simager.engine.job import Job
    from simager.verification import verify as vmod
    img = image_file(2 << 20)
    seen = {}
    real = vmod._verify_held

    def during(fmt, files, *a):
        seen["blocked"] = try_write(files[0])
        return real(fmt, files, *a)
    monkeypatch.setattr(vmod, "_verify_held", during)
    spec = {"source": {"kind": "image", "image_paths": [img["path"]], "label": "t"},
            "output": {"format": "RAW", "dest_dir": str(tmp_path / "d"), "base_name": "V", "segment_size": 0},
            "perf": {"block_size": 1 << 20, "queue_depth": 4, "workers": 2, "buffer_mb": 16},
            "hashes": ["md5", "sha256"], "verify": True, "case": {},
            "work_dir": str(tmp_path / "w"), "log_dir": str(tmp_path / "l")}
    r = Job(spec, lambda e: None).run()
    assert seen["blocked"] == [True, True, True]
    assert r["verification"]["status"] == PASS


def test_logical_container_is_held_while_verifying(tmp_path, monkeypatch):
    from simager.verification import aff4l_verify
    path = str(tmp_path / "x.aff4")
    open(path, "wb").write(b"PK")
    seen = {}

    def own(p, *a):
        seen["blocked"] = try_write(p)
        return {"reader": "own", "status": "PASS"}
    monkeypatch.setattr(aff4l_verify, "verify_own", own)
    v = aff4l_verify.verify(path, [], ("sha256",), independent=False)
    assert seen["blocked"] == [True, True, True] and v["status"] == PASS
    with open(path, "r+b"):
        v = aff4l_verify.verify(path, [], ("sha256",), independent=False)
    assert v["status"] == INCOMPLETE


def convert_spec(img, tmp_path, fmt="RAW"):
    return {"mode": "convert", "input": img["path"],
            "output": {"format": fmt, "dest_dir": str(tmp_path / "dest"), "base_name": "out", "compression": "deflate",
                       "level": 1},
            "hashes": ["md5", "sha256"], "verify": True, "verify_workers": 1,
            "perf": {"block_size": 1 << 20, "workers": 2}, "work_dir": str(tmp_path / "work"),
            "log_dir": str(tmp_path / "logs"), "case": {}}


def test_conversion_input_is_held_while_converting(image_file, tmp_path, monkeypatch):
    img = image_file(2 << 20)
    seen = {}
    real = converter.stream_copy

    def during(*a, **kw):
        seen["blocked"] = try_write(img["path"])
        return real(*a, **kw)
    monkeypatch.setattr(converter, "stream_copy", during)
    r = converter.convert(convert_spec(img, tmp_path), lambda e: None, None)
    assert seen["blocked"] == [True, True, True]
    assert r["status"] == "COMPLETE" and r["verification_result"] == PASS
    assert r["input_unchanged"] is True


def test_input_changed_during_conversion_is_not_completed(image_file, tmp_path, monkeypatch):
    img = image_file(2 << 20)
    real = converter.stream_copy

    def during(*a, **kw):
        res = real(*a, **kw)
        st = os.stat(img["path"])
        os.utime(img["path"], ns=(st.st_atime_ns, st.st_mtime_ns + 10_000_000_000))
        return res
    monkeypatch.setattr(converter.fi, "HoldFiles", NoHold)
    monkeypatch.setattr(converter, "stream_copy", during)
    r = converter.convert(convert_spec(img, tmp_path), lambda e: None, None)
    assert r["status"] == "FAILED"
    assert r["input_unchanged"] is False
    assert not r.get("converted_image")
    dest = tmp_path / "dest"
    assert not dest.exists() or not [p for p in os.listdir(dest) if not p.endswith(".partial")]
    assert any("出力を完成させません" in m for m in r["messages"])


def test_conversion_refused_when_input_is_open_for_writing(image_file, tmp_path):
    img = image_file(2 << 20)
    with open(img["path"], "r+b"):
        r = converter.convert(convert_spec(img, tmp_path), lambda e: None, None)
    assert r["status"] == "BLOCKED"
    assert any("固定できません" in m for m in r["messages"])
    assert not (tmp_path / "dest").exists() or not os.listdir(tmp_path / "dest")


def test_every_raw_segment_is_flushed_to_disk(tmp_path, monkeypatch):
    synced = []
    real = os.fsync
    monkeypatch.setattr(raw_fmt.os, "fsync", lambda fd: (synced.append(fd), real(fd)))

    class Block:
        def __init__(self, data):
            self.data = data
    w = raw_fmt.RawWriter(str(tmp_path / "seg"), segment_size=1 << 20)
    w.open()
    for _ in range(7):
        w.write(Block(os.urandom(512 << 10)), None)
    w.finalize({}, [])
    files = w.commit()
    assert len(files) == 4
    assert len(synced) == 4
