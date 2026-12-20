"""AFF4 output verified with pyaff4 (reference implementation) and Python's zipfile."""
import hashlib
import os
import zipfile

import pytest

from simager.engine import reader
from simager.engine.formats.aff4 import Aff4Reader, Aff4Writer
from simager.engine.pipeline import Pipeline, PipelineConfig
from simager.verification.aff4_verify import read_pyaff4
from simager.verification.verify import _Hashes

META = {"case_number": "C-9", "evidence_number": "E-9", "examiner": "tester", "model": "M", "serial": "S",
        "description": "説明 \"quoted\"", "tool": "S-Imager test"}


def acquire(img, bases, **kw):
    src = reader.open_image_files([img["path"]])
    w = Aff4Writer(bases, src.size, meta=META, **kw)
    w.open()
    res = Pipeline(src, w, PipelineConfig(block_size=1 << 20, workers=4, buffer_mb=16,
                                          hashes=("md5", "sha1", "sha256"))).run()
    assert res.completed, res.message
    w.finalize(res.hashes, src.errors)
    files = w.commit()
    src.close()
    return res, files, w


def pyaff4_hashes(files):
    hs = _Hashes(["md5", "sha256"])
    reader_name, info = read_pyaff4(files, hs)
    return hs, info


@pytest.mark.parametrize("method", ["deflate", "snappy", "lz4", "none"])
def test_aff4_single_readable_by_pyaff4(image_file, tmp_path, method):
    img = image_file((20 << 20) + 512 * 3)          # partial last chunk
    res, files, w = acquire(img, [str(tmp_path / "ev")], compression=method, chunks_per_segment=64)
    assert files == [str(tmp_path / "ev.aff4")]
    z = zipfile.ZipFile(files[0])
    assert z.testzip() is None
    assert z.comment.decode() == w.vol_urns[0]
    assert z.namelist()[:2] == ["container.description", "version.txt"]
    hs, info = pyaff4_hashes(files)
    assert hs.size == img["size"]
    assert hs.hex()["md5"] == img["md5"] and hs.hex()["sha256"] == img["sha256"]
    assert info["stored_md5"] == img["md5"]
    r = Aff4Reader(files)
    assert hashlib.md5(b"".join(r.iter_media())).hexdigest() == img["md5"]


@pytest.mark.parametrize("n", [2, 3])
def test_aff4_distributed_volumes(image_file, tmp_path, n):
    img = image_file(40 << 20)
    bases = [str(tmp_path / f"dest{i}" / "ev") for i in range(n)]
    res, files, w = acquire(img, bases, compression="deflate", chunks_per_segment=128)
    assert len(files) == n and all(os.path.getsize(f) > 1 << 20 for f in files)
    # each volume holds a different share of the data
    assert len({w.stream_urns[i] for i in range(n)}) == n
    hs, info = pyaff4_hashes(files)
    assert hs.hex()["md5"] == img["md5"] and info["volumes"] == n
    r = Aff4Reader(files)
    assert hashlib.md5(b"".join(r.iter_media())).hexdigest() == img["md5"]
    # a single volume alone is not the full image
    with pytest.raises(Exception):
        h2 = _Hashes(["md5"])
        read_pyaff4(files[:1], h2)
        assert h2.hex()["md5"] == img["md5"]


def test_aff4_job_end_to_end(image_file, tmp_path):
    from simager.engine.job import Job
    img = image_file(6 << 20)
    spec = {"source": {"kind": "image", "image_paths": [img["path"]], "label": "t"},
            "output": {"format": "AFF4", "dest_dir": str(tmp_path / "d"), "base_name": "A1", "compression": "snappy",
                       "level": 1},
            "perf": {"block_size": 1 << 20, "queue_depth": 4, "workers": 4, "buffer_mb": 16},
            "hashes": ["md5", "sha256"], "verify": True, "case": {},
            "work_dir": str(tmp_path / "w"), "log_dir": str(tmp_path / "l")}
    r = Job(spec, lambda e: None).run()
    assert r["status"] == "COMPLETE" and r["verification"]["status"] == "PASS", r["messages"]
    assert r["verification"]["reader"].startswith("pyaff4")


def test_pyaff4_verify_releases_files(image_file, tmp_path):
    img = image_file(2 << 20)
    res, files, w = acquire(img, [str(tmp_path / "rel")], compression="deflate")
    pyaff4_hashes(files)
    for f in files:
        os.remove(f)          # would raise PermissionError if pyaff4 kept the handle open


def test_zip_time_of_a_clock_outside_the_dos_range():
    import time

    from simager.engine.formats.aff4 import ZipVolume
    for now in (86400.0 * 400, 86400.0):            # 1971 and 1970: before the first DOS date
        assert ZipVolume._dos_time(now) == (0, (1 << 5) | 1)
    tm, dt = ZipVolume._dos_time(time.mktime((2026, 12, 18, 13, 45, 30, 0, 0, -1)))
    assert dt == ((2026 - 1980) << 9) | (12 << 5) | 18 and tm == (13 << 11) | (45 << 5) | 15


def test_internal_reader_releases_files_when_it_cannot_read_them(image_file, tmp_path):
    from simager.verification import aff4_verify
    img = image_file(2 << 20)
    res, files, w = acquire(img, [str(tmp_path / "ok")])
    hs = _Hashes(["md5"])
    aff4_verify.read(files, hs, None, independent=False)
    assert hs.hex()["md5"] == res.hashes["md5"]
    bad = tmp_path / "bad.aff4"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("information.turtle", "<aff4://x> a aff4:Other .")
    other = tmp_path / "other.zip"
    with zipfile.ZipFile(other, "w") as z:
        z.writestr("readme.txt", "not an AFF4 volume")
    with pytest.raises(ValueError):
        Aff4Reader([str(bad)])
    with pytest.raises(ValueError):
        Aff4Reader(files + [str(other)])
    for f in files + [str(bad), str(other)]:
        os.remove(f)          # would raise PermissionError if a ZipFile stayed open
