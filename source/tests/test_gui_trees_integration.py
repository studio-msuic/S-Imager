"""SourceTree / DiskTree を各タブへ組み込んだ結果（オフスクリーン、実ディスクは問い合わせない）。"""
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtTest import QTest  # noqa: E402

from simager.device import layout as lay  # noqa: E402
from simager.device.enumerate import DiskInfo, VolumeInfo  # noqa: E402

MiB = 1 << 20
GPT_BASIC = "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"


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


def disk(number, model="TestDisk"):
    return DiskInfo(number=number, path=rf"\.\PhysicalDrive{number}", model=model, serial=f"SN{number}", bus_type="NVMe",
                    size=200 * MiB, logical_sector_size=512, physical_sector_size=4096, partition_style="GPT",
                    disk_id="{1}", writable=True, os_read_only=False)


def volume(disk_numbers, offset=101 * MiB):
    return VolumeInfo(guid_path="\\?\\Volume{z}\\", mount_points=["D:\\"], label="データ", filesystem="NTFS",
                      size=50 * MiB, bitlocker={"text": "BitLocker なし", "encrypted": False},
                      extents=[{"disk_number": n, "offset": offset, "length": 50 * MiB} for n in disk_numbers],
                      disk_numbers=list(disk_numbers))


def synthetic_layout():
    return {"style": "GPT", "gpt_disk_id": "11111111-2222-3333-4444-555555555555", "gpt_usable_start": 34 * 512,
            "gpt_usable_length": 200 * MiB - 68 * 512, "gpt_max_partitions": 128, "disk_size": 200 * MiB,
            "partitions": [
                {"style": "GPT", "offset": MiB, "length": 100 * MiB, "number": 1, "gpt_type": GPT_BASIC,
                 "gpt_id": "x", "name": "Basic one"},
                {"style": "GPT", "offset": 101 * MiB, "length": 50 * MiB, "number": 2, "gpt_type": GPT_BASIC,
                 "gpt_id": "y", "name": "Basic two"}]}


@pytest.fixture
def win(qapp, monkeypatch):
    from simager.gui import main_window as mwmod
    monkeypatch.setattr(mwmod.MainWindow, "refresh_inventory", lambda self: None)
    monkeypatch.setattr(lay, "query_layout", lambda n: synthetic_layout())
    w = mwmod.MainWindow()
    w.disks = [disk(3, "First"), disk(4, "Second")]
    w.vols = [volume([4])]
    yield w
    w.close()
    qapp.processEvents()


def root_texts(tree):
    root = tree.tree.topLevelItem(0)
    return root, [root.child(i).text(0) for i in range(root.childCount())]


def tree_ready(tree):
    return wait_for(lambda: not tree.busy() and tree.tree.topLevelItemCount() > 0)


def test_logical_tab_has_no_source_tree(win):
    t = win.logical_tab
    names = [t.tabs.tabText(i) for i in range(t.tabs.count())]
    assert names == ["1. 取得元・取得設定", "2. 安全確認・取得開始", "3. 取得進捗", "4. 取得結果"]
    assert not hasattr(t, "src_tree")


def test_physical_tab_disk_and_volume_and_image(win, tmp_path):
    d3, d4 = win.disks
    win._select_disk(d3)
    assert tree_ready(win.disk_tree)
    root, kids = root_texts(win.disk_tree)
    assert root.text(0) == "PhysicalDrive3  First"
    assert kids == ["未割り当て領域", "パーティション 1", "パーティション 2", "未割り当て領域"]

    win._select_volume(win.vols[0])
    assert tree_ready(win.disk_tree)
    root, kids = root_texts(win.disk_tree)
    assert root.text(0) == "PhysicalDrive4  Second"
    vitem = root.child(kids.index("パーティション 2")).child(0)
    assert vitem.text(0) == "ボリューム" and "D:\\" in vitem.text(3)

    img = tmp_path / "a.raw"
    img.write_bytes(b"\0" * 1024)
    win.vols.append(volume([3, 4]))
    win._select_volume(win.vols[1])
    assert tree_ready(win.disk_tree)
    assert "2 台" in win.tree_group.title()

    win.use_image_source(str(img))
    assert win.disk_tree.tree.topLevelItem(0).text(0) == "ディスクが選択されていません"
    assert win.tree_group.title() == "選択した媒体の構成（確認用）"


def test_rescue_tab_follows_combo(win):
    t = win.rescue_tab
    t.refresh_disks()
    t.cb_disk.setCurrentIndex(0)
    assert tree_ready(t.disk_tree)
    assert root_texts(t.disk_tree)[0].text(0) == "PhysicalDrive3  First"
    t.cb_disk.setCurrentIndex(1)
    assert wait_for(lambda: not t.disk_tree.busy() and
                    root_texts(t.disk_tree)[0].text(0) == "PhysicalDrive4  Second")
    root, kids = root_texts(t.disk_tree)
    assert root.child(kids.index("パーティション 2")).childCount() == 1
    t.cb_disk.setCurrentIndex(-1)
    assert root_texts(t.disk_tree)[0].text(0) == "ディスクが選択されていません"

    t.cb_disk.setCurrentIndex(0)
    assert tree_ready(t.disk_tree)
    calls = []
    orig = t.disk_tree.set_disk
    t.disk_tree.set_disk = lambda *a: (calls.append(a), orig(*a))[1]
    t.refresh_disks()
    t.refresh_disks()
    assert calls == []


def test_close_shuts_down_trees(win, qapp):
    hits = []
    for name, w in (("physical", win.disk_tree), ("physical_content", win.content_view),
                    ("rescue", win.rescue_tab.disk_tree), ("rescue_content", win.rescue_tab.content_view)):
        orig = w.shutdown
        w.shutdown = lambda n=name, o=orig: (hits.append(n), o())[1]
    win._select_disk(win.disks[0])
    t0 = time.monotonic()
    win.close()
    assert time.monotonic() - t0 < 10
    assert sorted(hits) == ["physical", "physical_content", "rescue", "rescue_content"]
    assert wait_for(lambda: not win.disk_tree.busy() and not win.rescue_tab.disk_tree.busy())
