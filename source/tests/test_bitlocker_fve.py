import hashlib
import os
import struct
import sys
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESCCM

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from simager.device import bitlocker_check as C  # noqa: E402
from simager.device import bitlocker_fve as F  # noqa: E402
from simager.device import bitlocker_memscan as M  # noqa: E402

SS = 512
SIZE = 4 << 20
BLOCKS = (0x100000, 0x180000, 0x200000)
HDR_OFF, HDR_SECTORS = 0x80000, 16
RP = "-".join(f"{11 * v:06d}" for v in (1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000))


def entry(etype, vtype, data):
    return struct.pack("<HHHH", 8 + len(data), etype, vtype, 1) + data


def key_entry(method, key):
    return entry(0, F.V_KEY, struct.pack("<I", method) + key)


def ccm_entry(key, plain, etype=0, counter=1):
    nonce = struct.pack("<QI", 0x01DA000000000000, counter)
    sealed = AESCCM(key, tag_length=16).encrypt(nonce, plain, None)
    return entry(etype, F.V_AESCCM, nonce + sealed[-16:] + sealed[:-16])


def vmk_entry(protection, props, guid=b"\x11" * 16):
    return entry(F.ENTRY_VMK, F.V_VMK, guid + b"\0" * 8 + b"\0\0" + struct.pack("<H", protection) + props)


def encrypt(method, fvek, offset, data):
    out = bytearray()
    for i in range(0, len(data), SS):
        if method in (0x8004, 0x8005):
            tweak = ((offset + i) // SS).to_bytes(16, "little")
            e = Cipher(algorithms.AES(fvek[:F.KEY_BYTES[method]]), modes.XTS(tweak)).encryptor()
        else:
            key = fvek[:F.KEY_BYTES[method]]
            iv = Cipher(algorithms.AES(key), modes.ECB()).encryptor().update((offset + i).to_bytes(16, "little"))
            e = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        out += e.update(data[i:i + SS]) + e.finalize()
    return bytes(out)


def build(method=0x8004, clear=True, recovery=None, seed=1):
    """(raw bytes, plain bytes, fvek): a small BitLocker volume as on disk, and as Windows shows it."""
    rnd = __import__("random").Random(seed)
    fvek = bytes(rnd.getrandbits(8) for _ in range(F.KEY_BYTES[method]))
    vmk = bytes(rnd.getrandbits(8) for _ in range(32))
    plain = bytearray(rnd.getrandbits(8) for _ in range(SIZE))
    plain[0:SS] = bytearray(SS)
    plain[3:11] = b"NTFS    "
    plain[510:512] = b"\x55\xaa"
    entries = b""
    if clear:
        ck = bytes(rnd.getrandbits(8) for _ in range(32))
        entries += vmk_entry(0x0000, key_entry(0x2000, ck) + ccm_entry(ck, key_entry(0x2000, vmk)))
    if recovery:
        salt = bytes(rnd.getrandbits(8) for _ in range(16))
        sk = F.recovery_password_key(recovery, salt)
        entries += vmk_entry(0x0800, entry(0, F.V_STRETCH, struct.pack("<I", 0x1000) + salt)
                             + ccm_entry(sk, key_entry(0x2000, vmk), counter=2), guid=b"\x22" * 16)
    entries += ccm_entry(vmk, key_entry(method, fvek), etype=F.ENTRY_FVEK, counter=3)
    meta = struct.pack("<IIII", 48 + len(entries), 1, 48, 48 + len(entries)) + b"\x33" * 16 + struct.pack("<IHH", 4, method, 0)
    meta += b"\0" * 8 + entries
    raw = bytearray(encrypt(method, fvek, 0, bytes(plain)))
    for i in range(HDR_SECTORS):
        raw[HDR_OFF + i * SS:HDR_OFF + (i + 1) * SS] = encrypt(method, fvek, HDR_OFF + i * SS, bytes(plain[i * SS:(i + 1) * SS]))
    vh = bytearray(SS)
    vh[3:11] = F.SIGNATURE
    struct.pack_into("<H", vh, 11, SS)
    struct.pack_into("<QQQ", vh, 0xB0, *BLOCKS)
    raw[0:SS] = vh
    for b in BLOCKS:
        head = bytearray(64)
        head[0:8] = F.SIGNATURE
        struct.pack_into("<HH", head, 8, 64, 2)
        struct.pack_into("<Q", head, 16, SIZE)
        struct.pack_into("<I", head, 28, HDR_SECTORS)
        struct.pack_into("<QQQQ", head, 32, *BLOCKS, HDR_OFF)
        raw[b:b + 64 + len(meta)] = bytes(head) + meta
        plain[b:b + (64 << 10)] = bytes(64 << 10)
    plain[HDR_OFF:HDR_OFF + HDR_SECTORS * SS] = bytes(HDR_SECTORS * SS)
    return bytes(raw), bytes(plain), fvek


def reader(buf):
    return lambda o, n: buf[o:o + n]


def test_clear_key_xts128_is_found_and_checked_against_the_decrypted_view():
    raw, plain, fvek = build()
    r = C.check_volume(reader(raw), reader(plain), SIZE)
    assert r["status"] == "VERIFIED" and r["source"] == "ClearKey" and r["fvek"] == fvek
    assert r["method"] == "XTS-AES-128"
    c = r["check"]
    assert c["boot_sector"] and c["compared"] == c["matched"] >= 20


@pytest.mark.parametrize("method", [0x8002, 0x8003, 0x8005])
def test_other_methods_with_clear_key(method):
    raw, plain, fvek = build(method=method, seed=method)
    r = C.check_volume(reader(raw), reader(plain), SIZE)
    assert r["status"] == "VERIFIED" and r["fvek"] == fvek


def test_recovery_password_and_a_wrong_one():
    raw, plain, fvek = build(clear=False, recovery=RP)
    bad = "000000" + RP[6:]
    r = C.check_volume(reader(raw), reader(plain), SIZE, recovery_passwords=[bad, RP])
    assert r["status"] == "VERIFIED" and r["source"] == "RecoveryPassword" and r["fvek"] == fvek
    assert [t["ok"] for t in r["tried"]] == [False, True]
    r = C.check_volume(reader(raw), reader(plain), SIZE, recovery_passwords=[bad, "12-34"])
    assert r["status"] == "NOT_FOUND" and r["fvek"] is None
    assert r["tried"][1]["error"] == "not a valid recovery password"


def test_mismatch_when_windows_shows_other_contents():
    raw, plain, _ = build()
    other = bytearray(plain)
    off = C.sample_offsets(F.read_metadata(reader(raw)), SIZE)[3]
    other[off:off + SS] = os.urandom(SS)
    r = C.check_volume(reader(raw), reader(bytes(other)), SIZE)
    assert r["status"] == "MISMATCH" and r["check"]["matched"] < r["check"]["compared"]


def test_unencrypted_sectors_are_skipped_not_counted():
    raw, plain, _ = build()
    raw2 = bytearray(raw)
    for off in C.sample_offsets(F.read_metadata(reader(raw)), SIZE)[:5]:
        raw2[off:off + SS] = plain[off:off + SS]
    r = C.check_volume(reader(bytes(raw2)), reader(plain), SIZE)
    assert r["status"] == "VERIFIED" and r["check"]["skipped_unencrypted"] == 5


def test_not_bitlocker_is_unreadable():
    r = C.check_volume(reader(bytes(SIZE)), reader(bytes(SIZE)), SIZE)
    assert r["status"] == "UNREADABLE"


def test_fvek_file_is_dislocker_format(tmp_path):
    raw, plain, fvek = build()
    path, sha = C.save_fvek(str(tmp_path), "case1", "E:\\", 0x8004, fvek)
    data = open(path, "rb").read()
    assert os.path.basename(path) == "case1.E.fvek" and len(data) == 66
    assert data[:2] == b"\x04\x80" and data[2:34] == fvek and data[34:] == bytes(32)
    assert sha == hashlib.sha256(data).hexdigest()
    assert C.save_fvek(str(tmp_path), "case1", "E:\\", 0x8004, fvek)[0].endswith("case1.E_2.fvek")


def test_memory_scan_finds_the_xts_pair_among_other_keys():
    raw, plain, fvek = build(clear=False)
    noise = bytearray(os.urandom(3 << 20))
    pos = 1000
    for k_ in (os.urandom(16), fvek[16:], os.urandom(32), fvek[:16], os.urandom(16)):
        sched = M.expand(k_)
        noise[pos:pos + len(sched)] = sched
        pos += 70001
    noise[2 << 20:(2 << 20) + 65536] = bytes(65536)
    keys = list(M.keys_in(bytes(noise)))
    assert fvek[:16] in keys and fvek[16:] in keys and len(keys) == 5
    r = C.check_volume(reader(raw), reader(plain), SIZE, keys=keys)
    assert r["status"] == "VERIFIED" and r["source"] == "Memory" and r["fvek"] == fvek


def test_scan_file_reads_across_chunk_borders(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "CHUNK", 1 << 16)
    key = os.urandom(32)
    buf = bytearray(os.urandom(1 << 18))
    at = (1 << 16) - 100
    buf[at:at + 240] = M.expand(key)
    p = tmp_path / "mem.raw"
    p.write_bytes(bytes(buf))
    seen = []
    assert M.scan_file(str(p), progress=lambda d, t, n: seen.append((d, t, n))) == [key]
    assert seen[-1][0] == seen[-1][1] == 1 << 18


def test_check_states_saves_only_verified_keys(tmp_path):
    raw, plain, fvek = build()
    devs = {r"\\.\PhysicalDrive3": raw, r"\\?\Volume{abc}": plain}

    class Opener:
        def __init__(self, path, base=0):
            self.buf, self.base = devs[path], base

        def read(self, o, n):
            return self.buf[self.base + o:self.base + o + n]

        def close(self):
            pass

    vol = SimpleNamespace(extents=[{"disk_number": 3, "offset": 0, "length": SIZE}], device_path=r"\\?\Volume{abc}")
    st = SimpleNamespace(is_bitlocker=True, locked=False, guid_path="\\\\?\\Volume{abc}\\", display="E:\\",
                         mount_points=["E:\\"], protectors=[])
    locked = SimpleNamespace(is_bitlocker=True, locked=True, guid_path="x", display="F:\\", mount_points=["F:\\"],
                             protectors=[])
    logs = []
    out = C.check_states([st, locked], str(tmp_path), "img", logs.append, query=lambda g: vol, opener=Opener)
    assert len(out) == 1 and out[0]["status"] == "VERIFIED" and out[0]["fvek_file"].endswith("img.E.fvek")
    assert open(out[0]["fvek_file"], "rb").read()[2:34] == fvek
    assert "確認済み" in logs[0] and fvek.hex() not in " ".join(logs) and "fvek" not in out[0]
    text = "\n".join(C.report_lines(out))
    assert "dislocker" in text and fvek.hex() not in text


def test_keys_not_found_otherwise_are_searched_for_in_the_memory_image(tmp_path):
    raw, plain, fvek = build(clear=False)
    devs = {r"\\.\PhysicalDrive3": raw, r"\\?\Volume{abc}": plain}

    class Opener:
        def __init__(self, path, base=0):
            self.buf, self.base = devs[path], base

        def read(self, o, n):
            return self.buf[self.base + o:self.base + o + n]

        def close(self):
            pass

    vol = SimpleNamespace(extents=[{"disk_number": 3, "offset": 0, "length": SIZE}], device_path=r"\\?\Volume{abc}")
    st = SimpleNamespace(is_bitlocker=True, locked=False, guid_path="\\\\?\\Volume{abc}\\", display="T:\\",
                         mount_points=["T:\\"], protectors=[])
    mem = bytearray(os.urandom(1 << 20))
    mem[5000:5000 + 176] = M.expand(fvek[:16])
    mem[90000:90000 + 176] = M.expand(fvek[16:])
    image = tmp_path / "m.mem"
    image.write_bytes(bytes(mem))
    kw = {"query": lambda g: vol, "opener": Opener}
    logs, events = [], []
    out = C.check_with_memory([st], str(tmp_path), "img", logs.append, None, events.append, **kw)
    assert out[0]["status"] == "NOT_FOUND" and not events
    out = C.check_with_memory([st], str(tmp_path), "img", logs.append, str(image), events.append, **kw)
    assert out[0]["status"] == "VERIFIED" and out[0]["source"] == "Memory" and out[0]["fvek_file"].endswith("img.T.fvek")
    assert events[0]["type"] == "stage" and events[-1]["phase"] == "keyscan" and events[-1]["bytes"] == events[-1]["total"]
    assert fvek.hex() not in " ".join(logs)
    out = C.check_with_memory([st], str(tmp_path), "img2", logs.append, str(image), events.append, cancelled=lambda: True, **kw)
    assert out[0]["status"] == "NOT_FOUND"


REAL = os.path.join(os.path.dirname(__file__), "..", "work", "bitlocker_test")


def _real_partition(vhdx):
    from simager.convert.inputs import open_input
    img = open_input(vhdx)
    gpt = img.read(1024, 512 * 32)
    for i in range(128):
        first, last = struct.unpack_from("<QQ", gpt, i * 128 + 32)
        if first and img.read(first * 512, 512)[3:11] == F.SIGNATURE:
            return img, first * 512, (last - first + 1) * 512
    pytest.skip("no BitLocker partition")


@pytest.mark.skipif(not os.path.exists(os.path.join(REAL, "bltest_opus.vhdx")), reason="real BitLocker VHDX not present")
def test_real_vhdx_made_by_windows_opens_with_recovery_password_and_password():
    img, base, size = _real_partition(os.path.join(REAL, "bltest_opus.vhdx"))
    lines = open(os.path.join(REAL, "opus_credentials.txt"), encoding="utf-8-sig").read().splitlines()
    rp = [l.split(":", 1)[1].strip() for l in lines if l.startswith("RecoveryPassword:")]
    pw = [l.split(":", 1)[1].strip() for l in lines if l.startswith("BitLocker Password:") or l.startswith("Password:")]
    read = lambda o, n: img.read(base + o, n)  # noqa: E731
    md = F.read_metadata(read)
    assert md.method == 0x8004 and {v.protection_text for v in md.vmks} == {"Password", "RecoveryPassword"}
    r = F.unlock(read, recovery_passwords=rp, passwords=pw)
    assert [t["ok"] for t in r["tried"]] == [True] * (len(rp) + len(pw)) and r["found"]["source"] == "RecoveryPassword"
    boot = F.boot_sector(read, md, r["found"]["method"], r["found"]["fvek"])
    assert boot[3:11] == b"NTFS    " and struct.unpack_from("<Q", boot, 0x28)[0] * 512 <= size


VM_VHD = os.environ.get("SIMAGER_BL_VHD_DIR", "")
VM_CASES = [("blclear", "ClearKey", 0x8004), ("blpwonly", "Password", 0x8004), ("blxts256", "RecoveryPassword", 0x8005),
            ("blcbc128", "RecoveryPassword", 0x8002), ("blcbc256", "RecoveryPassword", 0x8003)]


@pytest.mark.skipif(not os.path.isdir(VM_VHD), reason="set SIMAGER_BL_VHD_DIR to the VHDs made by work/bitlocker_test/key/mk2b.ps1, mk3.ps1")
@pytest.mark.parametrize("name,source,method", VM_CASES)
def test_volumes_made_by_windows_decrypt_to_the_files_written_on_them(name, source, method):
    pytsk3 = pytest.importorskip("pytsk3")
    img, base, size = _real_partition(os.path.join(VM_VHD, name + ".vhdx"))
    key = os.path.join(REAL, "key")
    cred = lambda ext: [open(p, encoding="utf-8-sig").read().strip() for p in [os.path.join(key, f"{name}.{ext}.txt")] if os.path.exists(p)]  # noqa: E731
    read = lambda o, n: img.read(base + o, n)  # noqa: E731
    md = F.read_metadata(read)
    r = F.unlock(read, recovery_passwords=cred("recovery"), passwords=cred("password"))
    assert r["found"]["source"] == source and r["found"]["method"] == method == md.method
    fvek, ss, hdr = r["found"]["fvek"], md.sector_size, md.header_sectors * md.sector_size

    class Plain(pytsk3.Img_Info):
        def __init__(self):
            super().__init__(url="", type=pytsk3.TSK_IMG_TYPE_EXTERNAL)

        def get_size(self):
            return size

        def read(self, off, n):
            start, end, out = off // ss * ss, -(-(off + n) // ss) * ss, bytearray()
            for s in range(start, end, ss):
                if any(b <= s < b + 0x10000 for b in md.block_offsets):
                    out += bytes(ss)
                    continue
                src = md.header_offset + s if s < hdr else s
                out += F.decrypt(method, fvek, src, read(src, ss), ss)
            return bytes(out[off - start:off - start + n])

    fs = pytsk3.FS_Info(Plain())
    f = fs.open("/hello.txt")
    assert f.read_random(0, f.info.meta.size) == f"S-Imager BitLocker key test {name}".encode()
    f = fs.open("/pattern2mb.bin")
    assert f.read_random(0, f.info.meta.size) == bytes((i * 7) % 251 for i in range(2 * 1024 * 1024))


@pytest.mark.parametrize("guid_at", [0x1A0, 0x1A8])
def test_bitlocker_to_go_header_finds_the_metadata(guid_at):
    raw, plain, fvek = build()
    vh = bytearray(raw[:SS])
    vh[3:11] = F.TOGO_OEM
    struct.pack_into("<QQQ", vh, 0xB0, 0, 0, 0)
    vh[guid_at:guid_at + 16] = F.TOGO_GUID
    struct.pack_into("<QQQ", vh, guid_at + 16, *BLOCKS)
    vh[510:512] = b"\x55\xaa"
    togo = bytes(vh) + raw[SS:]
    assert F.is_header(togo[:SS]) and F.metadata_offsets(togo[:SS]) == tuple(BLOCKS)
    r = C.check_volume(reader(togo), reader(plain), SIZE)
    assert r["status"] == "VERIFIED" and r["fvek"] == fvek


def test_a_plain_fat32_boot_sector_is_not_bitlocker():
    vh = bytearray(SS)
    vh[3:11] = b"MSWIN4.1"
    vh[510:512] = b"\x55\xaa"
    assert not F.is_header(bytes(vh))
    with pytest.raises(F.FveError):
        F.metadata_offsets(bytes(vh))


def test_refs_boot_sector_needs_no_55aa_marker():
    refs = bytearray(SS)
    refs[3:11] = F.REFS_SIGNATURE
    assert F.boot_sector_ok(bytes(refs))
    ntfs = bytearray(SS)
    ntfs[3:11] = b"NTFS    "
    assert not F.boot_sector_ok(bytes(ntfs))
    ntfs[510:512] = b"\x55\xaa"
    assert F.boot_sector_ok(bytes(ntfs))


def test_key_files_in_a_folder_over_260_characters(long_dir):
    from simager.device import image_view as IV
    from simager.winapi.fileinfo import long_path
    raw, plain, fvek = build()
    path, _sha = C.save_fvek(long_dir, "case1", "E:\\", 0x8004, fvek)
    assert os.path.isfile(long_path(path)) and len(path) > 260
    image = os.path.join(long_dir, "case1.E01")
    assert IV.key_files_near(image) == [path]
    keys = IV.KeySet()
    assert keys.add_file(path) and keys.fveks and not keys.problems
