"""「VSS 情報」ボタンとダイアログ。オフスクリーン。偽ディスクイメージを生ディスク読み取りの代わりに使う。"""
import csv
import datetime
import os
import time
import uuid

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from fsimages import add_vss, build_mbr_disk, fake_ntfs_head  # noqa: E402
from simager.device import layout as lay  # noqa: E402
from simager.device import rawfs  # noqa: E402
from simager.device.enumerate import DiskInfo, VolumeInfo  # noqa: E402
from simager.safety import paths  # noqa: E402

MiB = 1 << 20
UTC = datetime.timezone.utc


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


@pytest.fixture
def media(tmp_path, monkeypatch):
    ntfs = fake_ntfs_head(4 * MiB)
    add_vss(ntfs, [{"store": uuid.UUID(int=0x10 + i), "shadow": uuid.UUID(int=0x20 + i), "set": uuid.UUID(int=0x30 + i),
                    "time": datetime.datetime(2026, 9, 1 + i, 0, 0, 0, tzinfo=UTC), "machine": "証拠PC",
                    "allocated": 3 * MiB} for i in range(2)], 2 * MiB, store_at=3 * MiB, max_size=10 * MiB)
    data, spans = build_mbr_disk([(0x07, bytes(ntfs)), (0x07, bytes(fake_ntfs_head(MiB)))])
    path = tmp_path / "disk.img"
    path.write_bytes(data)
    readers = []

    def make_reader(p, kind="disk"):
        r = rawfs.ImageReader(str(path))
        readers.append(r)
        return r

    monkeypatch.setattr(rawfs, "DeviceReader", make_reader)
    monkeypatch.setattr(lay, "query_layout", lambda n: {
        "style": "MBR", "disk_size": len(data), "partitions": [
            {"style": "MBR", "offset": o, "length": ln, "number": i + 1, "mbr_type": 7} for i, (o, ln) in enumerate(spans)]})
    monkeypatch.setattr(os, "scandir", lambda *a, **k: pytest.fail("Windows のファイル機能は使わない"))
    return type("Media", (), {"spans": spans, "readers": readers})


@pytest.fixture
def win(qapp, monkeypatch, media):
    from simager.gui import main_window as mwmod
    monkeypatch.setattr(mwmod.MainWindow, "refresh_inventory", lambda self: None)
    w = mwmod.MainWindow()
    w.show()
    o, ln = media.spans[0]
    w.disks = [DiskInfo(number=3, path=r"\.\PhysicalDrive3", model="Disk3", serial="SN3", bus_type="USB",
                        size=200 * MiB, logical_sector_size=512, physical_sector_size=4096, partition_style="MBR",
                        disk_id="{1}", writable=True, os_read_only=False)]
    w.vols = [VolumeInfo(guid_path="\\?\\Volume{x}\\", mount_points=["E:\\"], label="証拠", filesystem="NTFS", size=ln,
                         bitlocker={"text": "BitLocker なし", "encrypted": False},
                         extents=[{"disk_number": 3, "offset": o, "length": ln}], disk_numbers=[3])]
    yield w
    w.close()
    qapp.processEvents()


def open_dialog(win):
    cv = win.content_view
    QTest.mouseClick(cv.btn_vss, Qt.MouseButton.LeftButton)
    assert len(cv._vss_dialogs) == 1
    dlg = cv._vss_dialogs[0]
    assert wait_for(lambda: not dlg.busy() and dlg.btn_copy.isEnabled())
    return dlg


def test_button_disabled_until_source_selected(win, media):
    cv = win.content_view
    assert cv.btn_vss.text() == "VSS 情報" and not cv.btn_vss.isEnabled()
    win._select_disk(win.disks[0])
    assert cv.btn_vss.isEnabled() and media.readers == []


def test_whole_disk_lists_shadows_and_volume_summary(win, media):
    win._select_disk(win.disks[0])
    dlg = open_dialog(win)
    t = dlg.table
    assert t.rowCount() == 2
    head = [t.horizontalHeaderItem(i).text() for i in range(t.columnCount())]
    row = {h: t.item(0, i).text() for i, h in enumerate(head)}
    assert row["No."] == "1" and row["作成時刻（UTC）"] == "2026-09-01 00:00:00 UTC"
    assert row["シャドウ コピー ID"] == "{00000000-0000-0000-0000-000000000020}" and row["元のコンピューター"] == "証拠PC"
    assert row["種類"] == "ClientAccessibleWriters" and "差分領域の割当" not in head
    assert "Persistent" in row["属性"] and "再起動しても残る" in t.item(0, head.index("属性")).toolTip()
    text = dlg.summary.toPlainText()
    assert "シャドウコピー 2 個" in text and "差分領域の最大サイズ 10.00 MiB" in text and "VSS の情報はありません" in text
    assert all(r.closed for r in media.readers)
    dlg.copy_text()
    assert "証拠PC" in QtW.QApplication.clipboard().text()


def test_single_volume_and_csv(win, media, tmp_path):
    win._select_volume(win.vols[0])
    dlg = open_dialog(win)
    assert dlg.table.rowCount() == 2 and dlg.btn_csv.isEnabled()
    out = tmp_path / "vss.csv"
    assert dlg.save_csv(str(out))
    assert out.read_bytes().startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(out.open(encoding="utf-8-sig")))
    assert rows[0][0] == "ボリューム" and len(rows) == 3 and rows[1][10] == "証拠PC"


def test_csv_refused_on_source_disk(win, media, tmp_path, monkeypatch):
    win._select_disk(win.disks[0])
    dlg = open_dialog(win)
    monkeypatch.setattr(paths, "resolve_location", lambda p: paths.Location(path=p, kind="local", disk_numbers=[3]))
    shown = []
    monkeypatch.setattr(QtW.QMessageBox, "critical", lambda *a: shown.append(a[2]))
    out = tmp_path / "x.csv"
    assert not dlg.save_csv(str(out)) and not out.exists() and "同じ物理ディスク" in shown[0]


def test_admin_error_is_shown(win, monkeypatch):
    def denied(p, kind="disk"):
        raise rawfs.RawFsError(rawfs.ADMIN_MSG, "admin")
    monkeypatch.setattr(rawfs, "DeviceReader", denied)
    win._select_disk(win.disks[0])
    QTest.mouseClick(win.content_view.btn_vss, Qt.MouseButton.LeftButton)
    dlg = win.content_view._vss_dialogs[0]
    assert wait_for(lambda: not dlg.busy() and dlg.summary.toPlainText() != "読み取っています…")
    assert dlg.summary.toPlainText() == rawfs.ADMIN_MSG and not dlg.btn_csv.isEnabled()


def test_reopen_after_close_and_window_close_closes_dialog(win, media):
    win._select_disk(win.disks[0])
    first = open_dialog(win)
    first.close()
    QTest.mouseClick(win.content_view.btn_vss, Qt.MouseButton.LeftButton)
    cv = win.content_view
    assert len(cv._vss_dialogs) == 1 and cv._vss_dialogs[0] is not first
    second = cv._vss_dialogs[0]
    assert wait_for(lambda: not second.busy() and second.table.rowCount() == 2)
    win.close()
    assert not second.isVisible() and cv._vss_dialogs == []
