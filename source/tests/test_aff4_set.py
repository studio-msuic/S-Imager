"""AFF4: the image the user chose is the one read, by every reader and every entry point."""
import hashlib
import os
import random
import shutil
import types
import zipfile

import pytest

from simager.convert.inputs import InputError, open_input
from simager.engine.formats import aff4_set
from simager.engine.formats.aff4 import Aff4Reader, Aff4Writer, member_name
from simager.verification import aff4_verify, standalone
from simager.verification.verify import PASS, FAIL, _Hashes, verify


def data_of(n, seed):
    return random.Random(seed).randbytes(n)


def write_aff4(bases, data, tool="S-Imager test", chunk=4096, cps=4):
    w = Aff4Writer(bases, len(data), 512, chunk_size=chunk, chunks_per_segment=cps, meta={"tool": tool})
    w.open()
    blk = types.SimpleNamespace(data=data, offset=0)
    w.write(blk, w.prepare(blk))
    w.finalize({"md5": hashlib.md5(data).hexdigest(), "sha256": hashlib.sha256(data).hexdigest()}, [])
    return w.commit(), w


def rewrite(src, dst, change=None, drop=()):
    with zipfile.ZipFile(src) as z, zipfile.ZipFile(dst, "w", zipfile.ZIP_STORED, allowZip64=True) as o:
        o.comment = z.comment
        for i in z.infolist():
            if i.filename in drop:
                continue
            b = z.read(i.filename)
            if change and i.filename in change:
                b = change[i.filename](b)
            o.writestr(i.filename, b)


def read_all(files, independent):
    hs = _Hashes(["sha256"])
    aff4_verify.read(files, hs, None, independent)
    return hs.hex()["sha256"], hs.size


def sha(b):
    return hashlib.sha256(b).hexdigest()


@pytest.fixture
def two_cases(tmp_path):
    a, b = data_of(512 * 40, 1), data_of(512 * 72, 2)
    fa, _ = write_aff4([str(tmp_path / "Case_1")], a)
    fb, _ = write_aff4([str(tmp_path / "Case_2")], b)
    os.replace(fa[0], tmp_path / "Case_1.aff4") if fa[0] != str(tmp_path / "Case_1.aff4") else None
    return tmp_path, a, b


def test_independent_case_files_are_never_mixed(two_cases):
    d, a, b = two_cases
    for pick, want in (("Case_2.aff4", b), ("Case_1.aff4", a)):
        fmt, files, notes = standalone.detect_with_notes(str(d / pick))
        assert fmt == "AFF4" and [os.path.basename(f) for f in files] == [pick]
        for independent in (True, False):
            assert read_all(files, independent) == (sha(want), len(want))
        with open_input(str(d / pick)) as inp:
            assert inp.reader_used == "pyaff4" and inp.size == len(want)
            assert inp.read(0, inp.size) == want
            assert inp.stored_hashes["sha256"] == sha(want)
        r = verify("AFF4", files, {}, None, ("sha256",), independent=True, workers=1)
        assert r["status"] == PASS and r["restored_hashes"]["sha256"] == sha(want)
        assert r["reader_info"]["image_urn"] == aff4_set.resolve(str(d / pick)).image_urn


def test_names_with_big_or_odd_numbers_are_matched_by_contents(tmp_path):
    import time
    a, b, c = data_of(512 * 8, 4), data_of(512 * 9, 5), data_of(512 * 10, 6)
    write_aff4([str(tmp_path / "Case_1")], a)
    write_aff4([str(tmp_path / "Case_20261219103000")], b)
    write_aff4([str(tmp_path / "Case_0")], c)
    t = time.time()
    for name, want in (("Case_20261219103000.aff4", b), ("Case_1.aff4", a), ("Case_0.aff4", c)):
        fmt, files, _n = standalone.detect_with_notes(str(tmp_path / name))
        assert [os.path.basename(f) for f in files] == [name]
        assert read_all(files, False) == (sha(want), len(want))
    assert time.time() - t < 30


def test_two_different_images_together_are_refused(two_cases):
    d, a, b = two_cases
    files = [str(d / "Case_1.aff4"), str(d / "Case_2.aff4")]
    for fl in (files, files[::-1]):
        with pytest.raises(aff4_set.Aff4SetError, match="2 個のイメージ"):
            aff4_set.inspect(fl)
        with pytest.raises(aff4_set.Aff4SetError):
            Aff4Reader(fl)
        r = verify("AFF4", fl, {}, None, ("sha256",), independent=True, workers=1)
        assert r["status"] == FAIL


def test_case_2_log_against_case_1_is_fail(two_cases):
    d, a, b = two_cases
    r = verify("AFF4", [str(d / "Case_1.aff4")], {"sha256": sha(b)}, len(b), ("sha256",), independent=True, workers=1)
    assert r["status"] == FAIL


def test_parallel_workers_read_the_chosen_image(two_cases):
    d, a, b = two_cases
    files = standalone.detect_with_notes(str(d / "Case_2.aff4"))[1]
    hs = _Hashes(["sha256"])
    name, info = aff4_verify.read_pyaff4_parallel(files, hs, None, 2)
    assert hs.hex()["sha256"] == sha(b) and info["image_urn"] == aff4_set.inspect(files).image_urn


@pytest.fixture
def striped(tmp_path):
    data = data_of(512 * 300, 3)
    bases = [str(tmp_path / "A" / "Ev"), str(tmp_path / "B" / "Ev"), str(tmp_path / "C" / "Ev")]
    files, w = write_aff4(bases, data, cps=2)
    return tmp_path, data, files, w


def test_striped_volumes_in_other_folders_are_not_zero_filled(striped):
    d, data, files, w = striped
    with pytest.raises(aff4_set.MissingVolumes, match="2 個足りません") as e:
        standalone.detect_with_notes(files[0])
    assert e.value.missing == set(w.vol_urns[1:])
    with pytest.raises(InputError, match="足りません"):
        open_input(files[0])
    with pytest.raises(aff4_set.MissingVolumes):
        aff4_set.inspect(files[:2])
    with pytest.raises(aff4_set.MissingVolumes):
        aff4_verify.read(files[:1], _Hashes(["md5"]), None, True)


def test_striped_volumes_added_by_file_or_folder(striped):
    d, data, files, w = striped
    for extra in ([files[1], files[2]], [str(d / "B"), str(d / "C")]):
        fmt, got, notes = standalone.detect_with_notes(files[1], extra=[e for e in extra if e != files[1]] + [str(d / "A")])
        assert sorted(got) == sorted(files) and "3 個のボリューム" in notes[0]
    for order in (files, files[::-1], [files[1], files[2], files[0]]):
        s = aff4_set.inspect(order)
        assert s.files == sorted(files) and s.size == len(data)
        for independent in (True, False):
            assert read_all(order, independent) == (sha(data), len(data))
    with open_input(files[2], extra=[str(d / "A"), str(d / "B")]) as inp:
        assert inp.read(0, inp.size) == data


def test_pyaff4_strict_read_raises_instead_of_zeros(striped):
    d, data, files, w = striped
    s = aff4_set.inspect(files)
    st, m, *_ = aff4_verify._open_map(files[:1], s.image_urn, s.size)
    try:
        with pytest.raises(IOError):
            aff4_verify.read_exact(m, 0, s.size)
    finally:
        st.close()


class FakeMap:
    def __init__(self, chunks):
        self.chunks, self.pos = list(chunks), 0

    def SeekRead(self, off, whence=0):
        self.pos = off

    def Read(self, n):
        b = self.chunks.pop(0) if self.chunks else b""
        self.pos += len(b)
        return b

    def TellRead(self):
        return self.pos


def test_read_exact_rejects_too_much_too_little_and_bad_position():
    with pytest.raises(IOError, match="要求より多い"):
        aff4_verify.read_exact(FakeMap([bytes(5120)]), 0, 4096)
    with pytest.raises(IOError, match="予期しない終端"):
        aff4_verify.read_exact(FakeMap([b""]), 0, 4096)
    assert aff4_verify.read_exact(FakeMap([b"a" * 2048, b"b" * 2048]), 0, 4096) == b"a" * 2048 + b"b" * 2048
    m = FakeMap([bytes(4096)])
    m.Read = lambda n: bytes(n)
    with pytest.raises(IOError, match="読み取り位置"):
        aff4_verify.read_exact(m, 0, 4096)


def test_last_partial_block_is_exact(tmp_path):
    data = data_of(512 * 9, 4)          # 4096 chunks: the last one is partial
    files, _ = write_aff4([str(tmp_path / "p")], data)
    for independent in (True, False):
        assert read_all(files, independent) == (sha(data), len(data))
    with open_input(files[0]) as inp:
        assert inp.read(4096, 512) == data[4096:]


def _turtle(files, fn):
    return {"information.turtle": lambda b: fn(b.decode("utf-8")).encode("utf-8")}


def test_map_larger_than_the_media_is_refused(tmp_path):
    data = data_of(512 * 16, 5)
    files, w = write_aff4([str(tmp_path / "m")], data)
    bad = str(tmp_path / "bad.aff4")
    rewrite(files[0], bad, _turtle(files, lambda t: t.replace(f'aff4:size "{len(data)}"', f'aff4:size "{len(data) - 512}"')))
    with pytest.raises(aff4_set.Aff4SetError, match="媒体サイズを超えて"):
        aff4_set.inspect([bad])


def test_gap_in_an_s_imager_map_is_missing_data(tmp_path):
    data = data_of(512 * 64, 6)
    bases = [str(tmp_path / "x" / "g"), str(tmp_path / "y" / "g")]
    files, w = write_aff4(bases, data, cps=2)
    out = []
    for i, f in enumerate(files):
        dst = str(tmp_path / f"g_{i + 1}.aff4")
        rewrite(f, dst, {member_name(w.map_urns[i], "map"): lambda b: b[28:]})
        out.append(dst)
    with pytest.raises(aff4_set.Aff4SetError, match="記録のない範囲"):
        aff4_set.inspect(out)


def test_gap_in_another_tools_map_reads_as_zero_with_a_note(tmp_path):
    data = data_of(512 * 64, 7)
    files, w = write_aff4([str(tmp_path / "o")], data, tool="Other")
    bad = str(tmp_path / "other.aff4")
    import struct
    mo, ln, to, tid = struct.unpack("<QQQI", zipfile.ZipFile(files[0]).read(member_name(w.map_urns[0], "map")))
    new = struct.pack("<QQQI", 0, 8192, 0, 0) + struct.pack("<QQQI", 16384, ln - 16384, 16384, 0)
    rewrite(files[0], bad, {member_name(w.map_urns[0], "map"): lambda b: new})
    s = aff4_set.inspect([bad])
    assert s.gap_bytes == 8192 and "ゼロとして読みます" in s.notes[0]
    want = data[:8192] + bytes(8192) + data[16384:]
    for independent in (True, False):
        assert read_all([bad], independent) == (sha(want), len(data))


def test_missing_bevy_and_short_index_are_refused(tmp_path):
    data = data_of(512 * 64, 8)
    files, w = write_aff4([str(tmp_path / "b")], data, cps=2)
    no_bevy = str(tmp_path / "nb.aff4")
    rewrite(files[0], no_bevy, drop=(member_name(w.stream_urns[0], "00000001"),))
    with pytest.raises(aff4_set.Aff4SetError, match="bevy"):
        aff4_set.inspect([no_bevy])
    short = str(tmp_path / "si.aff4")
    rewrite(files[0], short, {member_name(w.stream_urns[0], "00000001.index"): lambda b: b[:12]})
    with pytest.raises(aff4_set.Aff4SetError, match="索引の長さ"):
        aff4_set.inspect([short])


def test_volume_with_two_images_is_not_supported(tmp_path):
    data = data_of(512 * 8, 9)
    files, w = write_aff4([str(tmp_path / "two")], data)
    bad = str(tmp_path / "two_img.aff4")

    def add_image(t):
        block = next(b for b in t.split("\n\n") if "a aff4:ContiguousImage" in b)
        return t + "\n" + block.replace(w.image_urn, "aff4://00000000-0000-0000-0000-000000000001") + "\n"
    rewrite(files[0], bad, _turtle(files, add_image))
    with pytest.raises(aff4_set.Aff4SetError, match="複数のイメージ|2 個のイメージ"):
        standalone.detect_with_notes(bad)
    with pytest.raises(aff4_set.Aff4SetError):
        aff4_set.inspect([bad])


def test_duplicate_volume_and_foreign_file_are_refused(striped):
    d, data, files, w = striped
    dup = str(d / "dup.aff4")
    shutil.copyfile(files[0], dup)
    with pytest.raises(aff4_set.Aff4SetError, match="同じボリューム"):
        aff4_set.inspect(files + [dup])
    with pytest.raises(aff4_set.Aff4SetError, match="同じボリュームの識別子"):
        standalone.detect_with_notes(files[1], extra=[files[0], dup, files[2]])


# ---------------------------------------------------------------- 2026-12-19: AFF4 written by another tool (Evimetry 2.2)
REF = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "ref", "aff4")
ref_needed = pytest.mark.skipif(not os.path.isfile(os.path.join(REF, "Base-Linear_1.aff4")),
                                reason="Evimetry reference images (docs/ref/aff4) are not in this checkout")


def test_maps_split_differently_are_the_same_map():
    z = "http://aff4.org/Schema#Zero"
    a = [(0, 100, 0, 0), (100, 50, 100, 0), (150, 50, 0, 1), (200, 50, 50, 1)]
    b = [(0, 150, 0, 0), (150, 100, 0, 1)]
    assert aff4_set._canonical(a, ["aff4://s", z]) == aff4_set._canonical(b, ["aff4://s", z])
    assert aff4_set._canonical(a, ["aff4://s", z]) != aff4_set._canonical([(0, 100, 0, 0), (100, 50, 101, 0)] + a[2:],
                                                                          ["aff4://s", z])
    bad = "http://aff4.org/Schema#UnreadableData"
    assert aff4_set._canonical([(0, 10, 0, 0), (10, 10, 0, 0)], [bad]) != aff4_set._canonical([(0, 20, 0, 0)], [bad])


@ref_needed
def test_evimetry_linear_and_striped_read_the_same_by_both_readers(capfd):
    from simager.device import image_view
    want = None
    for first in ("Base-Linear.aff4", "Base-Linear_1.aff4", "Base-Linear_2.aff4"):
        fmt, files, notes = standalone.detect_with_notes(os.path.join(REF, first))
        assert fmt == "AFF4"
        if first != "Base-Linear.aff4":
            assert [os.path.basename(f) for f in files] == ["Base-Linear_1.aff4", "Base-Linear_2.aff4"]
        for independent in (True, False):
            v = verify("AFF4", files, {}, 268435456, hash_names=("md5", "sha1"), independent=independent,
                       container=False, workers=2)
            assert v["restored_hashes"], v
            want = want or v["restored_hashes"]
            assert v["restored_hashes"] == want, (first, independent)
        inp = open_input(os.path.join(REF, first))
        try:
            assert inp.size == 268435456 and len(inp.warnings) == len(set(inp.warnings))
        finally:
            inp.close()
        session = image_view.open_image_session(os.path.join(REF, first))
        try:
            assert session.reader.size == 268435456 and session.partitions
        finally:
            session.close()
    assert "Traceback" not in capfd.readouterr().err


@ref_needed
def test_evimetry_read_error_image_is_read_by_pyaff4_and_refused_by_the_internal_reader():
    path = os.path.join(REF, "Base-Linear-ReadError.aff4")
    a = aff4_set.inspect([path])
    assert sum(n for _o, n in a.bad_ranges) == 2097152 and any("読めなかった" in n for n in a.notes)
    v = verify("AFF4", [path], {}, a.size, hash_names=("md5",), independent=True, container=False, workers=2)
    assert v["restored_hashes"].get("md5")
    v = verify("AFF4", [path], {}, a.size, hash_names=("md5",), independent=False, container=False)
    assert v["status"] == FAIL and "UnreadableData" in " ".join(v["messages"])
