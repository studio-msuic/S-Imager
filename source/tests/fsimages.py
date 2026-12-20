"""テスト用のファイルシステムイメージを純 Python で組み立てる（管理者権限・外部ツール不要）。"""
from __future__ import annotations

import struct

SECTOR = 512
FAT_DATE = ((2024 - 1980) << 9) | (5 << 5) | 6
FAT_TIME = (12 << 11) | (34 << 5) | (56 // 2)


class Deleted:
    """削除済みとして書き込むファイル（内容は残す）。"""

    def __init__(self, data: bytes):
        self.data = data


def _short_name(name: str, used: set) -> tuple[bytes, bool]:
    base, dot, ext = name.rpartition(".") if "." in name else (name, "", "")
    ok = lambda s: s and s == s.upper() and all(c.isascii() and (c.isalnum() or c in "_-") for c in s)
    if ok(base) and len(base) <= 8 and (not ext or (ok(ext) and len(ext) <= 3)):
        return (base.ljust(8) + ext.ljust(3)).encode("ascii"), False
    b = "".join(c if c.isascii() and c.isalnum() else "_" for c in base.upper())[:6] or "_"
    e = "".join(c if c.isascii() and c.isalnum() else "_" for c in ext.upper())[:3]
    n = 1
    while True:
        cand = (f"{b}~{n}".ljust(8) + e.ljust(3)).encode("ascii")
        if cand not in used:
            return cand, True
        n += 1


def _checksum(short: bytes) -> int:
    s = 0
    for c in short:
        s = (((s & 1) << 7) + (s >> 1) + c) & 0xFF
    return s


def _lfn(name: str, short: bytes) -> list[bytes]:
    u = name.encode("utf-16-le")
    chars = [u[i:i + 2] for i in range(0, len(u), 2)] + [b"\0\0"]
    while len(chars) % 13:
        chars.append(b"\xff\xff")
    chk = _checksum(short)
    out = []
    n = len(chars) // 13
    for i in range(n):
        part = chars[i * 13:(i + 1) * 13]
        seq = i + 1 | (0x40 if i == n - 1 else 0)
        e = bytes([seq]) + b"".join(part[0:5]) + b"\x0f\x00" + bytes([chk]) + b"".join(part[5:11]) + b"\0\0" \
            + b"".join(part[11:13])
        out.append(e)
    return out[::-1]


def _dirent(short: bytes, attr: int, cluster: int, size: int) -> bytes:
    return (short + bytes([attr, 0, 0]) + struct.pack("<HHHHHHHI", FAT_TIME, FAT_DATE, FAT_DATE, cluster >> 16,
                                                      FAT_TIME, FAT_DATE, cluster & 0xFFFF, size))


def build_fat(tree: dict, fat32: bool = False, label: str = "TESTVOL") -> bytes:
    """tree: {名前: bytes | Deleted | dict(サブフォルダ)}。FAT16（約 16 MiB）または FAT32（約 34 MiB）。"""
    if fat32:
        spc, reserved, total, root_ents = 1, 32, 70000, 0
        fatsz = -(-total * 4 // SECTOR)
    else:
        spc, reserved, total, root_ents = 4, 1, 32768, 512
        fatsz = 32
    root_secs = root_ents * 32 // SECTOR
    data_start = reserved + 2 * fatsz + root_secs
    nclusters = (total - data_start) // spc
    img = bytearray(total * SECTOR)
    fat = [0] * (nclusters + 2)
    fat[0], fat[1] = 0xFFFFFFF8, 0xFFFFFFFF
    next_free = [2]
    csize = spc * SECTOR

    def alloc(n: int, keep_free: bool) -> list[int]:
        cl = list(range(next_free[0], next_free[0] + max(n, 1)))
        next_free[0] += len(cl)
        if not keep_free:
            for a, b in zip(cl, cl[1:]):
                fat[a] = b
            fat[cl[-1]] = 0x0FFFFFFF
        return cl

    def write_clusters(cl: list[int], data: bytes) -> None:
        for i, c in enumerate(cl):
            off = (data_start + (c - 2) * spc) * SECTOR
            img[off:off + csize] = data[i * csize:(i + 1) * csize].ljust(csize, b"\0")

    def dir_bytes(node: dict, self_cl: int, parent_cl: int, is_root: bool) -> bytes:
        used, ents = set(), []
        if not is_root:
            ents.append(_dirent(b".          ", 0x10, self_cl, 0))
            ents.append(_dirent(b"..         ", 0x10, parent_cl, 0))
        for name, val in node.items():
            deleted = isinstance(val, Deleted)
            payload = val.data if deleted else val
            short, need_lfn = _short_name(name, used)
            used.add(short)
            is_dir = isinstance(payload, dict)
            if is_dir:
                cl = alloc(1, False)
                sub = dir_bytes(payload, cl[0], self_cl, False)
                cl = alloc_for(sub, cl)
                write_clusters(cl, sub)
                first, size = cl[0], 0
            else:
                n = -(-len(payload) // csize)
                cl = alloc(n, deleted) if payload else []
                if cl:
                    write_clusters(cl, payload)
                first, size = (cl[0] if cl else 0), len(payload)
            group = (_lfn(name, short) if need_lfn else []) + [_dirent(short, 0x10 if is_dir else 0x20, first, size)]
            if deleted:
                group = [b"\xe5" + g[1:] for g in group]
            ents.extend(group)
        return b"".join(ents)

    def alloc_for(data: bytes, first: list[int]) -> list[int]:
        n = -(-len(data) // csize)
        if n <= 1:
            return first
        extra = alloc(n - 1, False)
        cl = first + extra
        for a, b in zip(cl, cl[1:]):
            fat[a] = b
        fat[cl[-1]] = 0x0FFFFFFF
        return cl

    if fat32:
        root_cl = alloc(1, False)
        rb = dir_bytes(tree, root_cl[0], 0, True)
        root_cl = alloc_for(rb, root_cl)
        write_clusters(root_cl, rb)
    else:
        rb = dir_bytes(tree, 0, 0, True)
        assert len(rb) <= root_ents * 32
        off = (reserved + 2 * fatsz) * SECTOR
        img[off:off + len(rb)] = rb

    bpb = bytearray(SECTOR)
    bpb[0:3] = b"\xeb\x58\x90" if fat32 else b"\xeb\x3c\x90"
    bpb[3:11] = b"MSWIN4.1"
    struct.pack_into("<HBHBH", bpb, 11, SECTOR, spc, reserved, 2, root_ents)
    struct.pack_into("<HBH", bpb, 19, total if total < 65536 else 0, 0xF8, 0 if fat32 else fatsz)
    struct.pack_into("<HHII", bpb, 24, 63, 255, 0, total if (fat32 or total >= 65536) else 0)
    lab = label.upper().encode("cp932")[:11].ljust(11)
    if fat32:
        struct.pack_into("<IHHI", bpb, 36, fatsz, 0, 0, 2)
        struct.pack_into("<HH", bpb, 48, 1, 6)
        bpb[64:67] = b"\x80\x00\x29"
        bpb[67:71] = b"\x78\x56\x34\x12"
        bpb[71:82] = lab
        bpb[82:90] = b"FAT32   "
    else:
        bpb[36:39] = b"\x80\x00\x29"
        bpb[39:43] = b"\x78\x56\x34\x12"
        bpb[43:54] = lab
        bpb[54:62] = b"FAT16   "
    bpb[510:512] = b"\x55\xaa"
    img[0:SECTOR] = bpb
    fat_bytes = b"".join(struct.pack("<I" if fat32 else "<H", v & (0xFFFFFFFF if fat32 else 0xFFFF)) for v in fat)
    for i in range(2):
        off = (reserved + i * fatsz) * SECTOR
        img[off:off + len(fat_bytes)] = fat_bytes
    return bytes(img)


def fake_bitlocker(size: int = 1 << 20) -> bytes:
    b = bytearray(size)
    b[0:3] = b"\xeb\x58\x90"
    b[3:11] = b"-FVE-FS-"
    b[510:512] = b"\x55\xaa"
    return bytes(b)


def build_mbr_disk(parts: list[tuple[int, bytes]], start_lba: int = 2048) -> tuple[bytes, list[tuple[int, int]]]:
    """parts: [(MBR タイプ, パーティション内容)]。(ディスクイメージ, [(開始バイト, 長さ)])。"""
    mbr = bytearray(SECTOR)
    spans, lba, chunks = [], start_lba, []
    for i, (ptype, data) in enumerate(parts):
        secs = -(-len(data) // SECTOR)
        struct.pack_into("<B3sB3sII", mbr, 446 + 16 * i, 0, b"\xfe\xff\xff", ptype, b"\xfe\xff\xff", lba, secs)
        spans.append((lba * SECTOR, secs * SECTOR))
        chunks.append((lba * SECTOR, data))
        lba += secs + (-secs % 2048)
    mbr[510:512] = b"\x55\xaa"
    disk = bytearray(lba * SECTOR)
    disk[:SECTOR] = mbr
    for off, data in chunks:
        disk[off:off + len(data)] = data
    return bytes(disk), spans


class Reparse:
    """リパースポイント（ファイルならシンボリックリンク、フォルダならジャンクション相当）。"""

    def __init__(self, is_dir: bool = False, tag: int = 0xA000000C):
        self.is_dir, self.tag = is_dir, tag


class NtfsFile:
    """NTFS のファイル（$STANDARD_INFORMATION / $FILE_NAME の日時、ADS を指定できる）。"""

    def __init__(self, data: bytes, si: tuple | None = None, fn: tuple | None = None, ads: dict | None = None,
                 seq: int = 1):
        self.data, self.si, self.fn, self.ads, self.seq = data, si, fn, ads or {}, seq


_NTFS_REC = 4096
_NTFS_CL = 4096
_NTFS_EPOCH = 1714998896
FILETIME = (_NTFS_EPOCH + 11644473600) * 10_000_000


def _pad8(b: bytes) -> bytes:
    return b + b"\0" * (-len(b) % 8)


def _attr_res(atype: int, content: bytes, aid: int, name: str = "") -> bytes:
    nm = name.encode("utf-16-le")
    off = 24 + len(nm) if not nm else 24 + len(nm)
    off += -off % 8
    body = struct.pack("<IIBBHHHIHBB", atype, 0, 0, len(name), 24 if nm else 0, 0, aid, len(content), off, 0, 0)
    raw = _pad8(body + nm)
    raw = raw.ljust(off) + content
    raw = _pad8(raw)
    return raw[:4] + struct.pack("<I", len(raw)) + raw[8:]


def _attr_nonres(atype: int, lcn: int, nclusters: int, real: int, aid: int, name: str = "") -> bytes:
    nm = name.encode("utf-16-le")
    runs = bytes([0x44]) + struct.pack("<I", nclusters) + struct.pack("<i", lcn) + b"\0"
    run_off = 0x40 + len(nm)
    run_off += -run_off % 8
    hdr = struct.pack("<IIBBHHHQQHH4xQQQ", atype, 0, 1, len(name), 0x40 if nm else 0, 0, aid, 0, nclusters - 1,
                      run_off, 0, nclusters * _NTFS_CL, real, real)
    raw = (hdr + nm).ljust(run_off) + runs
    raw = _pad8(raw)
    return raw[:4] + struct.pack("<I", len(raw)) + raw[8:]


def _attr_runs(atype: int, runs: list[tuple[int, int | None]], real: int, aid: int, name: str = "") -> bytes:
    """runs: [(クラスタ数, LCN または None=スパース)]"""
    nm = name.encode("utf-16-le")
    enc, prev = b"", 0
    for n, lcn in runs:
        if lcn is None:
            enc += bytes([0x04]) + struct.pack("<I", n)
        else:
            enc += bytes([0x44]) + struct.pack("<I", n) + struct.pack("<i", lcn - prev)
            prev = lcn
    enc += b"\0"
    total = sum(n for n, _ in runs)
    run_off = 0x40 + len(nm)
    run_off += -run_off % 8
    hdr = struct.pack("<IIBBHHHQQHH4xQQQ", atype, 0, 1, len(name), 0x40 if nm else 0, 0, aid, 0, total - 1,
                      run_off, 0, total * _NTFS_CL, real, real)
    raw = _pad8((hdr + nm).ljust(run_off) + enc)
    return raw[:4] + struct.pack("<I", len(raw)) + raw[8:]


def _std_info(flags: int, times: tuple | None = None) -> bytes:
    t = times or (FILETIME,) * 4
    return struct.pack("<4QI12x", *t, flags) + b"\0" * 24


def _file_name(parent: int, name: str, size: int, flags: int, is_dir: bool, times: tuple | None = None) -> bytes:
    ns = 3 if (name.isascii() and len(name) <= 12) else 1
    t = times or (FILETIME,) * 4
    return (struct.pack("<Q4QQQIIBB", parent | (1 << 48), *t, 0, size,
                        flags | (0x10000000 if is_dir else 0), 0, len(name), ns) + name.encode("utf-16-le"))


def _record(num: int, attrs: list[bytes], in_use: bool, is_dir: bool, seq: int = 1) -> bytes:
    rec = bytearray(_NTFS_REC)
    n_usa = 1 + _NTFS_REC // 512
    first = 0x30 + n_usa * 2
    first += -first % 8
    body = b"".join(attrs) + struct.pack("<I", 0xFFFFFFFF) + b"\0" * 4
    used = first + len(body)
    assert used <= _NTFS_REC, (num, used)
    struct.pack_into("<4sHHQHHHHIIQHHI", rec, 0, b"FILE", 0x30, n_usa, 0, seq, 1, first, (1 if in_use else 0) | (2 if is_dir else 0),
                     used, _NTFS_REC, 0, 8, 0, num)
    rec[first:first + len(body)] = body
    for i in range(_NTFS_REC // 512):
        end = (i + 1) * 512
        struct.pack_into("<H", rec, 0x30 + 2 + i * 2, struct.unpack_from("<H", rec, end - 2)[0])
        struct.pack_into("<H", rec, end - 2, 0x0001)
    struct.pack_into("<H", rec, 0x30, 0x0001)
    return bytes(rec)


def _index_entry(ref: int, key: bytes, last: bool = False, seq: int = 1) -> bytes:
    if last:
        return struct.pack("<QHHBxxx", 0, 16, 0, 2)
    ln = 16 + len(key)
    ln += -ln % 8
    return (struct.pack("<QHHBxxx", ref | (seq << 48), ln, len(key), 0) + key).ljust(ln, b"\0")


def _index_root(entries: list[bytes]) -> bytes:
    ents = b"".join(entries) + _index_entry(0, b"", True)
    return (struct.pack("<IIIBxxx", 0x30, 1, 4096, 1)
            + struct.pack("<IIIBxxx", 16, 16 + len(ents), 16 + len(ents), 0) + ents)


_ATTRDEF_TYPES = [(0x10, "$STANDARD_INFORMATION"), (0x20, "$ATTRIBUTE_LIST"), (0x30, "$FILE_NAME"),
                  (0x40, "$OBJECT_ID"), (0x50, "$SECURITY_DESCRIPTOR"), (0x60, "$VOLUME_NAME"),
                  (0x70, "$VOLUME_INFORMATION"), (0x80, "$DATA"), (0x90, "$INDEX_ROOT"), (0xA0, "$INDEX_ALLOCATION"),
                  (0xB0, "$BITMAP"), (0xC0, "$REPARSE_POINT"), (0xD0, "$EA_INFORMATION"), (0xE0, "$EA"),
                  (0x100, "$LOGGED_UTILITY_STREAM")]
_SYSTEM_NAMES = ["$MFT", "$MFTMirr", "$LogFile", "$Volume", "$AttrDef", ".", "$Bitmap", "$Boot", "$BadClus", "$Secure",
                 "$UpCase", "$Extend"]


def build_ntfs(tree: dict, label: str = "NTFSTEST", total_clusters: int = 4096, logfile: bytes | None = None,
               usn: tuple[int, bytes] | None = None, mft_records: int = 32) -> bytes:
    """tree: {名前: bytes | NtfsFile | Deleted | Reparse | dict}。600 バイト超のファイルは非常駐データにする。
    ルートには $MFT などのシステムファイルのエントリを含める。
    logfile: $LogFile の中身。usn: ($Extend\\$UsnJrnl:$J の先頭スパースのクラスタ数, 続く実データ)。"""
    img = bytearray(total_clusters * _NTFS_CL)
    mft_lcn, mft_clusters = 4, max(32, mft_records)
    attrdef_lcn, bitmap_lcn = mft_lcn + mft_clusters, mft_lcn + mft_clusters + 1
    next_cl = [bitmap_lcn + 1]
    records: dict[int, bytes] = {}
    seqs: dict[int, int] = {}
    next_rec = [16]

    def data_attr(data: bytes, aid: int) -> bytes:
        if len(data) <= 600:
            return _attr_res(0x80, data, aid)
        n = -(-len(data) // _NTFS_CL)
        lcn = next_cl[0]
        next_cl[0] += n
        img[lcn * _NTFS_CL:lcn * _NTFS_CL + len(data)] = data
        return _attr_nonres(0x80, lcn, n, len(data), aid)

    def make_dir(num: int, parent: int, name: str, node: dict, reparse: Reparse | None = None, extra=()) -> None:
        entries = list(extra)
        for nm in node:
            val = node[nm]
            deleted = isinstance(val, Deleted)
            payload = val.data if deleted else val
            rnum = next_rec[0]
            next_rec[0] += 1
            if isinstance(payload, dict):
                make_dir(rnum, num, nm, payload)
                fn = _file_name(num, nm, 0, 0, True)
            elif isinstance(payload, Reparse) and payload.is_dir:
                make_dir(rnum, num, nm, {}, payload)
                fn = _file_name(num, nm, 0, 0x400, True)
            else:
                is_rp = isinstance(payload, Reparse)
                nf = payload if isinstance(payload, NtfsFile) else NtfsFile(b"target" if is_rp else payload)
                content = nf.data
                fl = 0x420 if is_rp else 0x20
                fn = _file_name(num, nm, len(content), fl & ~0, False, nf.fn)
                attrs = [_attr_res(0x10, _std_info(fl, nf.si), 0), _attr_res(0x30, fn, 1), data_attr(content, 2)]
                if is_rp:
                    attrs.append(_attr_res(0xC0, struct.pack("<IHH", payload.tag, 0, 0), 3))
                for i, (an, ad) in enumerate(nf.ads.items()):
                    attrs.append(_attr_res(0x80, ad, 4 + i, an))
                records[rnum] = _record(rnum, attrs, not deleted, False, nf.seq)
                seqs[rnum] = nf.seq
            if not deleted:
                entries.append((nm.upper(), _index_entry(rnum, fn, seq=seqs.get(rnum, 1))))
        entries.sort(key=lambda t: t[0])
        fl = 0x10000000 | (0x400 if reparse else 0)
        attrs = [_attr_res(0x10, _std_info(fl), 0),
                 _attr_res(0x30, _file_name(parent, name, 0, 0x400 if reparse else 0, True), 1),
                 _attr_res(0x90, _index_root([e for _, e in entries]), 2, "$I30")]
        if reparse:
            attrs.append(_attr_res(0xC0, struct.pack("<IHH", reparse.tag, 0, 0), 3))
        records[num] = _record(num, attrs, True, True)

    extra = []
    for i, nm in enumerate(_SYSTEM_NAMES):
        if i == 5:
            continue
        extra.append((nm.upper(), _index_entry(i, _file_name(5, nm, 0, 6, False))))
        si, fn = _attr_res(0x10, _std_info(6), 0), _attr_res(0x30, _file_name(5, nm, 0, 6, False), 1)
        if i == 0:
            attrs = [si, fn, _attr_nonres(0x80, mft_lcn, mft_clusters, mft_clusters * _NTFS_CL, 2)]
        elif i == 3:
            attrs = [si, fn, _attr_res(0x60, label.encode("utf-16-le"), 2),
                     _attr_res(0x70, struct.pack("<QBBH", 0, 3, 1, 0), 3), _attr_res(0x80, b"", 4)]
        elif i == 4:
            attrs = [si, fn, _attr_nonres(0x80, attrdef_lcn, 1, len(_ATTRDEF_TYPES) * 160, 2)]
        elif i == 6:
            attrs = [si, fn, _attr_nonres(0x80, bitmap_lcn, 1, total_clusters // 8, 2)]
        elif i == 2 and logfile is not None:
            attrs = [si, fn, data_attr(logfile, 2)]
        elif i == 11:
            ext = []
            if usn is not None:
                rnum = next_rec[0]
                next_rec[0] += 1
                sparse, jdata = usn
                n = -(-len(jdata) // _NTFS_CL)
                lcn = next_cl[0]
                next_cl[0] += n
                img[lcn * _NTFS_CL:lcn * _NTFS_CL + len(jdata)] = jdata
                ufn = _file_name(11, "$UsnJrnl", 0, 6, False)
                records[rnum] = _record(rnum, [_attr_res(0x10, _std_info(6), 0), _attr_res(0x30, ufn, 1),
                                               _attr_res(0x80, b"\0" * 32, 2, "$Max"),
                                               _attr_runs(0x80, [(sparse, None), (n, lcn)],
                                                          sparse * _NTFS_CL + len(jdata), 3, "$J")], True, False)
                ext.append(_index_entry(rnum, ufn))
            attrs = [si, fn, _attr_res(0x90, _index_root(ext), 2, "$I30")]
        else:
            attrs = [si, fn, _attr_res(0x80, b"", 2)]
        records[i] = _record(i, attrs, True, i == 11)
    make_dir(5, 5, ".", tree, extra=extra)

    ad = b"".join(struct.pack("<128sIIIIQQ", n.encode("utf-16-le"), t, 0, 0, 0, 0, -1 & (2 ** 64 - 1))
                  for t, n in _ATTRDEF_TYPES)
    img[attrdef_lcn * _NTFS_CL:attrdef_lcn * _NTFS_CL + len(ad)] = ad
    bm = bytearray(total_clusters // 8)
    for c in range(next_cl[0]):
        bm[c // 8] |= 1 << (c % 8)
    img[bitmap_lcn * _NTFS_CL:bitmap_lcn * _NTFS_CL + len(bm)] = bm
    for num, rec in records.items():
        off = mft_lcn * _NTFS_CL + num * _NTFS_REC
        img[off:off + _NTFS_REC] = rec

    boot = bytearray(512)
    boot[0:3] = b"\xeb\x52\x90"
    boot[3:11] = b"NTFS    "
    struct.pack_into("<HBH", boot, 11, 512, _NTFS_CL // 512, 0)
    boot[21] = 0xF8
    struct.pack_into("<HHI", boot, 24, 63, 255, 0)
    struct.pack_into("<IIQQQ", boot, 32, 0, 0x00800080, total_clusters * (_NTFS_CL // 512) - 1, mft_lcn, 2)
    boot[64] = 0xF4
    boot[68] = 0xF4
    struct.pack_into("<Q", boot, 72, 0x1122334455667788)
    boot[510:512] = b"\x55\xaa"
    img[0:512] = boot
    return bytes(img)


VSS_ID = bytes.fromhex("6b87083876c1484eb7ae04046e6cc752")
VSS_BLOCK = 0x4000


def fake_ntfs_head(size: int) -> bytearray:
    b = bytearray(size)
    b[0:3] = b"\xeb\x52\x90"
    b[3:11] = b"NTFS    "
    b[510:512] = b"\x55\xaa"
    return b


def _filetime(t) -> int:
    import datetime
    return (t - datetime.datetime(1601, 1, 1, tzinfo=datetime.timezone.utc)) // datetime.timedelta(microseconds=1) * 10


def add_vss(vol: bytearray, shadows: list[dict], catalog_at: int | None, store_at: int = 0, max_size: int = 0,
            version: int = 1, volume_id=None, storage_id=None) -> None:
    """libvshadow の資料どおりのヘッダー・カタログ・ストアの情報を vol に書き込む。catalog_at=None はカタログなし。
    shadows: [{"store", "shadow", "set" (uuid.UUID), "time" (aware datetime), "context", "attrs", "machine",
    "service", "allocated", "seq", "volume_size"}]"""
    import uuid
    vid = volume_id or uuid.UUID(int=0x11)
    h = bytearray(512)
    h[0:16] = VSS_ID
    struct.pack_into("<IIQQQQQ", h, 16, version, 1, 0x1E00, 0x1E00, 0, catalog_at or 0, max_size)
    h[64:80] = vid.bytes_le
    h[80:96] = (storage_id or vid).bytes_le
    vol[0x1E00:0x1E00 + 512] = h
    if catalog_at is None:
        return
    entries = []
    for i, s in enumerate(shadows):
        e2 = bytearray(128)
        struct.pack_into("<QQ", e2, 0, 2, s.get("volume_size", len(vol)))
        e2[16:32] = s["store"].bytes_le
        struct.pack_into("<QQQ", e2, 32, s.get("seq", i + 1), 0x440, _filetime(s["time"]))
        hdr_off = store_at + i * VSS_BLOCK
        e3 = bytearray(128)
        struct.pack_into("<QQ", e3, 0, 3, 0)
        e3[16:32] = s["store"].bytes_le
        struct.pack_into("<QQQQQQ", e3, 32, hdr_off, 0, 0, 0, s.get("allocated", 0), 0)
        entries += [e2, e3]
        info = bytearray(s["store"].bytes_le + s["shadow"].bytes_le + s["set"].bytes_le)
        info += struct.pack("<IIII", s.get("context", 0x0D), 0, s.get("attrs", 0x0042000D), 0)
        for txt in (s.get("machine", "PC01"), s.get("service", "PC01")):
            raw = txt.encode("utf-16-le")
            info += struct.pack("<H", len(raw)) + raw
        blk = bytearray(VSS_BLOCK)
        blk[0:16] = VSS_ID
        struct.pack_into("<IIQQQQ", blk, 16, 1, 4, 0, hdr_off, 0, len(info))
        blk[128:128 + len(info)] = info
        vol[hdr_off:hdr_off + VSS_BLOCK] = blk
    per = VSS_BLOCK // 128 - 1
    chunks = [entries[i:i + per] for i in range(0, len(entries), per)] or [[]]
    for n, chunk in enumerate(chunks):
        off = catalog_at + n * VSS_BLOCK
        blk = bytearray(VSS_BLOCK)
        blk[0:16] = VSS_ID
        nxt = catalog_at + (n + 1) * VSS_BLOCK if n + 1 < len(chunks) else 0
        struct.pack_into("<IIQQQ", blk, 16, 1, 2, n * VSS_BLOCK, off, nxt)
        for j, e in enumerate(chunk):
            blk[128 * (j + 1):128 * (j + 2)] = e
        vol[off:off + VSS_BLOCK] = blk
