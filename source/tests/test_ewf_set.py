"""E01 segments are decided by what is inside each file (signature, number, set identifier, next/done)."""
import os
import shutil
import struct
import uuid

import pytest

from simager.convert import inputs
from simager.engine.formats import ewf_set
from simager.engine.formats.ewf import EVF_SIGNATURE, section_descriptor, volume_data
from simager.engine.reader import SegmentError
from simager.verification import standalone


def segment(path, n, set_id, last, end=True):
    vol = volume_data(1, 1, 64, 512, 64, 1, 0, set_id)
    body = EVF_SIGNATURE + struct.pack("<BHH", 1, n, 0)
    body += section_descriptor("volume" if n == 1 else "data", 13, 76 + len(vol)) + vol
    if end:
        off = len(body)
        body += section_descriptor("done" if last else "next", off, 0, off)
    with open(path, "wb") as f:
        f.write(body)


def image(folder, count, name="Disk", set_id=None, skip=()):
    os.makedirs(folder, exist_ok=True)
    set_id = set_id or uuid.uuid4().bytes
    out = []
    for n in range(1, count + 1):
        p = os.path.join(folder, f"{name}.{ewf_set.extension(n)}")
        if n not in skip:
            segment(p, n, set_id, n == count)
        out.append(p)
    return out


def names(files):
    return [os.path.basename(f) for f in files]


def test_extension_names_round_trip():
    for n, e in ((1, "E01"), (99, "E99"), (100, "EAA"), (701, "EXD"), (702, "EXE"), (703, "EXF"), (775, "EZZ"),
                 (776, "FAA")):
        assert ewf_set.extension(n) == e and ewf_set.ext_number(e) == n and ewf_set.ext_number(e.lower()) == n
    assert ewf_set.ext_number("TXT") == 100 + 15 * 676 + 23 * 26 + 19 and ewf_set.ext_number("e00") is None


@pytest.mark.parametrize("count", [98, 99, 100, 701, 702, 703, 775, 776])
def test_long_chains_with_notes_next_to_them(tmp_path, count):
    files = image(str(tmp_path), count)
    for extra in ("Disk.txt", "Disk.log", "Disk.zip", "Disk.exe" if count < 702 else "Disk.doc"):
        (tmp_path / extra).write_bytes(b"MZ not a segment")
    for pick in {files[0], files[-1], files[min(count, 702) - 1]}:
        fmt, got, notes = standalone.detect_with_notes(pick)
        assert fmt == "E01" and got == files
        assert inputs.detect(pick).files == files


def test_a_real_exe_with_the_same_name_is_not_a_segment(tmp_path):
    files = image(str(tmp_path), 3)
    (tmp_path / "Disk.exe").write_bytes(b"MZ\x90\x00" + bytes(100))
    assert standalone.detect(files[0]) == ("E01", files)
    assert inputs.detect(str(tmp_path / "Disk.exe")).format == "RAW"


def test_segment_702_chosen_directly_is_read_from_the_first(tmp_path):
    files = image(str(tmp_path), 776)
    for pick in ("Disk.EXE", "Disk.FAA"):
        fmt, got, notes = standalone.detect_with_notes(str(tmp_path / pick))
        assert got == files and "Disk.E01" in notes[0]


def test_middle_and_tail_missing(tmp_path):
    files = image(str(tmp_path / "m"), 5, skip=(3,))
    with pytest.raises(SegmentError, match=r"Disk\.E03 が見つかりません"):
        standalone.detect(files[0])
    files = image(str(tmp_path / "t"), 5, skip=(5,))
    with pytest.raises(SegmentError, match=r"Disk\.E05 が見つかりません"):
        standalone.detect(files[0])
    with pytest.raises(inputs.InputError):
        inputs.detect(files[1])


def test_last_segment_without_done_is_refused(tmp_path):
    files = image(str(tmp_path), 3)
    segment(files[-1], 3, ewf_set.read_segment(files[0]).set_id, True, end=False)
    with pytest.raises(SegmentError, match="終わりの印"):
        standalone.detect(files[0])


def test_foreign_segment_in_the_middle(tmp_path):
    files = image(str(tmp_path), 4)
    segment(files[2], 3, uuid.uuid4().bytes, False)
    with pytest.raises(SegmentError, match="別のイメージ"):
        standalone.detect(files[0])


def test_wrong_number_inside(tmp_path):
    files = image(str(tmp_path), 3)
    sid = ewf_set.read_segment(files[0]).set_id
    segment(files[1], 5, sid, False)
    with pytest.raises(SegmentError, match="セグメント番号"):
        standalone.detect(files[0])


def test_a_txt_in_place_of_a_segment_is_named(tmp_path):
    files = image(str(tmp_path), 3)
    with open(files[1], "wb") as f:
        f.write(b"notes")
    with pytest.raises(SegmentError, match=r"Disk\.E02 は E01 のセグメントではありません"):
        standalone.detect(files[0])


def test_files_after_done(tmp_path):
    files = image(str(tmp_path), 3)
    other = image(str(tmp_path / "o"), 1, name="X")
    shutil.copyfile(other[0], str(tmp_path / "Disk.E04"))
    (tmp_path / "Disk.E05").write_bytes(b"junk")
    assert standalone.detect(files[0]) == ("E01", files)
    with pytest.raises(SegmentError, match="ではありません"):
        standalone.detect(str(tmp_path / "Disk.E04"))
    sid = ewf_set.read_segment(files[0]).set_id
    segment(str(tmp_path / "Disk.E04"), 4, sid, True)
    with pytest.raises(SegmentError, match="その後にあります"):
        standalone.detect(files[0])


def test_e01_without_signature_is_not_e01(tmp_path):
    p = tmp_path / "Fake.E01"
    p.write_bytes(b"not an ewf file")
    with pytest.raises(SegmentError, match="署名"):
        standalone.detect(str(p))
    assert inputs.detect(str(p)).format == "RAW"


def test_libewf_gets_the_settled_list_not_its_own_search(image_file, tmp_path):
    from test_convert import make_e01
    from simager.verification import verify as V
    img = image_file(size=3 << 20)
    files = make_e01(img, str(tmp_path / "e" / "img"))
    assert len(files) == 1
    other = make_e01(image_file(size=1 << 20, seed=7, name="o.raw"), str(tmp_path / "o" / "img"))
    shutil.copyfile(other[0], str(tmp_path / "e" / "img.E02"))
    fmt, got = standalone.detect(files[0])
    assert got == files
    r = V.verify("E01", got, {"sha256": img["sha256"]}, img["size"], independent=True, workers=1)
    assert r["status"] == "PASS", r["messages"]
    with inputs.open_input(files[0]) as inp:
        assert inp.files == files and inp.size == img["size"]
