"""Point 2: a SHA-256 stored inside the image must be verified, not skipped.

The AFF4 writer stores the acquisition hashes (``aff4:hash``) inside the image.
Verification used to compare only the stored MD5 / SHA-1, so a corrupted image
whose stored SHA-256 no longer matched the data could still be reported PASS.
These tests pin the behaviour for both the independent (pyaff4) reader and the
internal reader.
"""
import pytest

from simager.engine.job import Job
from simager.verification import aff4_verify, verify as verify_mod
from simager.verification.verify import FAIL, NOT_VERIFIED, PASS, verify

pyaff4 = pytest.importorskip("pyaff4")


def acquire(tmp_path, img, hashes, fmt="AFF4", comp="deflate"):
    spec = {"source": {"kind": "image", "image_paths": [img["path"]], "label": "t"},
            "output": {"format": fmt, "dest_dir": str(tmp_path / "d"), "base_name": "V", "compression": comp,
                       "level": 1, "segment_size": 0},
            "perf": {"block_size": 1 << 20, "queue_depth": 4, "workers": 2, "buffer_mb": 16},
            "hashes": list(hashes), "verify": False, "case": {},
            "work_dir": str(tmp_path / "w"), "log_dir": str(tmp_path / "l")}
    r = Job(spec, lambda e: None).run()
    assert r["status"] in ("COMPLETE", "COMPLETE_WITH_ERRORS"), r
    return r


def _sha_cmp(v):
    return [c for c in v["comparisons"] if c["item"] == "SHA256" and c["reference"] == "イメージ内格納値"]


@pytest.mark.parametrize("independent", [True, False])
def test_stored_sha256_only_passes(image_file, tmp_path, independent):
    """No external reference, only a stored SHA-256 that matches -> PASS (both readers)."""
    img = image_file(3 << 20, seed=11)
    r = acquire(tmp_path, img, hashes=["sha256"])
    v = verify("AFF4", r["output_files"], expected={}, expected_size=None,
               hash_names=("md5", "sha256"), independent=independent, workers=1)
    assert v["status"] == PASS, v
    assert _sha_cmp(v) and _sha_cmp(v)[0]["match"] is True


@pytest.mark.parametrize("independent", [True, False])
def test_stored_sha256_mismatch_is_fail(image_file, tmp_path, independent, monkeypatch):
    """A stored SHA-256 that does not match the restored data -> FAIL (both readers)."""
    img = image_file(3 << 20, seed=12)
    r = acquire(tmp_path, img, hashes=["sha256"])

    real = aff4_verify.read

    def wrong(files, hs, progress, indep):
        reader, info = real(files, hs, progress, indep)
        info = dict(info, stored_hashes=dict(info.get("stored_hashes") or {}, sha256="f" * 64),
                    stored_sha256="f" * 64)
        return reader, info
    monkeypatch.setattr(aff4_verify, "read", wrong)
    monkeypatch.setattr(verify_mod, "_read_aff4",
                        lambda files, hs, prog, indep, workers: wrong(files, hs, prog, indep))

    v = verify("AFF4", r["output_files"], expected={}, expected_size=None,
               hash_names=("md5", "sha256"), independent=independent, workers=1)
    assert v["status"] == FAIL, v
    assert any("SHA256" in m for m in v["messages"]), v["messages"]


def test_md5_match_but_stored_sha256_mismatch_is_fail(image_file, tmp_path, monkeypatch):
    """A matching MD5 must not mask a mismatching stored SHA-256."""
    img = image_file(3 << 20, seed=13)
    r = acquire(tmp_path, img, hashes=["md5", "sha256"])
    real = aff4_verify.read

    def wrong(files, hs, progress, indep):
        reader, info = real(files, hs, progress, indep)
        # keep stored MD5 (matches), corrupt only the stored SHA-256
        info = dict(info, stored_hashes=dict(info.get("stored_hashes") or {}, sha256="a" * 64),
                    stored_sha256="a" * 64)
        return reader, info
    monkeypatch.setattr(verify_mod, "_read_aff4",
                        lambda files, hs, prog, indep, workers: wrong(files, hs, prog, indep))

    v = verify("AFF4", r["output_files"], expected={}, expected_size=None,
               hash_names=("md5", "sha256"), independent=False, workers=1)
    md5_cmp = [c for c in v["comparisons"] if c["item"] == "MD5" and c["reference"] == "イメージ内格納値"]
    assert md5_cmp and md5_cmp[0]["match"] is True
    assert _sha_cmp(v) and _sha_cmp(v)[0]["match"] is False
    assert v["status"] == FAIL, v


def test_no_reference_is_not_verified(image_file, tmp_path, monkeypatch):
    """No external reference and no stored hash at all -> NOT_VERIFIED (never PASS)."""
    img = image_file(2 << 20, seed=14)
    r = acquire(tmp_path, img, hashes=["sha256"])

    def stripped(files, hs, prog, indep, workers):
        reader, info = aff4_verify.read(files, hs, prog, indep)
        return reader, dict(info, stored_hashes={}, stored_md5="", stored_sha1="", stored_sha256="")
    monkeypatch.setattr(verify_mod, "_read_aff4", stripped)

    v = verify("AFF4", r["output_files"], expected={}, expected_size=None,
               hash_names=("md5", "sha256"), independent=False, workers=1)
    assert v["status"] == NOT_VERIFIED, v


def test_acquisition_reference_still_compared(image_file, tmp_path):
    """The acquisition-time reference hashes must still be honoured."""
    img = image_file(2 << 20, seed=15)
    r = acquire(tmp_path, img, hashes=["md5", "sha256"])
    v = verify("AFF4", r["output_files"], expected=r["acquisition_hashes"], expected_size=img["size"],
               hash_names=("md5", "sha256"), independent=False, workers=1)
    assert v["status"] == PASS, v
    # a wrong acquisition SHA-256 must now fail too
    bad = dict(r["acquisition_hashes"], sha256="0" * 64)
    v2 = verify("AFF4", r["output_files"], expected=bad, expected_size=img["size"],
                hash_names=("md5", "sha256"), independent=False, workers=1)
    assert v2["status"] == FAIL, v2
