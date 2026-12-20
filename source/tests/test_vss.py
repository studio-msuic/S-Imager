"""VSS 情報の解析。libvshadow の資料どおりに組み立てた偽ボリュームを使う（管理者権限・実ディスク不要）。"""
import datetime
import uuid

import pytest

from fsimages import add_vss, build_mbr_disk, fake_bitlocker, fake_ntfs_head
from simager.device import layout as lay
from simager.device import rawfs, vss

MiB = 1 << 20
UTC = datetime.timezone.utc


def shadow(i, **kw):
    d = {"store": uuid.UUID(int=0x1000 + i), "shadow": uuid.UUID(int=0x2000 + i), "set": uuid.UUID(int=0x3000 + i),
         "time": datetime.datetime(2026, 10, 1 + i % 28, 3, 4, 5, tzinfo=UTC), "allocated": (i + 1) * MiB}
    d.update(kw)
    return d


def reader_of(vol: bytes):
    return lambda o, n: bytes(vol[o:o + n])


def test_no_header_means_no_vss():
    vol = fake_ntfs_head(MiB)
    res = vss.read_volume(reader_of(vol), len(vol), "C:")
    assert res.status == "no_vss" and res.message == vss.NO_VSS_MSG and res.shadows == []


def test_header_without_catalog():
    vol = fake_ntfs_head(MiB)
    add_vss(vol, [], None, max_size=5 * MiB, version=2)
    res = vss.read_volume(reader_of(vol), len(vol))
    assert res.status == "none" and res.message == vss.NO_SHADOWS_MSG
    assert res.version == 2 and res.max_size == 5 * MiB and res.volume_id == "{00000000-0000-0000-0000-000000000011}"
    assert not res.other_storage


def test_shadows_are_listed_oldest_first_with_all_fields():
    vol = fake_ntfs_head(4 * MiB)
    late = shadow(1, time=datetime.datetime(2026, 10, 20, 1, 2, 3, 456789, tzinfo=UTC), context=0x0D,
                  attrs=0x0042000D, machine="証拠PC-01", service="SRV.example.local", seq=7)
    early = shadow(2, time=datetime.datetime(2025, 1, 2, 3, 4, 5, tzinfo=UTC), context=0x09, attrs=0x00020019, seq=3)
    add_vss(vol, [late, early], 2 * MiB, store_at=3 * MiB)
    res = vss.read_volume(reader_of(vol), len(vol), "C:")
    assert res.status == "shadows" and res.message == "シャドウコピー 2 個"
    a, b = res.shadows
    assert (a.number, b.number) == (1, 2)
    assert a.shadow_id == "{" + str(early["shadow"]) + "}" and a.creation_time == early["time"]
    assert b.shadow_id == "{" + str(late["shadow"]) + "}" and b.set_id == "{" + str(late["set"]) + "}"
    assert b.store_id == "{" + str(late["store"]) + "}" and b.sequence == 7
    assert b.creation_time == datetime.datetime(2026, 10, 20, 1, 2, 3, 456789, tzinfo=UTC)
    assert b.originating_machine == "証拠PC-01" and b.service_machine == "SRV.example.local"
    assert b.allocated_size == 2 * MiB and b.volume_size == len(vol)
    assert vss.context_text(b.context) == "ClientAccessibleWriters" and vss.context_text(a.context) == "ApplicationRollback"
    assert vss.attribute_names(b.attributes) == ["Persistent", "Client-accessible", "No auto release", "Differential",
                                                 "Auto recovered"]
    assert vss.attribute_names(a.attributes) == ["Persistent", "No auto release", "No writers", "Differential"]
    assert vss.utc_time(b.creation_time) == "2026-10-20 01:02:03 UTC"


def test_unknown_values_are_shown_as_hex():
    assert vss.context_text(0x42) == "0x00000042"
    assert vss.attribute_names(0x80000001) == ["Persistent", "0x80000000"]
    assert vss.attribute_names(None) == [] and vss.context_text(None) == ""


def test_catalog_spanning_several_blocks():
    vol = fake_ntfs_head(8 * MiB)
    many = [shadow(i) for i in range(70)]
    add_vss(vol, many, 1 * MiB, store_at=2 * MiB)
    res = vss.read_volume(reader_of(vol), len(vol))
    assert len(res.shadows) == 70 and all(s.shadow_id and s.originating_machine == "PC01" for s in res.shadows)
    assert {s.store_id for s in res.shadows} == {"{" + str(d["store"]) + "}" for d in many}


def test_catalog_loop_and_out_of_range_do_not_hang():
    vol = fake_ntfs_head(2 * MiB)
    add_vss(vol, [shadow(0)], 1 * MiB, store_at=1 * MiB + 0x4000)
    vol[1 * MiB + 40:1 * MiB + 48] = (1 * MiB).to_bytes(8, "little")
    assert len(vss.read_volume(reader_of(vol), len(vol)).shadows) == 1
    vol[0x1E00 + 48:0x1E00 + 56] = (len(vol) - 100).to_bytes(8, "little")
    res = vss.read_volume(reader_of(vol), len(vol))
    assert res.status == "error" and res.message == vss.BROKEN_MSG


def test_store_header_unreadable_keeps_catalog_values():
    vol = fake_ntfs_head(2 * MiB)
    add_vss(vol, [shadow(0)], 1 * MiB, store_at=1 * MiB + 0x4000)
    vol[1 * MiB + 0x4000:1 * MiB + 0x4010] = bytes(16)
    s = vss.read_volume(reader_of(vol), len(vol)).shadows[0]
    assert s.creation_time is not None and s.shadow_id == "" and s.note == "ストアの情報を読み取れません"


def test_store_header_read_short_does_not_stop_the_listing():
    vol = fake_ntfs_head(2 * MiB)
    store = 1 * MiB + 0x4000
    add_vss(vol, [shadow(0)], 1 * MiB, store_at=store)
    full = reader_of(vol)
    short = lambda o, n: full(o, n)[:150] if o == store else full(o, n)      # a device that returns a short read
    s = vss.read_volume(short, len(vol)).shadows[0]
    assert s.creation_time is not None and s.shadow_id == "" and s.note == "ストアの情報を読み取れません"


def test_other_storage_volume_is_reported():
    vol = fake_ntfs_head(MiB)
    add_vss(vol, [], None, volume_id=uuid.UUID(int=1), storage_id=uuid.UUID(int=2))
    res = vss.read_volume(reader_of(vol), len(vol))
    assert res.other_storage and any("別のボリューム" in line for line in vss.volume_lines(res))


@pytest.fixture
def fake_disk(tmp_path, monkeypatch):
    ntfs = fake_ntfs_head(4 * MiB)
    add_vss(ntfs, [shadow(0), shadow(1)], 2 * MiB, store_at=3 * MiB)
    data, spans = build_mbr_disk([(0x07, bytes(ntfs)), (0x07, fake_bitlocker()), (0x0E, bytes(MiB))])
    path = tmp_path / "disk.img"
    path.write_bytes(data)
    opened = []

    def make_reader(p, kind="disk"):
        opened.append((p, kind))
        return rawfs.ImageReader(str(path))

    monkeypatch.setattr(rawfs, "DeviceReader", make_reader)
    monkeypatch.setattr(lay, "query_layout", lambda n: {
        "style": "MBR", "disk_size": len(data), "partitions": [
            {"style": "MBR", "offset": o, "length": ln, "number": i + 1, "mbr_type": 7} for i, (o, ln) in enumerate(spans)]})
    return type("Disk", (), {"spans": spans, "opened": opened})


def test_scan_whole_disk(fake_disk):
    res = vss.scan({"disk_number": 5})
    assert [r.status for r in res] == ["shadows", "unsupported", "unsupported"]
    assert len(res[0].shadows) == 2 and "パーティション 1" in res[0].caption and "NTFS" in res[0].caption
    assert res[1].message == rawfs.BITLOCKER_MSG and res[2].message == vss.NOT_NTFS_MSG
    assert fake_disk.opened == [(r"\\.\PhysicalDrive5", "disk")]
    rows = vss.csv_rows(res)
    assert len(rows) == 2 and len(rows[0]) == len(vss.CSV_HEADERS) and rows[0][6] == "ClientAccessibleWriters"
    res[0].shadows[0].note = "=cmd|' /C calc'!A0"
    assert vss.csv_rows(res)[0][-1] == "'=cmd|' /C calc'!A0"
    text = vss.text_report(res)
    assert "シャドウ コピー ID: {00000000-0000-0000-0000-000000002000}" in text and "元のコンピューター: PC01" in text


def test_scan_single_volume_region(fake_disk):
    o, ln = fake_disk.spans[0]
    res = vss.scan({"disk_number": 5, "region": (o, ln)})
    assert len(res) == 1 and len(res[0].shadows) == 2


def test_scan_decrypted_bitlocker_volume_reads_volume_device(fake_disk, tmp_path, monkeypatch):
    ntfs = fake_ntfs_head(4 * MiB)
    add_vss(ntfs, [shadow(5)], 2 * MiB, store_at=3 * MiB)
    vpath = tmp_path / "decrypted.img"
    vpath.write_bytes(bytes(ntfs))
    monkeypatch.setattr(rawfs, "DeviceReader", lambda p, kind="disk": rawfs.ImageReader(str(vpath)))
    res = vss.scan({"volume_path": r"\\?\Volume{x}", "volumes": []})
    assert len(res) == 1 and res[0].shadows[0].shadow_id == "{" + str(uuid.UUID(int=0x2005)) + "}"


def _vol(extents, bitlocker=None, letters=(), label="", guid="{00000000-0000-0000-0000-0000000000aa}"):
    from types import SimpleNamespace
    return SimpleNamespace(extents=extents, bitlocker=bitlocker or {}, mount_points=[f"{x}\\" for x in letters],
                           label=label, guid_path=rf"\\?\Volume{guid}" + "\\", device_path=rf"\\?\Volume{guid}")


def test_volume_counts_from_disk_sectors(tmp_path, monkeypatch):
    ntfs = fake_ntfs_head(4 * MiB)
    add_vss(ntfs, [shadow(1), shadow(2), shadow(3)], 2 * MiB, store_at=3 * MiB)
    empty = fake_ntfs_head(2 * MiB)
    fat = bytearray(2 * MiB)
    fat[0:3], fat[54:62], fat[510:512] = b"\xeb\x3c\x90", b"FAT16   ", b"\x55\xaa"
    disk, spans = build_mbr_disk([(0x07, bytes(ntfs)), (0x07, bytes(empty)), (0x06, bytes(fat))])
    img = tmp_path / "disk.img"
    img.write_bytes(disk)
    bl = fake_ntfs_head(4 * MiB)
    add_vss(bl, [shadow(5)], 2 * MiB, store_at=3 * MiB)
    blimg = tmp_path / "bl.img"
    blimg.write_bytes(bytes(bl))
    opened = []

    def reader(path, kind):
        opened.append((path, kind))
        return rawfs.ImageReader(str(blimg if kind == "volume" else img))

    monkeypatch.setattr(vss.rawfs, "DeviceReader", reader)
    ext = [[{"disk_number": 0, "offset": o, "length": n}] for o, n in spans]
    vols = [_vol(ext[0], letters=["C:"]), _vol(ext[1], letters=["D:"]), _vol(ext[2], label="FATVOL"),
            _vol([], {"encrypted": True, "locked": False}, letters=["E:"]),
            _vol([], {"encrypted": True, "locked": True}, letters=["F:"]),
            _vol(ext[0] + ext[1], letters=["G:"])]
    vss.volume_counts(vols, True)
    assert [v.vss["count"] for v in vols] == [3, 0, None, 1, None, None]
    assert vols[0].vss["text"] == "3 個" and vols[1].vss["text"] == "なし" and vols[2].vss["text"] == vss.NOT_NTFS_MSG
    assert "ロック中" in vols[4].vss["text"] and "複数" in vols[5].vss["text"]
    assert opened == [(r"\\.\PhysicalDrive0", "disk"), (vols[3].device_path, "volume")]
    assert vss.disk_summary(vols[:3]) == "C: 3 個"
    assert vss.disk_summary(vols[1:3]) == "なし"
    assert vss.disk_summary([vols[4], vols[1]]) == vols[4].vss["text"]
    assert vss.disk_summary([]) == "-"


def test_volume_counts_need_admin_and_report_errors(monkeypatch):
    vols = [_vol([{"disk_number": 3, "offset": 0, "length": MiB}], letters=["C:"])]
    vss.volume_counts(vols, False)
    assert vols[0].vss == {"count": None, "text": "要管理者権限"}

    def denied(path, kind):
        raise rawfs.RawFsError(rawfs.ADMIN_MSG, "admin")

    monkeypatch.setattr(vss.rawfs, "DeviceReader", denied)
    vss.volume_counts(vols, True)
    assert vols[0].vss["count"] is None and rawfs.ADMIN_MSG in vols[0].vss["text"]
    assert vss.volume_name(_vol([], label="SYSTEM")) == "SYSTEM"
