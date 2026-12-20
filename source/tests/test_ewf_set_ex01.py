"""Ex01 (EWF2) segments: the chain must run from segment 1 through "next" to "done", and the libewf names go past
ExZZ to EyAA … EzZZ."""
import os
import struct
import zlib

import pytest

from simager.convert.inputs import InputError, detect
from simager.engine.formats import ewf_set as E
from simager.engine.reader import SegmentError

TYPES = {"next": 0x0D, "done": 0x0F, "data": 0x03}


def ex_segment(path, number, set_id, end, body=b"\0" * 512, checksum_ok=True):
    d = bytearray(64)
    struct.pack_into("<I", d, 0, TYPES[end])
    struct.pack_into("<Q", d, 16, len(body))
    struct.pack_into("<I", d, 24, 64)
    struct.pack_into("<I", d, 60, zlib.adler32(bytes(d[:60])) ^ (0 if checksum_ok else 1))
    with open(path, "wb") as f:
        f.write(E.EWF2_SIG + struct.pack("<BBHI", 2, 1, 1, number) + set_id + body + bytes(d))
    return path


def chain(folder, stem, count, set_id=b"\x11" * 16, last="done"):
    out = []
    for n in range(1, count + 1):
        out.append(ex_segment(str(folder / f"{stem}.{E.ex_extension(n)}"), n, set_id, last if n == count else "next",
                              body=b""))
    return out


def test_names_follow_libewf_up_to_ezzz():
    assert [E.ex_extension(n) for n in (1, 99, 100, 775, 776, 1451, 1452, 2127)] == \
        ["Ex01", "Ex99", "ExAA", "ExZZ", "EyAA", "EyZZ", "EzAA", "EzZZ"]
    assert all(E.ex_number(E.ex_extension(n)) == n for n in range(1, E.EX_MAX_SEGMENTS + 1))
    assert E.ex_number(".ex01") == 1 and E.ex_number("Ey01") is None and E.ex_number("EwAA") is None
    for bad in (0, E.EX_MAX_SEGMENTS + 1):
        with pytest.raises(ValueError):
            E.ex_extension(bad)


def test_chain_from_any_segment(tmp_path):
    files = chain(tmp_path, "img", 3)
    for pick in files:
        got, notes = E.resolve_ex(pick)
        assert got == files and bool(notes) == (pick != files[0])
    assert detect(files[1]).files == files


def test_a_missing_last_segment_is_refused(tmp_path):
    files = chain(tmp_path, "img", 3)
    os.remove(files[2])
    for pick in files[:2]:
        with pytest.raises(SegmentError, match="img.Ex03 が見つかりません.*img.Ex02 は続きがある印"):
            E.resolve_ex(pick)
    one = chain(tmp_path, "solo", 1, last="next")
    with pytest.raises(InputError, match="solo.Ex02 が見つかりません"):
        detect(one[0])


def test_a_segment_after_done_is_refused_unless_it_is_another_image(tmp_path):
    files = chain(tmp_path, "img", 2)
    extra = ex_segment(str(tmp_path / "img.Ex03"), 3, b"\x11" * 16, "done")
    with pytest.raises(SegmentError, match="img.Ex02 で終わっているのに.*img.Ex03"):
        E.resolve_ex(files[0])
    with pytest.raises(SegmentError, match="img.Ex02 で終わっているのに"):
        E.resolve_ex(files[1])
    with pytest.raises(SegmentError, match="img.Ex01 から始まるイメージのセグメントではありません"):
        E.resolve_ex(extra)
    ex_segment(extra, 3, b"\x22" * 16, "done")
    assert E.resolve_ex(files[0])[0] == files


def test_broken_or_unmarked_end_is_refused(tmp_path):
    files = chain(tmp_path, "img", 2)
    ex_segment(files[1], 2, b"\x11" * 16, "done", checksum_ok=False)
    with pytest.raises(SegmentError, match="チェックサムが合いません"):
        E.resolve_ex(files[0])
    ex_segment(files[1], 2, b"\x11" * 16, "data")
    with pytest.raises(SegmentError, match="終わりの印"):
        E.resolve_ex(files[0])
    with open(files[1], "r+b") as f:
        f.truncate(40)
    with pytest.raises(SegmentError, match="終わりの印"):
        E.resolve_ex(files[0])
    ex_segment(files[1], 2, b"\x33" * 16, "done")
    with pytest.raises(SegmentError, match="2 番目のセグメントではありません"):
        E.resolve_ex(files[0])


def test_a_single_file_without_a_segment_name_must_be_complete(tmp_path):
    p = ex_segment(str(tmp_path / "copy.bin"), 1, b"\x11" * 16, "done")
    assert E.resolve_ex(p) == ([p], [])
    ex_segment(p, 1, b"\x11" * 16, "next")
    with pytest.raises(SegmentError, match="残りのセグメントを探せません"):
        E.resolve_ex(p)


def test_chain_past_exzz(tmp_path):
    files = chain(tmp_path, "big", 777)
    assert os.path.basename(files[775]) == "big.EyAA" and os.path.basename(files[776]) == "big.EyAB"
    got, _ = E.resolve_ex(files[-1])
    assert got == files
