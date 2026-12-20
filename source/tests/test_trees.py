"""確認用ツリー（SourceTree / DiskTree）とディスク構成ヘルパー。オフスクリーンで実行する。"""
import os
import subprocess
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtTest import QTest  # noqa: E402

from simager.device import layout as lay  # noqa: E402
from simager.device.enumerate import DiskInfo, VolumeInfo  # noqa: E402
from simager.winapi import fileinfo as fi  # noqa: E402

MiB = 1 << 20


@pytest.fixture(scope="module")
def qapp():
    yield QtW.QApplication.instance() or QtW.QApplication([])


def wait_for(cond, timeout=15.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QtW.QApplication.processEvents()
        if cond():
            return True
        QTest.qWait(15)
    return False


def idle(w):
    return wait_for(lambda: not w.busy())


def children(item):
    return [item.child(i) for i in range(item.childCount())]


def texts(item):
    return [c.text(0) for c in children(item)]


# ---------------------------------------------------------------- layout helpers
def mbr_part(number, off, length, t="0x07", **kw):
    return {"style": "MBR", "offset": off, "length": length, "number": number, "mbr_type": t, "bootable": False, **kw}


def gpt_part(number, off, length, t, name=""):
    return {"style": "GPT", "offset": off, "length": length, "number": number, "gpt_type": t, "gpt_id": "x", "name": name}


def test_gaps_mbr_with_tail_and_contiguous():
    parts = [mbr_part(1, 1 * MiB, 10 * MiB), mbr_part(2, 11 * MiB, 20 * MiB), mbr_part(3, 40 * MiB, 10 * MiB)]
    start, end = lay.usable_range({"style": "MBR"}, 100 * MiB, 512)
    assert (start, end) == (512, 100 * MiB)
    gaps = lay.compute_gaps(parts, start, end)
    assert [(g["offset"], g["length"], g["tail"]) for g in gaps] == [
        (512, MiB - 512, False), (31 * MiB, 9 * MiB, False), (50 * MiB, 50 * MiB, True)]


def test_gaps_none_when_fully_packed_and_empty_disk():
    parts = [mbr_part(1, 512, 10 * MiB - 512), mbr_part(2, 10 * MiB, 90 * MiB)]
    assert lay.compute_gaps(parts, 512, 100 * MiB) == []
    assert lay.compute_gaps([], 0, 5 * MiB) == [{"offset": 0, "length": 5 * MiB, "tail": True}]
    assert lay.compute_gaps([], 0, None) == []


def test_gaps_gpt_use_usable_range():
    L = {"style": "GPT", "gpt_usable_start": 34 * 512, "gpt_usable_length": 100 * MiB - 68 * 512}
    start, end = lay.usable_range(L, 100 * MiB, 512)
    assert (start, end) == (34 * 512, 100 * MiB - 34 * 512)
    parts = [gpt_part(1, MiB, 99 * MiB - 34 * 512 - 1024, "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7")]
    gaps = lay.compute_gaps(parts, start, end)
    assert gaps[0] == {"offset": 34 * 512, "length": MiB - 34 * 512, "tail": False}
    assert gaps[-1]["tail"] and gaps[-1]["offset"] == MiB + parts[0]["length"]
    assert gaps[-1]["offset"] + gaps[-1]["length"] == end


def test_gaps_overlap_and_extended_container():
    ext = mbr_part(2, 20 * MiB, 30 * MiB, "0x0F")
    logical = [mbr_part(5, 21 * MiB, 10 * MiB), mbr_part(6, 31 * MiB, 10 * MiB)]
    parts = [mbr_part(1, MiB, 19 * MiB), ext] + logical
    gaps = lay.compute_gaps(parts, MiB, 60 * MiB)
    assert [(g["offset"], g["length"]) for g in gaps] == [(20 * MiB, MiB), (41 * MiB, 19 * MiB)]
    assert lay.is_container(ext) and not lay.is_container(logical[0])


def test_type_names():
    assert lay.gpt_type_name("C12A7328-F81F-11D2-BA4B-00A0C93EC93B") == "EFI システム"
    assert lay.gpt_type_name("e3c9e316-0b5c-4db8-817d-f92df00215ae").startswith("Microsoft 予約")
    assert lay.gpt_type_name("ebd0a0a2-b9e5-4433-87c0-68b6b72699c7") == "基本データ"
    assert lay.gpt_type_name("de94bba4-06d1-4d40-a16a-bfd50179d6ac").startswith("回復")
    assert lay.gpt_type_name("0fc63daf-8483-4772-8e79-3d69d8477de4") == "Linux ファイルシステム"
    assert "不明" in lay.gpt_type_name("11111111-2222-3333-4444-555555555555")
    assert "NTFS" in lay.mbr_type_name("0x07") and lay.mbr_type_name("0xEE").startswith("GPT")
    assert lay.mbr_type_name("0x0C").startswith("FAT32") and "0x99" in lay.mbr_type_name("0x99")
    assert lay.partition_type_name(gpt_part(1, 0, 1, "c12a7328-f81f-11d2-ba4b-00a0c93ec93b")) == "EFI システム"


def vol(guid, extents, mp=("C:\\",), **kw):
    return VolumeInfo(guid_path=guid, mount_points=list(mp), extents=extents,
                      disk_numbers=sorted({e["disk_number"] for e in extents}), **kw)


def test_map_volumes_by_extent():
    parts = [mbr_part(1, MiB, 10 * MiB), mbr_part(2, 11 * MiB, 20 * MiB), mbr_part(3, 40 * MiB, 10 * MiB)]
    v_exact = vol("\\\\?\\Volume{a}\\", [{"disk_number": 3, "offset": MiB, "length": 10 * MiB}])
    v_inner = vol("\\\\?\\Volume{b}\\", [{"disk_number": 3, "offset": 12 * MiB, "length": 5 * MiB}])
    v_other = vol("\\\\?\\Volume{c}\\", [{"disk_number": 4, "offset": MiB, "length": 10 * MiB}])
    v_orphan = vol("\\\\?\\Volume{d}\\", [{"disk_number": 3, "offset": 70 * MiB, "length": MiB}])
    m, un = lay.map_volumes(parts, [v_exact, v_inner, v_other, v_orphan], 3)
    assert m == {0: [v_exact], 1: [v_inner]}
    assert un == [v_orphan]


def test_build_layout_rows_ordered():
    L = {"style": "MBR", "partitions": [mbr_part(2, 40 * MiB, 10 * MiB), mbr_part(1, MiB, 10 * MiB)]}
    v = vol("g", [{"disk_number": 0, "offset": MiB, "length": 10 * MiB}])
    b = lay.build_layout(L, 100 * MiB, 512, [v], 0)
    assert [r["kind"] for r in b["rows"]] == ["gap", "partition", "gap", "partition", "gap"]
    assert b["rows"][1]["volumes"] == [v] and b["rows"][3]["volumes"] == []
    assert b["rows"][-1]["tail"] and b["unmapped_volumes"] == []


# ---------------------------------------------------------------- SourceTree
@pytest.fixture
def make_tree(qapp):
    from simager.gui.source_tree import SourceTree
    made = []

    def _make(**kw):
        w = SourceTree(**kw)
        w.resize(700, 400)
        w.show()
        made.append(w)
        return w
    yield _make
    for w in made:
        w.shutdown()
        w.close()
    qapp.processEvents()


def root_ready(w, i=0):
    return wait_for(lambda: w.tree.topLevelItem(i).text(1) not in ("", "確認中…"))


def expand_and_wait(w, item):
    item.setExpanded(True)
    return wait_for(lambda: "読み込み中…" not in texts(item) and item.childCount() > 0)


def test_source_tree_basic(make_tree, tmp_path):
    base = tmp_path / "調査対象"
    (base / "空フォルダ").mkdir(parents=True)
    (base / "資料").mkdir()
    (base / "資料" / "内部.txt").write_text("x", encoding="utf-8")
    (base / "ファイル.txt").write_bytes(b"12345")
    w = make_tree()
    assert "選択されていません" in w.lbl_summary.text()
    w.set_roots([str(base), str(base / "ファイル.txt")])
    assert w.tree.topLevelItemCount() == 2
    assert root_ready(w, 0) and root_ready(w, 1)
    r0, r1 = w.tree.topLevelItem(0), w.tree.topLevelItem(1)
    assert (r0.text(1), r1.text(1)) == ("フォルダ", "ファイル")
    assert r1.childCount() == 0 and r1.text(2) == "5 B"
    assert r0.childCount() == 1 and r0.child(0).text(0) == "読み込み中…"
    assert "選択: 2 件" in w.lbl_summary.text()
    assert expand_and_wait(w, r0)
    assert texts(r0) == ["空フォルダ", "資料", "ファイル.txt"]
    assert [c.text(1) for c in children(r0)] == ["フォルダ", "フォルダ", "ファイル"]
    assert r0.child(2).text(2) == "5 B" and r0.child(2).text(3)
    empty = r0.child(0)
    assert expand_and_wait(w, empty) and texts(empty) == ["（空のフォルダ）"]
    assert expand_and_wait(w, r0.child(1)) and texts(r0.child(1)) == ["内部.txt"]
    assert "展開して表示済み" in w.lbl_summary.text()
    w.clear()
    assert w.tree.topLevelItemCount() == 0 and "選択されていません" in w.lbl_summary.text()


def test_source_tree_long_path(make_tree, tmp_path):
    d = str(tmp_path)
    while len(d) < 300:
        d = os.path.join(d, "とても長いフォルダ名" + "あ" * 20)
    os.makedirs(fi.long_path(d))
    with open(fi.long_path(os.path.join(d, "深い.txt")), "wb") as f:
        f.write(b"abc")
    w = make_tree()
    w.set_roots([d])
    assert root_ready(w)
    root = w.tree.topLevelItem(0)
    assert root.text(1) == "フォルダ"
    assert expand_and_wait(w, root) and texts(root) == ["深い.txt"]


def test_source_tree_cap(make_tree, tmp_path):
    (tmp_path / "d").mkdir()
    for i in range(7):
        (tmp_path / f"f{i}.txt").write_text("a")
    w = make_tree(max_entries=3)
    w.set_roots([str(tmp_path)])
    assert root_ready(w)
    root = w.tree.topLevelItem(0)
    assert expand_and_wait(w, root)
    assert texts(root) == ["d", "f0.txt", "f1.txt", "…ほか 5 件（表示を省略）"]


def test_source_tree_junction_not_followed(make_tree, tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    (target / "inside.txt").write_text("x")
    link = tmp_path / "junc"
    r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True)
    if r.returncode != 0 or not link.exists():
        pytest.skip("ジャンクションを作成できない環境")
    w = make_tree()
    w.set_roots([str(tmp_path)])
    assert root_ready(w)
    root = w.tree.topLevelItem(0)
    assert expand_and_wait(w, root)
    items = {c.text(0): c for c in children(root)}
    j = items["junc"]
    assert j.text(1) == "リンク" and "リンク" in j.text(4)
    assert j.childCount() == 0
    j.setExpanded(True)
    QTest.qWait(100)
    assert j.childCount() == 0 and not w.busy()
    assert items["target"].text(1) == "フォルダ" and items["target"].childCount() == 1
    w.start_count()
    assert idle(w)
    assert "ファイル 1・フォルダ 2・リンク 1" in w.lbl_count.text() and "集計結果" in w.lbl_count.text()


def test_source_tree_errors(make_tree, tmp_path):
    gone = tmp_path / "gone"
    gone.mkdir()
    w = make_tree()
    w.set_roots([str(gone), str(tmp_path / "missing")])
    assert root_ready(w, 0) and root_ready(w, 1)
    bad = w.tree.topLevelItem(1)
    assert bad.child(0).text(0).startswith("開けません: ")
    gone.rmdir()
    r0 = w.tree.topLevelItem(0)
    r0.setExpanded(True)
    assert wait_for(lambda: r0.childCount() == 1 and r0.child(0).text(0).startswith("開けません: "))


def test_source_tree_count_and_cancel(make_tree, tmp_path):
    for i in range(3):
        sub = tmp_path / f"s{i}"
        sub.mkdir()
        for j in range(4):
            (sub / f"{j}.bin").write_bytes(b"z" * 10)
    w = make_tree()
    w.set_roots([str(tmp_path)])
    assert root_ready(w)
    w.start_count()
    assert not w.btn_count.isEnabled() and w.btn_stop.isEnabled()
    assert idle(w)
    assert "ファイル 12・フォルダ 4・リンク 0" in w.lbl_count.text() and "120 B" in w.lbl_count.text()
    assert w.btn_count.isEnabled() and not w.btn_stop.isEnabled()
    w.start_count()
    w.stop_count()
    assert idle(w)
    assert w.btn_count.isEnabled()


def test_source_tree_roots_change_while_loading(make_tree, tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "x.txt").write_text("x")
    w = make_tree()
    w.set_roots([str(tmp_path)])
    assert root_ready(w)
    w.tree.topLevelItem(0).setExpanded(True)
    w.set_roots([str(tmp_path / "a")])
    assert idle(w)
    assert w.tree.topLevelItemCount() == 1 and w.tree.topLevelItem(0).text(0) == os.path.normpath(str(tmp_path / "a"))


# ---------------------------------------------------------------- DiskTree
GPT_EFI = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
GPT_BASIC = "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"


def fake_disk(**kw):
    return DiskInfo(number=9, path=r"\\.\PhysicalDrive9", model="TestDisk 1TB", serial="SN123", bus_type="NVMe",
                    size=200 * MiB, logical_sector_size=512, physical_sector_size=4096, **kw)


def synthetic_layout():
    return {"style": "GPT", "gpt_disk_id": "11111111-2222-3333-4444-555555555555", "gpt_usable_start": 34 * 512,
            "gpt_usable_length": 200 * MiB - 68 * 512, "gpt_max_partitions": 128, "disk_size": 200 * MiB,
            "partitions": [gpt_part(1, MiB, 100 * MiB, GPT_EFI, "EFI system partition"),
                           gpt_part(2, 101 * MiB, 50 * MiB, GPT_BASIC, "Basic data partition")]}


@pytest.fixture
def disk_tree(qapp):
    from simager.gui.disk_tree import DiskTree
    w = DiskTree()
    w.resize(800, 400)
    w.show()
    yield w
    w.shutdown()
    w.close()
    qapp.processEvents()


def test_disk_tree_layout(disk_tree, monkeypatch):
    monkeypatch.setattr(lay, "query_layout", lambda n: synthetic_layout())
    v = vol("\\\\?\\Volume{z}\\", [{"disk_number": 9, "offset": 101 * MiB, "length": 50 * MiB}], mp=("D:\\",),
            label="データ", filesystem="NTFS", size=50 * MiB, bitlocker={"text": "BitLocker なし"})
    disk_tree.set_disk(fake_disk(), [v])
    assert disk_tree.tree.topLevelItem(0).child(0).text(0) == "パーティション情報を取得中…"
    assert idle(disk_tree)
    root = disk_tree.tree.topLevelItem(0)
    assert root.text(0) == "PhysicalDrive9  TestDisk 1TB"
    assert "200.00 MiB" in root.text(2) and "209,715,200" in root.text(2)
    for s in ("SN123", "NVMe", "512 / 4096", "GPT", "11111111-2222-3333-4444-555555555555"):
        assert s in root.text(3)
    kids = children(root)
    rows = [(c.text(0), c.text(1), c.text(3)) for c in kids]
    assert [r[0] for r in rows] == ["未割り当て領域", "パーティション 1", "パーティション 2", "未割り当て領域"]
    assert rows[0][2].startswith("パーティション間・先頭（アライメント余白")
    assert "EFI システム" in rows[1][2] and "EFI system partition" in rows[1][2] and rows[1][1] == f"{MiB:,} B"
    assert "基本データ" in rows[2][2]
    assert rows[3][2].startswith("ディスク末尾") and rows[3][1] == f"{151 * MiB:,} B"
    vitem = children(kids[2])[0]
    assert vitem.text(0) == "ボリューム" and "D:\\" in vitem.text(3) and "NTFS" in vitem.text(3)
    assert "ラベル「データ」" in vitem.text(3) and "BitLocker なし" in vitem.text(3)
    assert not children(kids[1])


def test_disk_tree_query_failure(disk_tree, monkeypatch):
    def boom(n):
        raise PermissionError(5, "アクセスが拒否されました")
    monkeypatch.setattr(lay, "query_layout", boom)
    disk_tree.set_disk(fake_disk(), None)
    assert idle(disk_tree)
    msgs = texts(disk_tree.tree.topLevelItem(0))
    assert len(msgs) == 1 and msgs[0].startswith("パーティション情報を取得できません: ")
    assert "管理者権限" in msgs[0]


def test_disk_tree_failure_falls_back_to_inventory(disk_tree, monkeypatch):
    def boom(n):
        raise OSError("fail")
    monkeypatch.setattr(lay, "query_layout", boom)
    d = fake_disk(partition_style="MBR", disk_id="ABCD1234", partitions=[mbr_part(1, MiB, 10 * MiB)])
    disk_tree.set_disk(d, [])
    assert idle(disk_tree)
    names = texts(disk_tree.tree.topLevelItem(0))
    assert names[0].startswith("パーティション情報を再取得できません") and "パーティション 1" in names
    assert "MBR（署名 ABCD1234）" in disk_tree.tree.topLevelItem(0).text(3)


def test_disk_tree_switch_disk_discards_stale_and_none(disk_tree, monkeypatch):
    monkeypatch.setattr(lay, "query_layout", lambda n: synthetic_layout() if n == 9 else
                        {"style": "RAW", "partitions": [], "disk_size": 10 * MiB})
    disk_tree.set_disk(fake_disk(), [])
    other = DiskInfo(number=4, path=r"\\.\PhysicalDrive4", model="Other", size=10 * MiB, logical_sector_size=512)
    disk_tree.set_disk(other, [])
    assert idle(disk_tree)
    root = disk_tree.tree.topLevelItem(0)
    assert disk_tree.tree.topLevelItemCount() == 1 and root.text(0).startswith("PhysicalDrive4")
    assert texts(root) == ["未割り当て領域"] and children(root)[0].text(3).startswith("ディスク末尾")
    disk_tree.set_disk(None)
    assert disk_tree.tree.topLevelItemCount() == 1 and "選択されていません" in disk_tree.tree.topLevelItem(0).text(0)
