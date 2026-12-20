"""イメージ形式変換エンジン: 形式間変換・VHD/VHDX 解析・拒否条件・入力不変の検証。"""
import hashlib
import os
import struct
import threading
import uuid

import pytest

from simager.convert import inputs
from simager.convert.converter import convert
from simager.convert.inputs import InputError, crc32c, detect, open_input
from simager.engine import reader
from simager.engine.formats.aff4 import Aff4Writer
from simager.engine.formats.ewf import EwfWriter
from simager.engine.pipeline import Pipeline, PipelineConfig

pyewf = pytest.importorskip("pyewf")

SS = 512
MIB = 1 << 20


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def snapshot(files):
    return {f: (sha(f), os.path.getsize(f), os.stat(f).st_mtime_ns) for f in files}


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


# ---------------------------------------------------------------------------- source builders
def acquire(img, writer_factory):
    src = reader.open_image_files([img["path"]])
    w = writer_factory(src.size)
    w.open()
    res = Pipeline(src, w, PipelineConfig(block_size=1 << 20, workers=2, buffer_mb=16,
                                          hashes=("md5", "sha1", "sha256"))).run()
    assert res.completed, res.message
    return src, w, res


def make_e01(img, base, errors=None):
    src, w, res = acquire(img, lambda size: EwfWriter(
        base, size, meta={"case_number": "CASE-7", "evidence_number": "EV-7", "description": "元E01",
                          "examiner": "tester", "model": "MOD", "serial": "SER"}))
    w.finalize(res.hashes, errors or [])
    files = w.commit()
    src.close()
    return files


def make_aff4(img, base):
    src, w, res = acquire(img, lambda size: Aff4Writer([base], size, chunks_per_segment=64,
                                                       meta={"case_number": "CASE-8", "tool": "t"}))
    w.finalize(res.hashes, [])
    files = w.commit()
    src.close()
    return files


def split_raw(img, tmp_path, sizes):
    data = open(img["path"], "rb").read()
    out, pos = [], 0
    for i, n in enumerate(sizes + [len(data) - sum(sizes)]):
        p = str(tmp_path / f"split.{i + 1:03d}")
        open(p, "wb").write(data[pos:pos + n])
        out.append(p)
        pos += n
    return out


def spec_for(src, tmp_path, fmt, name="out", **out):
    o = {"format": fmt, "dest_dir": str(tmp_path / "dest"), "base_name": name, "compression": "deflate", "level": 1}
    o.update(out)
    return {"mode": "convert", "input": src, "output": o, "hashes": ["md5", "sha1", "sha256"], "verify": True,
            "verify_workers": 1, "perf": {"block_size": 1 << 20, "workers": 2},
            "work_dir": str(tmp_path / "work"), "log_dir": str(tmp_path / "logs"),
            "case": {"case_number": "CV-1", "examiner": "変換担当"}}


def run(spec, cancel=None):
    events = []
    r = convert(spec, events.append, cancel)
    assert events[-1]["type"] == "result"
    return r, events


def assert_converted(r, events, img_sha, inputs_before, in_files):
    assert r["status"] in ("COMPLETE", "COMPLETE_WITH_ERRORS"), r["messages"]
    assert r["verification_result"] == "PASS", r["verification"]
    assert r["source_evidence_stream_hashes"]["sha256"] == img_sha
    assert r["converted_evidence_stream_hashes"]["sha256"] == img_sha
    assert r["evidence_type"] == "Derived Evidence（変換）"
    assert r["input_unchanged"] is True
    assert snapshot(in_files) == inputs_before
    for p in r["converted_image"]:
        assert os.path.isfile(p)
    assert os.path.isfile(r["derived_note"])
    note = open(r["derived_note"], encoding="utf-8-sig").read()
    assert img_sha in note
    for p in r["log_files"]:
        assert os.path.isfile(p)
    assert any(e["type"] == "convert_progress" for e in events)
    assert any(e["type"] == "stage" and e["stage"] == "verify" for e in events)


# ---------------------------------------------------------------------------- format conversions
def test_raw_to_e01_and_back_to_raw(image_file, tmp_path):
    img = image_file((8 << 20) + 512 * 3)
    before = snapshot([img["path"]])
    r, ev = run(spec_for(img["path"], tmp_path, "E01"))
    assert_converted(r, ev, img["sha256"], before, [img["path"]])
    e01 = r["converted_image"][0]
    assert e01.endswith(".E01") and r["source_format"] == "RAW" and r["converted_format"] == "E01"
    assert r["verification"]["reader"].startswith("libewf")
    assert r["source_container_hashes"] and r["converted_container_hashes"]
    assert any("CV-1" in x or "案件番号" in x for x in r["carried_over"])
    before2 = snapshot([e01])
    r2, ev2 = run(spec_for(e01, tmp_path, "RAW", name="back"))
    assert_converted(r2, ev2, img["sha256"], before2, [e01])
    assert r2["source_format"] == "E01"
    assert sha(r2["converted_image"][0]) == img["sha256"]
    assert r2["source_stored_hash_check"] and all(c["match"] for c in r2["source_stored_hash_check"])


def test_raw_to_aff4_and_back_to_raw(image_file, tmp_path):
    img = image_file((8 << 20) + 512)
    before = snapshot([img["path"]])
    r, ev = run(spec_for(img["path"], tmp_path, "AFF4", chunks_per_segment=64))
    assert_converted(r, ev, img["sha256"], before, [img["path"]])
    assert r["verification"]["reader"].startswith("pyaff4")
    aff4 = r["converted_image"][0]
    before2 = snapshot([aff4])
    r2, ev2 = run(spec_for(aff4, tmp_path, "RAW", name="back"))
    assert_converted(r2, ev2, img["sha256"], before2, [aff4])
    assert r2["source_info"]["structure"]["reader_used"] == "pyaff4"
    assert sha(r2["converted_image"][0]) == img["sha256"]


def test_e01_to_aff4(image_file, tmp_path):
    img = image_file(8 << 20)
    files = make_e01(img, str(tmp_path / "srcev"))
    before = snapshot(files)
    r, ev = run(spec_for(files[0], tmp_path, "AFF4"))
    assert_converted(r, ev, img["sha256"], before, files)
    assert any("CASE-7" in str(v) or "案件番号" in v for v in r["carried_over"])
    assert r["source_info"]["structure"]["header_values"]["case_number"] == "CASE-7"
    assert r["not_carried"]


def test_aff4_pyaff4_fallback_to_internal_reader(image_file, tmp_path, monkeypatch):
    img = image_file(6 << 20)
    files = make_aff4(img, str(tmp_path / "srcaff"))
    from simager.verification import aff4_verify

    def missing(*_a, **_k):
        raise ImportError("pyaff4 is not available (test)")
    monkeypatch.setattr(aff4_verify, "_open_map", missing)
    with open_input(files[0]) as inp:
        assert inp.describe()["structure"]["reader_used"].startswith("S-Imager")
        assert inp.warnings
        assert inp.read(0, 1024) == open(img["path"], "rb").read(1024)
        assert inp.read(1 << 20, 5000) == open(img["path"], "rb").read()[(1 << 20):(1 << 20) + 5000]
    monkeypatch.undo()
    before = snapshot(files)
    r, ev = run(spec_for(files[0], tmp_path, "RAW"))
    assert_converted(r, ev, img["sha256"], before, files)


def test_aff4_pyaff4_error_is_not_hidden_by_the_internal_reader(image_file, tmp_path, monkeypatch):
    img = image_file(2 << 20)
    files = make_aff4(img, str(tmp_path / "srcaff"))
    from simager.verification import aff4_verify

    def boom(*_a, **_k):
        raise IOError("pyaff4: map broken (test)")
    monkeypatch.setattr(aff4_verify, "_open_map", boom)
    with pytest.raises(InputError, match="map broken"):
        open_input(files[0])


def test_split_raw_input(image_file, tmp_path):
    img = image_file(9 << 20)
    segs = split_raw(img, tmp_path, [3 * MIB + 512, 4 * MIB])
    before = snapshot(segs)
    r, ev = run(spec_for(segs[0], tmp_path, "E01"))
    assert_converted(r, ev, img["sha256"], before, segs)
    assert r["source_image"] == segs and len(r["source_container_hashes"]) == 3
    assert any("分割" in x for x in r["not_carried"])


def test_raw_to_raw_segmented_output(image_file, tmp_path):
    img = image_file(5 << 20)
    before = snapshot([img["path"]])
    r, ev = run(spec_for(img["path"], tmp_path, "RAW", segment_size=2 * MIB))
    assert_converted(r, ev, img["sha256"], before, [img["path"]])
    assert len(r["converted_image"]) == 3 and r["converted_image"][0].endswith(".001")


def test_e01_known_bad_ranges_are_carried(image_file, tmp_path):
    img = image_file(4 << 20)
    errs = [reader.ReadError("t", "dev", 512 * 100, 4, 23, 2, "ゼロ埋め")]
    files = make_e01(img, str(tmp_path / "bad"), errors=errs)
    with open_input(files[0]) as inp:
        assert inp.known_bad_ranges == [(512 * 100, 512 * 4)]
        assert inp.stored_hashes["md5"] == img["md5"]
    r, ev = run(spec_for(files[0], tmp_path, "E01"))
    assert r["status"] == "COMPLETE_WITH_ERRORS" and r["verification_result"] == "PASS"
    with open_input(r["converted_image"][0]) as out:
        assert out.known_bad_ranges == [(512 * 100, 512 * 4)]
    assert any("error2" in x for x in r["carried_over"])
    r2, _ = run(spec_for(files[0], tmp_path, "AFF4", name="bad2"))
    assert r2["status"] == "COMPLETE_WITH_ERRORS" and r2["verification_result"] == "PASS"
    assert any("不良範囲" in x for x in r2["not_carried"])


# ---------------------------------------------------------------------------- refusals
def test_refuses_existing_output_and_never_overwrites(image_file, tmp_path):
    img = image_file(4 << 20)
    spec = spec_for(img["path"], tmp_path, "E01")
    r, _ = run(spec)
    assert r["status"] == "COMPLETE"
    out = r["converted_image"][0]
    snap = snapshot([out])
    r2, ev2 = run(spec_for(img["path"], tmp_path, "E01"))
    assert r2["status"] == "BLOCKED" and "上書きしません" in " ".join(r2["messages"])
    assert snapshot([out]) == snap
    assert not os.path.exists(out + ".partial")
    assert r2["log_files"] and all(os.path.isfile(p) for p in r2["log_files"])


def test_e01_refused_when_size_not_sector_multiple(image_file, tmp_path):
    img = image_file((2 << 20) + 100)
    r, _ = run(spec_for(img["path"], tmp_path, "E01"))
    assert r["status"] == "BLOCKED" and "セクタサイズ" in " ".join(r["messages"])
    assert not os.path.exists(str(tmp_path / "dest"))
    r2, _ = run(spec_for(img["path"], tmp_path, "RAW", name="odd"))
    assert r2["status"] == "COMPLETE" and r2["verification_result"] == "PASS"


def test_aff4_l_input_is_refused(tmp_path):
    from simager.engine.formats.aff4l import Aff4LWriter
    p = str(tmp_path / "logical.aff4")
    w = Aff4LWriter(p)
    w.open()
    urn, member = w.image_urn("C:\\dir\\a.txt")
    payload, method, crc = w.segment_payload(b"hello")
    w.write_member(member, payload, method, crc, 5)
    w.add_record(urn, {"original_path": "C:\\dir\\a.txt", "size": 5, "hashes": {"md5": hashlib.md5(b"hello").hexdigest()}},
                 stream=False)
    w.finalize()
    w.commit()
    assert detect(p).format == "AFF4"
    with pytest.raises(InputError, match="AFF4-L"):
        open_input(p)
    r, _ = run(spec_for(p, tmp_path, "RAW"))
    assert r["status"] == "BLOCKED" and "AFF4-L" in " ".join(r["messages"])


def test_ex01_signature_detected_and_clear_error(tmp_path):
    import struct
    from test_ewf_set_ex01 import ex_segment
    p = str(tmp_path / "fake.Ex01")
    ex_segment(p, 1, os.urandom(16), "done", body=os.urandom(4096))
    assert detect(p).format == "Ex01"
    with pytest.raises(InputError, match="Ex01 はこの環境の libewf で開けません"):
        open_input(p)
    q = str(tmp_path / "other.Ex01")
    ex_segment(q, 7, os.urandom(16), "done", body=os.urandom(4096))
    with pytest.raises(InputError, match="1 番目のセグメントではありません"):
        detect(q)


def test_cancel_removes_partial_output(image_file, tmp_path):
    img = image_file(8 << 20)
    cancel = threading.Event()
    spec = spec_for(img["path"], tmp_path, "E01")
    events = []

    def emit(e):
        events.append(e)
        if e["type"] == "stage" and e["stage"] == "convert":
            cancel.set()
    r = convert(spec, emit, cancel)
    assert r["status"] == "CANCELLED"
    dest = tmp_path / "dest"
    assert not dest.exists() or not list(dest.iterdir())


# ---------------------------------------------------------------------------- detection
def test_detect_uses_signature_not_extension(image_file, tmp_path):
    img = image_file(3 << 20)
    files = make_e01(img, str(tmp_path / "sig"))
    renamed = str(tmp_path / "evidence.bin")
    os.replace(files[0], renamed)
    d = detect(renamed)
    assert d.format == "E01" and "署名" in d.basis
    fake = str(tmp_path / "plain.vhdx")
    open(fake, "wb").write(os.urandom(100000))
    d = detect(fake)
    assert d.format == "RAW" and d.warnings
    odd = str(tmp_path / "plain.dd")
    open(odd, "wb").write(os.urandom(5000))
    assert detect(odd).format == "RAW" and not detect(odd).warnings


def test_crc32c_known_vector():
    assert crc32c(b"123456789") == 0xE3069283


# ---------------------------------------------------------------------------- VHD
def vhd_footer(size, disk_type, data_offset, uid=None):
    b = bytearray(512)
    b[0:8] = b"conectix"
    struct.pack_into(">IIQI", b, 8, 2, 0x00010000, data_offset, 123456)
    b[28:32] = b"simg"
    struct.pack_into(">II", b, 32, 0x00010000, 0x5769326B)
    struct.pack_into(">QQ", b, 40, size, size)
    struct.pack_into(">HBB", b, 56, max(1, size // (16 * 63 * 512)), 16, 63)
    struct.pack_into(">I", b, 60, disk_type)
    b[68:84] = (uid or uuid.uuid4()).bytes
    struct.pack_into(">I", b, 64, (~sum(b)) & 0xFFFFFFFF)
    return bytes(b)


def build_fixed_vhd(path, data):
    open(path, "wb").write(data + vhd_footer(len(data), 2, 0xFFFFFFFFFFFFFFFF))


def build_dynamic_vhd(path, vsize, block_size, blocks, partial=None, disk_type=3):
    """blocks: {index: bytes(block_size)} 全セクタ有効。partial: {index: (bytes, 有効セクタ数)}"""
    partial = partial or {}
    nblocks = -(-vsize // block_size)
    bm_len = ((block_size // 512 + 7) // 8 + 511) // 512 * 512
    hdr = bytearray(1024)
    hdr[0:8] = b"cxsparse"
    struct.pack_into(">QQ", hdr, 8, 0xFFFFFFFFFFFFFFFF, 1536)
    struct.pack_into(">IIII", hdr, 24, 0x00010000, nblocks, block_size, 0)
    struct.pack_into(">I", hdr, 36, (~sum(hdr)) & 0xFFFFFFFF)
    bat_bytes = -(-nblocks * 4 // 512) * 512
    pos = 1536 + bat_bytes
    bat = [0xFFFFFFFF] * nblocks
    body = bytearray()
    for i in sorted(set(blocks) | set(partial)):
        bat[i] = (pos + len(body)) // 512
        if i in blocks:
            bm = b"\xff" * (block_size // 512 // 8)
            data = blocks[i]
        else:
            data, nsec = partial[i]
            bits = bytearray(block_size // 512 // 8)
            for s in range(nsec):
                bits[s // 8] |= 0x80 >> (s % 8)
            bm = bytes(bits)
        body += bm.ljust(bm_len, b"\0") + data
    footer = vhd_footer(vsize, disk_type, 512)
    out = footer + bytes(hdr) + struct.pack(f">{nblocks}I", *bat).ljust(bat_bytes, b"\0") + bytes(body) + footer
    open(path, "wb").write(out)


def test_vhd_fixed_to_raw(tmp_path):
    data = os.urandom(3 * MIB) + bytes(MIB)
    p = str(tmp_path / "fixed.vhd")
    build_fixed_vhd(p, data)
    assert detect(p).format == "VHD"
    before = snapshot([p])
    r, ev = run(spec_for(p, tmp_path, "RAW"))
    assert_converted(r, ev, sha_bytes(data), before, [p])
    assert r["source_info"]["structure"]["disk_type"] == "固定"
    assert open(r["converted_image"][0], "rb").read() == data
    assert any("VHD" in x for x in r["not_carried"]) and any("仮想ディスク" in x for x in r["warnings"])


def test_vhd_dynamic_to_raw_with_unallocated_and_sector_bitmap(tmp_path):
    bs = 512 * 1024
    vsize = 8 * bs
    b0 = os.urandom(bs)
    b3 = os.urandom(bs)
    b5 = os.urandom(bs)
    junk = b"\xee" * bs
    p = str(tmp_path / "dyn.vhd")
    build_dynamic_vhd(p, vsize, bs, {0: b0, 5: b5}, partial={3: (b3, 100)})
    expected = bytearray(vsize)
    expected[0:bs] = b0
    expected[5 * bs:6 * bs] = b5
    expected[3 * bs:3 * bs + 100 * 512] = b3[:100 * 512]
    assert b3[100 * 512:] != bytes(len(b3) - 100 * 512)      # 非設定セクタのデータ領域には実データがある（ゼロで返ること）
    with open_input(p) as inp:
        st = inp.describe()["structure"]
        assert st["disk_type"] == "動的" and st["allocated_blocks"] == 3 and st["unallocated_blocks"] == 5
        assert inp.read(3 * bs + 99 * 512, 2048) == bytes(expected[3 * bs + 99 * 512:3 * bs + 99 * 512 + 2048])
        assert inp.read(7, bs * 8 - 7) == bytes(expected[7:])
    before = snapshot([p])
    r, ev = run(spec_for(p, tmp_path, "RAW"))
    assert_converted(r, ev, sha_bytes(bytes(expected)), before, [p])
    assert open(r["converted_image"][0], "rb").read() == bytes(expected)


def test_vhd_differencing_refused(tmp_path):
    p = str(tmp_path / "diff.vhd")
    build_dynamic_vhd(p, 2 * MIB, MIB, {0: os.urandom(MIB)}, disk_type=4)
    with pytest.raises(InputError, match="差分 VHD は未対応（親ディスクが必要）"):
        open_input(p)
    r, _ = run(spec_for(p, tmp_path, "RAW"))
    assert r["status"] == "BLOCKED" and "差分 VHD" in " ".join(r["messages"])


@pytest.mark.parametrize("dynamic", [False, True])
def test_vhd_corrupt_footer_checksum_refused(tmp_path, dynamic):
    p = str(tmp_path / "bad.vhd")
    if dynamic:
        build_dynamic_vhd(p, 2 * MIB, MIB, {0: os.urandom(MIB)})
    else:
        build_fixed_vhd(p, os.urandom(2 * MIB))
    raw = bytearray(open(p, "rb").read())
    raw[24] ^= 0x01                      # タイムスタンプを改変（先頭側）
    raw[len(raw) - 512 + 24] ^= 0x01     # 末尾側のコピーも
    open(p, "wb").write(bytes(raw))
    with pytest.raises(InputError, match="チェックサム"):
        open_input(p)


def test_vhd_first_footer_damaged_uses_trailing_copy(tmp_path):
    p = str(tmp_path / "dyn2.vhd")
    b0 = os.urandom(MIB)
    build_dynamic_vhd(p, 2 * MIB, MIB, {0: b0})
    raw = bytearray(open(p, "rb").read())
    raw[24] ^= 0xFF
    open(p, "wb").write(bytes(raw))
    with open_input(p) as inp:
        assert inp.warnings
        assert inp.read(0, MIB) == b0


# ---------------------------------------------------------------------------- VHDX
def _hdr(seq, log_guid=None, corrupt=False):
    b = bytearray(4096)
    b[0:4] = b"head"
    struct.pack_into("<Q", b, 8, seq)
    b[16:32] = uuid.uuid4().bytes_le
    b[32:48] = uuid.uuid4().bytes_le
    b[48:64] = (log_guid or uuid.UUID(int=0)).bytes_le
    struct.pack_into("<HHIQ", b, 64, 0, 1, MIB, MIB)
    struct.pack_into("<I", b, 4, crc32c(bytes(b)))
    if corrupt:
        b[100] ^= 0xFF
    return bytes(b)


def build_vhdx(path, vsize=6 * MIB, block=MIB, blocks=None, states=None, has_parent=False, log_guid=None, lss=512,
               stale_header_first=True):
    """blocks: {index: bytes(block)} FULLY_PRESENT。states: {index: BAT state} データなし(NOT_PRESENT 以外も可)。"""
    blocks = blocks or {}
    states = states or {}
    payload = -(-vsize // block)
    f = bytearray(4 * MIB + payload * block)
    f[0:8] = b"vhdxfile"
    f[8:8 + 14] = "simager-test".encode("utf-16-le")[:14]
    h_stale = _hdr(7, corrupt=True)          # SequenceNumber は大きいがチェックサム不正
    h_good = _hdr(5, log_guid=log_guid)
    h_old = _hdr(4, log_guid=log_guid)
    if stale_header_first:
        f[64 * 1024:64 * 1024 + 4096] = h_stale
        f[128 * 1024:128 * 1024 + 4096] = h_good
    else:
        f[64 * 1024:64 * 1024 + 4096] = h_good
        f[128 * 1024:128 * 1024 + 4096] = h_old
    rt = bytearray(64 * 1024)
    rt[0:4] = b"regi"
    struct.pack_into("<II", rt, 8, 2, 0)
    for i, (g, off) in enumerate(((inputs.G_BAT, 3 * MIB), (inputs.G_METADATA, 2 * MIB))):
        rt[16 + i * 32:32 + i * 32] = g.bytes_le
        struct.pack_into("<QII", rt, 32 + i * 32, off, MIB, 1)
    struct.pack_into("<I", rt, 4, crc32c(bytes(rt)))
    f[192 * 1024:256 * 1024] = rt
    f[256 * 1024:320 * 1024] = rt
    items = [(inputs.G_FILE_PARAMS, struct.pack("<II", block, 2 if has_parent else 0), 4),
             (inputs.G_DISK_SIZE, struct.pack("<Q", vsize), 6),
             (inputs.G_DISK_ID, uuid.uuid4().bytes_le, 6),
             (inputs.G_LOGICAL_SECTOR, struct.pack("<I", lss), 6),
             (inputs.G_PHYSICAL_SECTOR, struct.pack("<I", 4096), 6)]
    md = bytearray(MIB)
    md[0:8] = b"metadata"
    struct.pack_into("<H", md, 10, len(items))
    pos = 64 * 1024
    for i, (g, val, flags) in enumerate(items):
        md[32 + i * 32:48 + i * 32] = g.bytes_le
        struct.pack_into("<III", md, 48 + i * 32, pos, len(val), flags)
        md[pos:pos + len(val)] = val
        pos += 256
    f[2 * MIB:3 * MIB] = md
    bat = bytearray(MIB)
    for i in range(payload):
        if i in blocks:
            v = 6 | ((4 + i) << 20)
            f[(4 + i) * MIB:(5 + i) * MIB] = blocks[i]
        else:
            v = states.get(i, 0)
        struct.pack_into("<Q", bat, i * 8, v)
    f[3 * MIB:4 * MIB] = bat
    open(path, "wb").write(bytes(f))


def test_vhdx_to_raw(tmp_path):
    b0, b2, b5 = os.urandom(MIB), os.urandom(MIB), os.urandom(MIB)
    p = str(tmp_path / "disk.vhdx")
    build_vhdx(p, blocks={0: b0, 2: b2, 5: b5}, states={3: 2, 4: 3, 1: 1})   # ZERO / UNMAPPED / UNDEFINED
    assert detect(p).format == "VHDX"
    expected = b0 + bytes(MIB) + b2 + bytes(MIB) * 2 + b5
    with open_input(p) as inp:
        st = inp.describe()["structure"]
        assert st["block_size"] == MIB and st["payload_blocks"] == 6
        assert st["block_states"]["FULLY_PRESENT"] == 3
        assert inp.size == 6 * MIB and inp.sector_size == 512
        assert inp.read(MIB - 100, 300) == expected[MIB - 100:MIB + 200]
        assert inp.read(0, 6 * MIB) == expected
    before = snapshot([p])
    r, ev = run(spec_for(p, tmp_path, "RAW"))
    assert_converted(r, ev, sha_bytes(expected), before, [p])
    assert open(r["converted_image"][0], "rb").read() == expected
    r2, _ = run(spec_for(p, tmp_path, "E01", name="vx"))
    assert r2["status"] == "COMPLETE" and r2["verification_result"] == "PASS"


def test_vhdx_header_selection_and_partial_size(tmp_path):
    p = str(tmp_path / "d2.vhdx")
    b0 = os.urandom(MIB)
    build_vhdx(p, vsize=MIB + 4096, blocks={0: b0}, stale_header_first=False)
    with open_input(p) as inp:
        assert inp.size == MIB + 4096
        assert inp.read(0, MIB) == b0
        assert inp.read(MIB, 4096) == bytes(4096)


def test_vhdx_unflushed_log_refused(tmp_path):
    p = str(tmp_path / "log.vhdx")
    build_vhdx(p, blocks={0: os.urandom(MIB)}, log_guid=uuid.uuid4())
    before = snapshot([p])
    with pytest.raises(InputError, match="ログ未反映の変更があります"):
        open_input(p)
    r, _ = run(spec_for(p, tmp_path, "RAW"))
    assert r["status"] == "BLOCKED" and "Hyper-V" in " ".join(r["messages"])
    assert snapshot([p]) == before


def test_vhdx_differencing_refused(tmp_path):
    p = str(tmp_path / "diff.vhdx")
    build_vhdx(p, blocks={0: os.urandom(MIB)}, has_parent=True)
    with pytest.raises(InputError, match="差分 VHDX は未対応"):
        open_input(p)


def test_vhdx_partially_present_refused(tmp_path):
    p = str(tmp_path / "part.vhdx")
    build_vhdx(p, blocks={0: os.urandom(MIB)}, states={1: 7})
    with pytest.raises(InputError, match="PARTIALLY_PRESENT"):
        open_input(p)


def test_vhdx_corrupt_headers_refused(tmp_path):
    p = str(tmp_path / "bad.vhdx")
    build_vhdx(p, blocks={0: os.urandom(MIB)})
    raw = bytearray(open(p, "rb").read())
    raw[128 * 1024 + 200] ^= 0xFF
    open(p, "wb").write(bytes(raw))
    with pytest.raises(InputError, match="ヘッダー"):
        open_input(p)


def test_vhdx_4k_logical_sector_to_e01(tmp_path):
    p = str(tmp_path / "s4k.vhdx")
    data = os.urandom(MIB)
    build_vhdx(p, vsize=2 * MIB, blocks={0: data}, lss=4096)
    r, ev = run(spec_for(p, tmp_path, "E01"))
    assert r["status"] == "COMPLETE" and r["sector_size"] == 4096 and r["verification_result"] == "PASS"
    assert r["converted_evidence_stream_hashes"]["sha256"] == sha_bytes(data + bytes(MIB))


def test_corrupted_output_is_reported_as_fail(image_file, tmp_path, monkeypatch):
    from simager.engine.formats.raw import RawWriter
    img = image_file(3 << 20)
    orig = RawWriter.write
    flipped = []

    def bad(self, block, payload):
        if not flipped:
            data = bytearray(block.data)
            data[10] ^= 1
            flipped.append(1)
            block = type("B", (), {"data": data})()
        return orig(self, block, payload)
    monkeypatch.setattr(RawWriter, "write", bad)
    r, _ = run(spec_for(img["path"], tmp_path, "RAW"))
    assert r["verification_result"] == "FAIL"
    assert r["converted_evidence_stream_hashes"]["sha256"] != img["sha256"]
    assert any("使用しないでください" in w for w in r["warnings"])


def test_aff4_default_parallel_verification(image_file, tmp_path):
    img = image_file(6 << 20)
    spec = spec_for(img["path"], tmp_path, "AFF4")
    spec.pop("verify_workers")
    r, _ = run(spec)
    assert r["verification_result"] == "PASS" and "並列" in r["verification"]["reader"]


def test_verify_can_be_skipped(image_file, tmp_path):
    img = image_file(3 << 20)
    spec = spec_for(img["path"], tmp_path, "E01")
    spec["verify"] = False
    r, _ = run(spec)
    assert r["status"] == "COMPLETE" and r["verification_result"] == "NOT_VERIFIED"
    assert r["converted_container_hashes"] and r["source_evidence_stream_hashes"]["sha256"] == img["sha256"]


def test_sha256_computed_internally_when_not_selected(image_file, tmp_path):
    import pyewf
    img = image_file((4 << 20) + 512)
    spec = spec_for(img["path"], tmp_path, "E01")
    spec["hashes"] = ["md5", "sha1"]
    spec["case"] = {"description": "20261003_Tokyo_01_PC-A"}
    r, ev = run(spec)
    assert r["verification_result"] == "PASS", r["verification"]
    assert r["source_evidence_stream_hashes"]["sha256"] == img["sha256"]
    assert r["converted_evidence_stream_hashes"]["sha256"] == img["sha256"]
    h = pyewf.handle()
    h.open(pyewf.glob(r["converted_image"][0]))
    try:
        assert h.get_hash_value("MD5") == img["md5"] and h.get_hash_value("SHA1")
    finally:
        h.close()
    assert "証拠名（Description）" in " ".join(r["carried_over"])
    txt = open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert "証拠名（Description）: 20261003_Tokyo_01_PC-A" in txt
