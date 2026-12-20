"""生ディスク解析（rawfs）。管理者権限・実ディスク不要。純 Python で組み立てた FAT/NTFS イメージを MBR で包んで使う。"""
import ctypes
import os

import pytest

from fsimages import Deleted, Reparse, build_fat, build_mbr_disk, build_ntfs, fake_bitlocker
from simager.device import layout as lo
from simager.device import rawfs

FAT_TREE = {
    "readme.txt": b"hello",
    "日本語フォルダ": {"メモ.txt": "こんにちは".encode("utf-8"), "big.bin": bytes(range(256)) * 100, "中": {"深い.txt": b"deep"}},
    "消した文書.txt": Deleted(b"deleted data"),
    "LongFileName_Example.txt": b"x",
}
NTFS_TREE = {
    "readme.txt": b"hello ntfs",
    "日本語フォルダ": {"メモ.txt": "こんにちは".encode("utf-8"), "big.bin": bytes(range(256)) * 100},
    "消した.txt": Deleted(b"deleted data"),
    "link.lnk": Reparse(),
    "junction": Reparse(True),
}


def write_disk(tmp_path, parts, name="disk.img"):
    data, spans = build_mbr_disk(parts)
    p = tmp_path / name
    p.write_bytes(data)
    return str(p), spans


def names(entries):
    return {e.name: e for e in entries}


@pytest.fixture(params=[False, True], ids=["FAT16", "FAT32"])
def fat_disk(request, tmp_path):
    fat32 = request.param
    path, spans = write_disk(tmp_path, [(0x0C if fat32 else 0x0E, build_fat(FAT_TREE, fat32)),
                                        (0x07, fake_bitlocker()), (0x83, bytes(1 << 20))])
    r = rawfs.ImageReader(path)
    yield r, spans, "FAT32" if fat32 else "FAT16"
    r.close()


@pytest.fixture
def ntfs_disk(tmp_path):
    path, spans = write_disk(tmp_path, [(0x07, build_ntfs(NTFS_TREE))])
    r = rawfs.ImageReader(path)
    yield r, spans
    r.close()


def test_reader_caches_blocks_and_clamps(tmp_path):
    p = tmp_path / "a.bin"
    p.write_bytes(bytes(range(256)) * 1024)
    r = rawfs.ImageReader(str(p))
    assert r.read(10, 5) == bytes(range(10, 15))
    assert r.raw_reads == 1
    assert r.read(100, 20) == bytes((100 + i) % 256 for i in range(20)) and r.raw_reads == 1
    assert r.read(r.size - 4, 100) == bytes([252, 253, 254, 255]) and r.read(r.size + 10, 5) == b"" and r.read(-1, 5) == b""
    r.close()
    with pytest.raises(rawfs.RawFsError) as ei:
        r.read(0, 1)
    assert ei.value.kind == "closed"


def test_reader_cache_is_bounded(tmp_path):
    p = tmp_path / "big.bin"
    p.write_bytes(b"\0" * (rawfs.BLOCK * (rawfs.CACHE_BLOCKS + 10)))
    r = rawfs.ImageReader(str(p))
    for i in range(rawfs.CACHE_BLOCKS + 10):
        r.read(i * rawfs.BLOCK, 1)
    assert len(r._cache) == rawfs.CACHE_BLOCKS
    r.close()


def test_detect_fs_signatures(tmp_path):
    assert rawfs.detect_fs(build_fat({}, False)[:2048]) == "FAT16"
    assert rawfs.detect_fs(build_fat({}, True)[:2048]) == "FAT32"
    assert rawfs.detect_fs(build_ntfs({})[:2048]) == "NTFS"
    assert rawfs.detect_fs(fake_bitlocker()[:2048]) == "BitLocker"
    ex = bytearray(2048)
    ex[3:11] = b"EXFAT   "
    assert rawfs.detect_fs(bytes(ex)) == "exFAT"
    ext = bytearray(2048)
    ext[1080:1082] = b"\x53\xef"
    assert rawfs.detect_fs(bytes(ext)) == "ext2/3/4"
    assert rawfs.detect_fs(bytes(2048)) == "" and rawfs.detect_fs(b"") == ""


def test_partitions_from_tsk_without_windows_layout(fat_disk):
    r, spans, fat = fat_disk
    parts = rawfs.describe_partitions(r)
    assert [(p.offset, p.length) for p in parts] == spans
    assert [p.fs for p in parts] == [fat, "BitLocker", ""]
    assert [p.number for p in parts] == [1, 2, 3]
    assert fat in parts[0].caption and "パーティション 1" in parts[0].caption and "(ドライブレターなし)" in parts[0].caption


def test_partitions_from_windows_layout_with_drive_letters(fat_disk):
    from simager.device.enumerate import VolumeInfo
    r, spans, fat = fat_disk
    lay = {"style": "MBR", "partitions": [
        {"style": "MBR", "offset": 0, "length": 5 << 30, "number": 0, "mbr_type": 0x0F},
        {"style": "MBR", "offset": spans[0][0], "length": spans[0][1], "number": 1, "mbr_type": 0x0E},
        {"style": "MBR", "offset": spans[1][0], "length": spans[1][1], "number": 2, "mbr_type": 0x07},
        {"style": "MBR", "offset": spans[2][0], "length": spans[2][1], "number": 3, "mbr_type": 0x83}]}
    v = VolumeInfo(guid_path="x", mount_points=["E:\\"], label="証拠", filesystem="FAT",
                   extents=[{"disk_number": 7, "offset": spans[0][0], "length": spans[0][1]}], disk_numbers=[7])
    parts = rawfs.describe_partitions(r, lay, [v], 7)
    assert len(parts) == 3 and parts[0].letters == ["E:\\"] and parts[0].volume_label == "証拠"
    assert "E:\\" in parts[0].caption and "証拠" in parts[0].caption and "FAT" in parts[0].caption
    assert parts[1].letters == [] and "(ドライブレターなし)" in parts[1].caption and "[BitLocker]" in parts[1].caption
    assert [p.number for p in parts] == [1, 2, 3]


def test_whole_disk_filesystem_without_partition_table(tmp_path):
    p = tmp_path / "flat.img"
    p.write_bytes(build_fat(FAT_TREE))
    r = rawfs.ImageReader(str(p))
    parts = rawfs.describe_partitions(r)
    assert len(parts) == 1 and parts[0].offset == 0 and parts[0].fs == "FAT16" and "ディスク全体" in parts[0].caption
    r.close()


def test_fat_lazy_listing_japanese_deleted_and_read(fat_disk):
    r, spans, fat = fat_disk
    fs = rawfs.DiskSession(r, rawfs.describe_partitions(r)).fs_for(rawfs.describe_partitions(r)[0])
    assert fs.fs_type == fat
    before = r.raw_reads
    root, total = fs.list_dir()
    d = names(root)
    assert total == len(root)
    assert {"readme.txt", "日本語フォルダ", "消した文書.txt", "LongFileName_Example.txt"} <= set(d)
    assert "$OrphanFiles" in d and "$MBR" in d
    assert d["日本語フォルダ"].is_dir and d["日本語フォルダ"].expandable and d["日本語フォルダ"].size is None
    assert d["readme.txt"].size == 5 and not d["readme.txt"].deleted and d["readme.txt"].kind == "file"
    assert d["消した文書.txt"].deleted and not d["readme.txt"].deleted
    assert d["readme.txt"].mtime_str == "2024-05-06 12:34:56"
    assert r.raw_reads - before < 40
    assert not any(e.name == "メモ.txt" for e in root)
    sub, _ = fs.list_dir(d["日本語フォルダ"])
    s = names(sub)
    assert set(s) == {"メモ.txt", "big.bin", "中"}
    assert s["メモ.txt"].path == "/日本語フォルダ/メモ.txt"
    deep, _ = fs.list_dir(s["中"])
    assert [e.name for e in deep] == ["深い.txt"]
    assert fs.list_dir("/日本語フォルダ")[1] == 3 and fs.list_dir(s["中"].inode)[1] == 1
    assert fs.read_file(s["メモ.txt"], 0, 1000).decode("utf-8") == "こんにちは"
    assert fs.read_file(s["big.bin"], 300, 10) == bytes(range(44, 54))
    assert fs.read_file(d["消した文書.txt"], 0, 100) == b"deleted data"


def test_read_file_never_exceeds_size_or_request(fat_disk):
    r, spans, fat = fat_disk
    part = rawfs.describe_partitions(r)[0]
    fs = rawfs.DiskSession(r, [part]).fs_for(part)
    root, _ = fs.list_dir()
    big = names(fs.list_dir(names(root)["日本語フォルダ"])[0])["big.bin"]
    assert len(fs.read_file(big, 0, 1 << 30)) == 25600
    assert len(fs.read_file(big, 0, 4096)) == 4096 and fs.read_file(big, 25600, 10) == b"" and fs.read_file(big, 0, 0) == b""
    assert big.read_head(64) == bytes(range(64))
    assert fs.read_file(names(root)["日本語フォルダ"], 0, 100) == b""


def test_listing_cap_and_cancel(tmp_path):
    tree = {f"f{i:03d}.txt": b"x" for i in range(40)}
    p = tmp_path / "many.img"
    p.write_bytes(build_fat(tree))
    r = rawfs.ImageReader(str(p))
    fs = rawfs.RawFs(r, 0)
    got, total = fs.list_dir(cap=10)
    assert len(got) == 10 and total >= 40
    assert [(not e.is_dir, e.name.lower()) for e in got] == sorted((not e.is_dir, e.name.lower()) for e in got)
    got, total = fs.list_dir(cancelled=lambda: True)
    assert got == []
    r.close()


def test_ntfs_system_files_deleted_links_and_reads(ntfs_disk):
    r, spans = ntfs_disk
    parts = rawfs.describe_partitions(r)
    assert [p.fs for p in parts] == ["NTFS"]
    fs = rawfs.DiskSession(r, parts).fs_for(parts[0])
    assert fs.fs_type == "NTFS"
    root, _ = fs.list_dir()
    d = names(root)
    assert {"$MFT", "$Bitmap", "$Volume", "$Extend", "$OrphanFiles", "readme.txt", "日本語フォルダ"} <= set(d)
    assert d["$MFT"].size == 32 * 4096 and d["$MFT"].kind == "file"
    assert d["消した.txt"].deleted and d["消した.txt"].size == 12 and fs.read_file(d["消した.txt"], 0, 99) == b"deleted data"
    assert not d["readme.txt"].deleted and fs.read_file(d["readme.txt"], 0, 99) == b"hello ntfs"
    assert d["link.lnk"].is_link and d["link.lnk"].kind == "link" and not d["link.lnk"].expandable
    assert d["junction"].is_link and d["junction"].is_dir and not d["junction"].expandable
    assert d["日本語フォルダ"].kind == "dir" and d["日本語フォルダ"].expandable
    sub, _ = fs.list_dir(d["日本語フォルダ"])
    s = names(sub)
    assert set(s) == {"メモ.txt", "big.bin"}
    assert fs.read_file(s["big.bin"], 4090, 20) == bytes((4090 + i) % 256 for i in range(20))
    assert len(fs.read_file(s["big.bin"], 0, 1 << 20)) == 25600
    assert s["メモ.txt"].mtime_str


def test_bitlocker_is_reported_not_read(fat_disk):
    r, spans, fat = fat_disk
    parts = rawfs.describe_partitions(r)
    sess = rawfs.DiskSession(r, parts)
    with pytest.raises(rawfs.RawFsError) as ei:
        sess.fs_for(parts[1])
    assert ei.value.kind == "bitlocker" and str(ei.value) == "BitLocker で暗号化されているため表示できません"


def test_unknown_filesystem_is_reported(fat_disk):
    r, spans, fat = fat_disk
    parts = rawfs.describe_partitions(r)
    with pytest.raises(rawfs.RawFsError) as ei:
        rawfs.DiskSession(r, parts).fs_for(parts[2])
    assert ei.value.kind == "unsupported" and "ファイルシステムを認識できません" in str(ei.value)


def test_access_denied_message(monkeypatch):
    from simager.engine import reader as rd
    from simager.winapi import kernel as k

    def deny(*a, **kw):
        raise k.WinError(5, "CreateFileW(read)")
    monkeypatch.setattr(rd, "open_device", deny)
    with pytest.raises(rawfs.RawFsError) as ei:
        rawfs.DeviceReader(r"\\.\PhysicalDrive9")
    assert ei.value.kind == "admin" and str(ei.value) == "管理者権限が必要です（ディスクを直接読み取るため）"
    with pytest.raises(rawfs.RawFsError) as ei:
        rawfs.open_session(9)
    assert ei.value.kind == "admin"
    monkeypatch.setattr(rd, "open_device", lambda *a, **kw: (_ for _ in ()).throw(k.WinError(2, "CreateFileW(read)")))
    with pytest.raises(rawfs.RawFsError) as ei:
        rawfs.DeviceReader(r"\\.\PhysicalDrive9")
    assert ei.value.kind == "io" and "ディスクを開けません" in str(ei.value)


def test_device_reader_aligned_reads_through_source(tmp_path, monkeypatch):
    """DeviceReader の読み取り経路（AlignedBuffer + Source.read_sync）を、ファイルを装って検証する。"""
    from simager.engine import reader as rd
    path, spans = write_disk(tmp_path, [(0x0E, build_fat(FAT_TREE))])
    monkeypatch.setattr(rd, "open_device", lambda p, kind, no_buffering=False: rd.open_image_files([path]))
    r = rawfs.DeviceReader(path)
    assert r.size == os.path.getsize(path) and r.sector_size == 512
    assert r.read(510, 4) == b"\x55\xaa" + bytes(2)
    fs = rawfs.RawFs(r, spans[0][0])
    assert "readme.txt" in names(fs.list_dir()[0])
    r.close()
    assert r.closed


def test_read_error_midway_becomes_rawfs_error(tmp_path):
    p = tmp_path / "f.img"
    p.write_bytes(build_fat({"filler.bin": b"x" * 3_000_000, "far.txt": b"far data"}))

    class Flaky(rawfs.ImageReader):
        fail = False

        def _fetch(self, offset, length):
            if self.fail:
                raise OSError(1117, "I/O デバイスエラー")
            return super()._fetch(offset, length)

    r = Flaky(str(p))
    fs = rawfs.RawFs(r, 0)
    far = names(fs.list_dir()[0])["far.txt"]
    r.fail = True
    r._cache.clear()
    with pytest.raises(rawfs.RawFsError) as ei:
        fs.read_file(far, 0, 100)
    assert ei.value.kind == "io" and "読み取れません" in str(ei.value)
    r.fail = False
    assert fs.read_file(far, 0, 100) == b"far data"
    r.close()


def test_open_session_with_region_and_layout(tmp_path, monkeypatch):
    path, spans = write_disk(tmp_path, [(0x0E, build_fat(FAT_TREE)), (0x07, build_ntfs(NTFS_TREE))])
    monkeypatch.setattr(rawfs, "DeviceReader", lambda p, kind="disk": rawfs.ImageReader(path))
    monkeypatch.setattr(lo, "query_layout", lambda n: {"style": "MBR", "partitions": [
        {"style": "MBR", "offset": o, "length": ln, "number": i + 1, "mbr_type": t}
        for i, ((o, ln), t) in enumerate(zip(spans, (0x0E, 0x07)))]})
    s = rawfs.open_session(5)
    assert [(p.number, p.fs) for p in s.partitions] == [(1, "FAT16"), (2, "NTFS")]
    s.close()
    s = rawfs.open_session(5, region=spans[1])
    assert len(s.partitions) == 1 and s.partitions[0].fs == "NTFS" and s.partitions[0].offset == spans[1][0]
    assert "readme.txt" in names(s.fs_for(s.partitions[0]).list_dir()[0])
    s.close()
    assert s.reader.closed


@pytest.mark.skipif(not os.name == "nt" or ctypes.windll.shell32.IsUserAnAdmin(), reason="管理者では拒否されない")
def test_real_disk_without_admin_is_refused_cleanly():
    with pytest.raises(rawfs.RawFsError) as ei:
        rawfs.open_session(0)
    assert ei.value.kind in ("admin", "io")
    if ei.value.kind == "admin":
        assert str(ei.value) == rawfs.ADMIN_MSG


VOL_PATH = r"\?\Volume{abc}"


def decrypted_volume(tmp_path, monkeypatch, opened):
    img = tmp_path / "plain_ntfs.img"
    img.write_bytes(build_ntfs(NTFS_TREE))
    readers = []

    def make(p, kind="disk"):
        opened.append((p, kind))
        r = rawfs.ImageReader(str(img))
        readers.append(r)
        return r

    monkeypatch.setattr(rawfs, "DeviceReader", make)
    return readers


def bl_volume(offset, length, **bl):
    from simager.device.enumerate import VolumeInfo
    return VolumeInfo(guid_path=VOL_PATH + "\\", mount_points=["D:\\"], label="暗号", filesystem="NTFS",
                      extents=[{"disk_number": 4, "offset": offset, "length": length}], disk_numbers=[4], bitlocker=bl)


def test_open_session_with_decrypted_volume_path(tmp_path, monkeypatch):
    opened = []
    readers = decrypted_volume(tmp_path, monkeypatch, opened)
    v = bl_volume(0, 1, encrypted=True, locked=False)
    assert v.device_path == VOL_PATH
    s = rawfs.open_session(volume_path=v.device_path, volumes=[v])
    assert opened == [(VOL_PATH, "volume")]
    assert len(s.partitions) == 1 and s.partitions[0].decrypted and s.partitions[0].fs == "NTFS"
    assert "復号" in s.partitions[0].caption and "D:\\" in s.partitions[0].caption
    assert "readme.txt" in names(s.fs_for(s.partitions[0]).list_dir()[0])
    s.close()
    assert readers[0].closed


@pytest.fixture
def bitlocker_disk(tmp_path, monkeypatch):
    path, spans = write_disk(tmp_path, [(0x07, fake_bitlocker()), (0x83, bytes(1 << 20))])
    opened = []
    vol_readers = decrypted_volume(tmp_path, monkeypatch, opened)
    r = rawfs.ImageReader(path)
    yield r, spans, opened, vol_readers
    r.close()


def test_whole_disk_unlocked_bitlocker_reads_through_volume(bitlocker_disk):
    r, spans, opened, vol_readers = bitlocker_disk
    v = bl_volume(*spans[0], encrypted=True, locked=False)
    parts = rawfs.describe_partitions(r, None, [v], 4)
    assert parts[0].fs == "BitLocker" and parts[0].volume_path == VOL_PATH and parts[0].decrypted
    assert "復号" in parts[0].caption and "復号" not in parts[1].caption
    sess = rawfs.DiskSession(r, parts)
    fs = sess.fs_for(parts[0])
    assert "readme.txt" in names(fs.list_dir()[0])
    assert sess.fs_for(parts[0]) is fs and opened == [(VOL_PATH, "volume")]
    sess.close()
    assert vol_readers[0].closed and r.closed


def test_whole_disk_locked_or_unmatched_bitlocker_is_refused(bitlocker_disk):
    r, spans, opened, vol_readers = bitlocker_disk
    locked = bl_volume(*spans[0], encrypted=True, locked=True)
    parts = rawfs.describe_partitions(r, None, [locked], 4)
    assert parts[0].volume_path == "" and not parts[0].decrypted and parts[0].locked
    with pytest.raises(rawfs.RawFsError) as ei:
        rawfs.DiskSession(r, parts).fs_for(parts[0])
    assert ei.value.kind == "bitlocker" and str(ei.value) == rawfs.BITLOCKER_LOCKED_MSG and "ロック" in str(ei.value)
    other = bl_volume(spans[0][0] + 512, 1, encrypted=True, locked=False)
    wrong_disk = bl_volume(*spans[0], encrypted=True, locked=False)
    wrong_disk.extents[0]["disk_number"] = 9
    for vols in ([other], [wrong_disk], [], None):
        parts = rawfs.describe_partitions(r, None, vols, 4)
        assert parts[0].volume_path == "" and not parts[0].locked
        with pytest.raises(rawfs.RawFsError) as ei:
            rawfs.DiskSession(r, parts).fs_for(parts[0])
        assert str(ei.value) == rawfs.BITLOCKER_MSG
    assert opened == []


def test_region_session_marks_locked_bitlocker(bitlocker_disk, monkeypatch):
    r, spans, opened, vol_readers = bitlocker_disk
    monkeypatch.setattr(rawfs, "DeviceReader", lambda p, kind="disk": r)
    v = bl_volume(*spans[0], encrypted=True, locked=True)
    s = rawfs.open_session(4, volumes=[v], region=spans[0])
    assert s.partitions[0].fs == "BitLocker" and s.partitions[0].locked
    with pytest.raises(rawfs.RawFsError) as ei:
        s.fs_for(s.partitions[0])
    assert str(ei.value) == rawfs.BITLOCKER_LOCKED_MSG
    s.close()


def test_large_reads_skip_the_block_cache(tmp_path):
    data = os.urandom((9 << 20) + 333)
    p = tmp_path / "big.img"
    p.write_bytes(data)
    r = rawfs.ImageReader(str(p))
    try:
        got = r.read(12345, (8 << 20) + 7)
        assert got == data[12345:12345 + (8 << 20) + 7]
        assert r.raw_reads == 3 and not r._cache
        assert r.read(len(data) - 100, 2 << 20) == data[-100:]
        assert r.read(100, 50) == data[100:150] and r.raw_reads == 5
    finally:
        r.close()


def test_a_bitlocker_to_go_header_is_not_taken_for_fat32():
    from simager.device.bitlocker_fve import TOGO_GUID
    head = bytearray(build_fat({}, True)[:2048])
    assert rawfs.detect_fs(bytes(head)) == "FAT32"
    head[3:11] = b"MSWIN4.1"
    head[0x1A8:0x1B8] = TOGO_GUID
    assert rawfs.detect_fs(bytes(head)) == "BitLocker"
