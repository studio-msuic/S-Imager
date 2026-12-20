"""E01 output verified with libewf (pyewf), an implementation independent of our writer."""
import glob
import hashlib
import os

import pytest

pyewf = pytest.importorskip("pyewf")

from simager.engine import reader
from simager.engine.formats.ewf import EwfWriter, segment_extension
from simager.engine.pipeline import Pipeline, PipelineConfig

META = {"case_number": "CASE-001", "evidence_number": "EV-01", "description": "テスト媒体",
        "examiner": "Examiner", "notes": "notes", "version": "S-Imager 0.1", "platform": "Windows 11",
        "model": "TESTMODEL", "serial": "SN123"}


def acquire_ewf(img, out_base, **kw):
    src = reader.open_image_files([img["path"]])
    w = EwfWriter(out_base, src.size, meta=META, **kw)
    w.open()
    res = Pipeline(src, w, PipelineConfig(block_size=1 << 20, workers=4, buffer_mb=16,
                                          hashes=("md5", "sha1", "sha256"))).run()
    assert res.completed, res.message
    w.finalize(res.hashes, src.errors)
    files = w.commit()
    src.close()
    return res, files


def read_with_libewf(first):
    h = pyewf.handle()
    h.open(pyewf.glob(first))
    md5 = hashlib.md5()
    remaining = h.get_media_size()
    while remaining:
        b = h.read(min(remaining, 1 << 20))
        md5.update(b)
        remaining -= len(b)
    info = {"size": h.get_media_size(), "md5": md5.hexdigest(), "stored_md5": h.get_hash_value("MD5"),
            "stored_sha1": h.get_hash_value("SHA1"), "case": h.get_header_value("case_number"),
            "desc": h.get_header_value("description"), "model": h.get_header_value("model"),
            "bps": h.get_bytes_per_sector(), "compression": h.get_compression_method()}
    h.close()
    return info


def test_segment_names():
    assert [segment_extension(n) for n in (1, 2, 99, 100, 101, 126, 776)] == \
        ["E01", "E02", "E99", "EAA", "EAB", "EBA", "FAA"]


@pytest.mark.parametrize("compression,level", [("deflate", 1), ("deflate", 6), ("none", 0)])
def test_e01_readable_by_libewf(image_file, tmp_path, compression, level):
    img = image_file(24 << 20)
    res, files = acquire_ewf(img, str(tmp_path / "ev"), compression=compression, level=level)
    assert res.hashes["md5"] == img["md5"]
    info = read_with_libewf(files[0])
    assert info["size"] == img["size"]
    assert info["md5"] == img["md5"]
    assert info["stored_md5"] == img["md5"]
    assert info["stored_sha1"] == res.hashes["sha1"]
    assert info["case"] == "CASE-001" and info["model"] == "TESTMODEL"
    assert info["desc"] == "テスト媒体"


def test_e01_multi_segment_and_odd_size(image_file, tmp_path):
    img = image_file((30 << 20) + 512 * 13)
    res, files = acquire_ewf(img, str(tmp_path / "ev"), compression="none", segment_size=5 << 20)
    assert len(files) >= 6 and files[1].endswith(".E02")
    for f in files[:-1]:
        assert os.path.getsize(f) <= 5 << 20
    info = read_with_libewf(files[0])
    assert info["md5"] == img["md5"] and info["size"] == img["size"]


def test_e01_many_tables_per_segment(image_file, tmp_path):
    # > 16375 chunks forces several sectors/table sections in one segment
    img = image_file(40 << 20)
    res, files = acquire_ewf(img, str(tmp_path / "ev"), compression="deflate", level=1, chunk_size=2048,
                             segment_size=1 << 30)
    assert len(files) == 1
    data = open(files[0], "rb").read()
    assert data.count(b"table2") >= 2
    assert read_with_libewf(files[0])["md5"] == img["md5"]


def test_e01_4096_sector(image_file, tmp_path):
    img = image_file(16 << 20)
    res, files = acquire_ewf(img, str(tmp_path / "ev"), bytes_per_sector=4096, compression="deflate", level=1)
    info = read_with_libewf(files[0])
    assert info["bps"] == 4096 and info["md5"] == img["md5"]


def test_e01_rejects_non_sector_multiple(tmp_path):
    with pytest.raises(ValueError):
        EwfWriter(str(tmp_path / "x"), 1000)


def test_runs_of_encrypted_data_skip_compression_and_read_back_the_same(tmp_path):
    from types import SimpleNamespace

    from simager.engine.formats import ewf
    rnd = os.urandom
    text = (b"S-Imager compressible text " * 1300)[:32768]
    chunks = [text, rnd(32768), rnd(32768), rnd(28672) + text[:4096], text, rnd(32768)]
    assert not ewf.looks_incompressible(text) and ewf.looks_incompressible(rnd(32768))
    assert not ewf.looks_incompressible(rnd(8192))                      # too short to judge: compress as before
    tried = []
    real = ewf.zlib.compress

    def counting(data, level=-1):
        if len(data) == 32768:
            tried.append(1)
        return real(data, level)
    import pytest as _pt
    mp = _pt.MonkeyPatch()
    mp.setattr(ewf.zlib, "compress", counting)
    try:
        w = EwfWriter(str(tmp_path / "x"), len(chunks) * 32768, compression="deflate", level=1)
        blob, sizes = w.prepare(SimpleNamespace(data=b"".join(chunks)))
        w.skip_dense = False
        tried_all = len(tried)
        blob2, sizes2 = w.prepare(SimpleNamespace(data=b"".join(chunks)))
    finally:
        mp.undo()
    assert tried_all == 4 and len(tried) - tried_all == 6                # chunks 3 and 6 were not compressed in full
    assert [c for _, c in sizes] == [True, False, False, False, True, False]
    assert [c for _, c in sizes2] == [True, False, False, True, True, False]     # 4: a little text at its end
    assert len(blob) - len(blob2) < 4096
    pos, out = 0, []
    for n, compressed in sizes:
        part = blob[pos:pos + n]
        out.append(ewf.zlib.decompress(part) if compressed else part[:-4])
        pos += n
    assert out == chunks
    pos, out = 0, []
    for n, compressed in sizes2:
        part = blob2[pos:pos + n]
        out.append(ewf.zlib.decompress(part) if compressed else part[:-4])
        pos += n
    assert out == chunks


def test_e01_of_random_data_is_read_back_by_libewf(tmp_path):
    p = tmp_path / "enc.raw"
    data = os.urandom(6 << 20)
    p.write_bytes(data)
    img = {"path": str(p), "size": len(data), "md5": hashlib.md5(data).hexdigest()}
    res, files = acquire_ewf(img, str(tmp_path / "enc"), compression="deflate", level=6)
    info = read_with_libewf(files[0])
    assert info["md5"] == img["md5"] == res.hashes["md5"] and info["size"] == len(data)
