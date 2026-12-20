"""媒体の中身表示（ContentView）とプレビュー。オフスクリーン。実ディスクには触れず、MBR 付きの偽ディスクイメージを生ディスク読み取りの代わりに使う。"""
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import QBuffer, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from fsimages import Deleted, build_fat, build_mbr_disk, fake_bitlocker  # noqa: E402
from simager.device import layout as lay  # noqa: E402
from simager.device import rawfs  # noqa: E402
from simager.device.enumerate import DiskInfo, VolumeInfo  # noqa: E402
from simager.gui import file_preview as fp  # noqa: E402

MiB = 1 << 20
REAL_DEVICE_READER = rawfs.DeviceReader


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


def disk(number, system=False):
    return DiskInfo(number=number, path=rf"\\.\PhysicalDrive{number}", model=f"Disk{number}", serial=f"SN{number}",
                    bus_type="USB", size=200 * MiB, logical_sector_size=512, physical_sector_size=4096,
                    partition_style="MBR", disk_id="{1}", writable=True, os_read_only=False, is_system=system)


def png_bytes():
    img = QImage(16, 8, QImage.Format.Format_RGB32)
    img.fill(QColor("#3070c0"))
    buf = QBuffer()
    buf.open(QBuffer.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


LONG_LOG = b"".join(b"%015d\n" % i for i in range((5 << 20) // 32))

MEDIA_TREE = {
    "資料": {
        "メモ.txt": "こんにちは UTF-8 の本文です\n".encode("utf-8"),
        "sjis.txt": "日本語のシフトJISテキスト\n".encode("cp932"),
        "bom16.txt": b"\xff\xfe" + "全角ＵＴＦ１６".encode("utf-16-le"),
        "絵.png": png_bytes(),
        "doc.dat": b"PK\x03\x04" + bytes(range(256)) * 32,
        "big.txt": b"a" * (200 << 10),
        "bin.bin": bytes(range(256)) * 1024,
        "巨大.jpg": b"\xff\xd8\xff" + bytes((8 << 20) - 2),
        "長い.log": LONG_LOG,
        "消えた.txt": Deleted("消去済みの本文".encode("utf-8")),
    },
}


@pytest.fixture
def media(tmp_path, monkeypatch):
    """MBR 付きの偽ディスク: パーティション 1 = FAT16(E:)、2 = BitLocker、3 = 未知の領域(ドライブレターなし)。"""
    data, spans = build_mbr_disk([(0x0E, build_fat(MEDIA_TREE, label="証拠")), (0x07, fake_bitlocker()),
                                  (0x83, bytes(1 << 20))])
    path = tmp_path / "fake_disk.img"
    path.write_bytes(data)
    readers = []

    def make_reader(p, kind="disk"):
        r = rawfs.ImageReader(str(path))
        readers.append(r)
        return r

    monkeypatch.setattr(rawfs, "DeviceReader", make_reader)
    monkeypatch.setattr(lay, "query_layout", lambda n: {
        "style": "MBR", "disk_size": len(data), "partitions": [
            {"style": "MBR", "offset": o, "length": ln, "number": i + 1, "mbr_type": t}
            for i, ((o, ln), t) in enumerate(zip(spans, (0x0E, 0x07, 0x83)))]})
    monkeypatch.setattr(os, "scandir", lambda *a, **k: pytest.fail("Windows のファイル機能は使わない"))
    return type("Media", (), {"spans": spans, "readers": readers, "path": path})


def volume(disk_number, media, mount="E:\\", label="証拠", fs="FAT", guid="x"):
    o, ln = media.spans[0]
    return VolumeInfo(guid_path="\\\\?\\Volume{" + guid + "}\\", mount_points=[mount] if mount else [], label=label,
                      filesystem=fs, size=ln, bitlocker={"text": "BitLocker なし", "encrypted": False},
                      extents=[{"disk_number": disk_number, "offset": o, "length": ln}], disk_numbers=[disk_number])


@pytest.fixture
def win(qapp, monkeypatch, media):
    from simager.gui import main_window as mwmod
    monkeypatch.setattr(mwmod.MainWindow, "refresh_inventory", lambda self: None)
    w = mwmod.MainWindow()
    w.show()
    yield w
    w.close()
    qapp.processEvents()


def tree_of(w):
    return w.content_view.tree.tree


def find(item, text):
    for i in range(item.childCount()):
        if item.child(i).text(0) == text:
            return item.child(i)
    raise AssertionError(f"{text} not in {[item.child(i).text(0) for i in range(item.childCount())]}")


def select_fake_disk(win, media):
    win.vols = [volume(3, media)]
    win.disks = [disk(3)]
    win._select_disk(win.disks[0])


def open_volume(win, media):
    select_fake_disk(win, media)
    QTest.mouseClick(win.content_view.btn_show, Qt.MouseButton.LeftButton)
    t = tree_of(win)
    assert wait_for(lambda: t.topLevelItemCount() == 3 and t.topLevelItem(0).childCount() == 1)
    top = t.topLevelItem(0)
    top.setExpanded(True)
    assert wait_for(lambda: any(top.child(i).text(0) == "資料" for i in range(top.childCount())))
    folder = find(top, "資料")
    folder.setExpanded(True)
    assert wait_for(lambda: folder.childCount() > 1)
    return top, folder


def select_file(win, folder, name):
    tree_of(win).setCurrentItem(find(folder, name))
    pv = win.content_view.preview
    assert wait_for(lambda: pv.shown_kind not in ("loading", "empty"))
    return pv


def test_empty_until_button_then_lists_and_expands(win, media, monkeypatch):
    opened = []
    real = rawfs.open_session
    monkeypatch.setattr(rawfs, "open_session", lambda **kw: (opened.append(kw), real(**kw))[1])
    select_fake_disk(win, media)
    cv = win.content_view
    assert cv.btn_show.text() == "中身を表示" and cv.btn_show.isEnabled()
    assert tree_of(win).topLevelItemCount() == 0 and not cv.busy() and opened == [] and media.readers == []
    assert "アクセス日時は更新されません" in cv.lbl_warn.text() and "ライトブロッカー" in cv.lbl_warn.text()
    assert "セクタを読み取り専用で直接読み" in cv.lbl_warn.text() and cv.lbl_warn.wordWrap()
    assert [tree_of(win).headerItem().text(i) for i in range(5)] == ["名前", "種類", "サイズ", "更新日時", "状態"]
    top, folder = open_volume(win, media)
    assert len(opened) == 1 and opened[0]["disk_number"] == 3
    cap = top.text(0)
    assert "パーティション 1" in cap and "FAT16" in cap and "E:\\" in cap and "証拠" in cap
    names = [folder.child(i).text(0) for i in range(folder.childCount())]
    assert "メモ.txt" in names and "絵.png" in names and "消えた.txt" in names
    deleted = find(folder, "消えた.txt")
    assert deleted.text(4) == "削除済み" and deleted.text(1) == "ファイル" and deleted.text(3) == "2024-05-06 12:34:56"
    assert find(folder, "メモ.txt").text(4) == "" and find(folder, "メモ.txt").text(2) != ""
    assert top.child(0).text(1) == "フォルダ" and folder.text(1) == "フォルダ"


def test_partitions_without_drive_letter_and_unreadable_ones(win, media):
    select_fake_disk(win, media)
    QTest.mouseClick(win.content_view.btn_show, Qt.MouseButton.LeftButton)
    t = tree_of(win)
    assert wait_for(lambda: t.topLevelItemCount() == 3 and t.topLevelItem(1).childCount() == 1)
    bl, unk = t.topLevelItem(1), t.topLevelItem(2)
    assert "BitLocker" in bl.text(0) and "(ドライブレターなし)" in bl.text(0) and "パーティション 2" in bl.text(0)
    assert bl.child(0).text(0) == "BitLocker で暗号化されているため表示できません"
    assert "(ドライブレターなし)" in unk.text(0) and "FS不明" in unk.text(0)
    unk.setExpanded(True)
    assert wait_for(lambda: "ファイルシステムを認識できません" in unk.child(0).text(0))


def test_disk_change_clears_content_and_closes_session(win, media):
    top, folder = open_volume(win, media)
    select_file(win, folder, "メモ.txt")
    reader = media.readers[-1]
    win.disks.append(disk(4))
    win._select_disk(win.disks[1])
    assert tree_of(win).topLevelItemCount() == 0 and reader.closed
    assert win.content_view.preview.shown_kind == "empty"
    win._select_disk(win.disks[0])
    assert tree_of(win).topLevelItemCount() == 0


def test_preview_text_encodings(win, media):
    top, folder = open_volume(win, media)
    pv = select_file(win, folder, "メモ.txt")
    assert pv.shown_kind == "text" and "こんにちは UTF-8" in pv.text.toPlainText() and "UTF-8" in pv.lbl_meta.text()
    assert "サイズ:" in pv.lbl_meta.text() and "更新日時: 2024-05-06 12:34:56" in pv.lbl_meta.text()
    pv = select_file(win, folder, "sjis.txt")
    assert wait_for(lambda: "シフトJIS" in pv.text.toPlainText())
    assert "Shift_JIS" in pv.lbl_meta.text()
    pv = select_file(win, folder, "bom16.txt")
    assert wait_for(lambda: "全角ＵＴＦ１６" in pv.text.toPlainText())
    assert "UTF-16" in pv.lbl_meta.text()
    pv = select_file(win, folder, "消えた.txt")
    assert wait_for(lambda: "消去済みの本文" in pv.text.toPlainText())


def test_preview_image_and_binary(win, media):
    top, folder = open_volume(win, media)
    pv = select_file(win, folder, "絵.png")
    assert wait_for(lambda: pv.shown_kind == "image")
    pix = pv.current_pixmap()
    assert pix is not None and (pix.width(), pix.height()) == (16, 8) and "PNG" in pv.lbl_meta.text()
    pv = select_file(win, folder, "doc.dat")
    assert wait_for(lambda: pv.shown_kind == "hex")
    hv = pv.hexview
    assert pv.stack.currentWidget() is hv and hv.rows() == -(-(4 + 256 * 32) // 16)
    txt = hv.visible_text()
    assert txt.startswith("00000000  50 4B 03 04") and "|PK" in txt
    assert "ZIP" in pv.lbl_meta.text() and "Office" in pv.lbl_meta.text() and "全 8,196 バイト" in pv.lbl_meta.text()
    hv.goto(8195)
    assert hv.visible_text().splitlines()[-1].startswith("00002000  FC FD FE FF")


def spy_read_file(monkeypatch, log, fmt):
    real = rawfs.RawFs.read_file
    monkeypatch.setattr(rawfs.RawFs, "read_file",
                        lambda self, e, off=0, length=0: (log.append(fmt(e, off, length)), real(self, e, off, length))[1])


def test_preview_shows_whole_files(win, media, monkeypatch):
    requested = []
    spy_read_file(monkeypatch, requested, lambda e, off, ln: (e.name, off, ln))
    top, folder = open_volume(win, media)
    pv = select_file(win, folder, "big.txt")
    assert wait_for(lambda: pv.shown_kind == "text")
    assert requested[-1] == ("big.txt", 0, fp.TEXT_CHUNK) and len(pv.text.toPlainText()) == 200 << 10
    assert pv.btn_all.isHidden() and not pv.btn_hex.isHidden()
    pv = select_file(win, folder, "bin.bin")
    assert wait_for(lambda: pv.shown_kind == "hex" and requested[-1][0] == "bin.bin")
    assert requested[-1] == ("bin.bin", 0, fp.TEXT_CHUNK) and pv.hexview.rows() == (256 * 1024) // 16
    pv.ed_goto.setText("3fff0")
    pv.btn_goto.click()
    assert pv.hexview.visible_text().splitlines()[-1].startswith("0003FFF0  F0 F1")
    pv = select_file(win, folder, "絵.png")
    assert wait_for(lambda: pv.shown_kind == "image")
    assert requested[-1][:2] == ("絵.png", 0) and requested[-1][2] == len(MEDIA_TREE["資料"]["絵.png"])


def test_large_file_is_read_as_far_as_scrolled(win, media, monkeypatch):
    requested = []
    spy_read_file(monkeypatch, requested, lambda e, off, ln: (e.name, off, ln))
    top, folder = open_volume(win, media)
    pv = select_file(win, folder, "巨大.jpg")
    assert wait_for(lambda: pv.shown_kind == "hex")
    assert requested[-1] == ("巨大.jpg", 0, (8 << 20) + 1) and "画像として読み込めない" in pv.lbl_meta.text()
    pv = select_file(win, folder, "長い.log")
    assert wait_for(lambda: pv.shown_kind == "text")
    assert len(pv.text.toPlainText()) == fp.TEXT_CHUNK and not pv.btn_all.isHidden()
    assert "1,048,576 / 2,621,440 バイトを表示中" in pv.lbl_meta.text()
    pv.btn_all.click()
    assert wait_for(lambda: pv.btn_all.isHidden(), 30)
    assert pv.text.toPlainText() == LONG_LOG.decode("ascii")
    assert [o for n, o, _ln in requested if n == "長い.log"] == [0, 1 << 20, 2 << 20]
    pv.btn_hex.click()
    hv = pv.hexview
    assert pv.shown_kind == "hex" and pv.stack.currentWidget() is hv and hv.rows() == len(LONG_LOG) // 16
    hv.goto(len(LONG_LOG) - 1)
    hv.visible_text()
    assert wait_for(lambda: not hv.loading() and hv.visible_text().splitlines()[-1].startswith("0027FFF0"))
    assert any(n == "長い.log" and o >= 2 << 20 and ln == 64 << 10 for n, o, ln in requested)
    pv.btn_hex.click()
    assert pv.shown_kind == "text" and pv.stack.currentWidget() is pv.text


def test_access_denied_shows_admin_message_in_tree(win, media, monkeypatch):
    from simager.engine import reader as rd
    from simager.winapi import kernel as k
    monkeypatch.setattr(rawfs, "DeviceReader", REAL_DEVICE_READER)
    monkeypatch.setattr(rd, "open_device", lambda *a, **kw: (_ for _ in ()).throw(k.WinError(5, "CreateFileW(read)")))
    select_fake_disk(win, media)
    QTest.mouseClick(win.content_view.btn_show, Qt.MouseButton.LeftButton)
    t = tree_of(win)
    assert wait_for(lambda: t.topLevelItemCount() == 1 and t.topLevelItem(0).text(0) == rawfs.ADMIN_MSG)
    assert t.topLevelItem(0).text(0) == "管理者権限が必要です（ディスクを直接読み取るため）"
    assert wait_for(lambda: not win.content_view.busy())
    assert not win.content_view.preview._tasks


def test_selecting_volume_and_no_selection(win, media):
    win.vols = [volume(3, media), volume(3, media, mount=None, guid="z")]
    win.disks = [disk(3)]
    win._select_volume(win.vols[0])
    assert win.content_view.btn_show.isEnabled()
    QTest.mouseClick(win.content_view.btn_show, Qt.MouseButton.LeftButton)
    t = tree_of(win)
    assert wait_for(lambda: t.topLevelItemCount() == 1 and t.topLevelItem(0).childCount() == 1)
    top = t.topLevelItem(0)
    assert "E:\\" in top.text(0) and "FAT16" in top.text(0)
    top.setExpanded(True)
    assert wait_for(lambda: any(top.child(i).text(0) == "資料" for i in range(top.childCount())))
    win.vols[1].extents = [{"disk_number": 3, "offset": media.spans[0][0], "length": 1},
                           {"disk_number": 4, "offset": 0, "length": 1}]
    win._select_volume(win.vols[1])
    QTest.mouseClick(win.content_view.btn_show, Qt.MouseButton.LeftButton)
    assert t.topLevelItem(0).text(0).startswith("複数のディスクにまたがる")
    win.content_view.set_volumes(None)
    assert not win.content_view.btn_show.isEnabled() and t.topLevelItemCount() == 0


def test_system_disk_highlight(win):
    from simager.gui.disk_tree import SYSTEM_HEADER
    win.disks = [disk(3, system=True), disk(4)]
    win.vols = []
    win._select_disk(win.disks[0])
    dt = win.disk_tree
    assert wait_for(lambda: not dt.busy())
    assert dt.tree.headerItem().text(0) == SYSTEM_HEADER == "システムディスク（Windows が入っています）"
    root = dt.tree.topLevelItem(0)
    assert root.background(0).color().name() == "#fff3c4"
    win._select_disk(win.disks[1])
    assert wait_for(lambda: not dt.busy())
    assert dt.tree.headerItem().text(0) == "名前"
    assert dt.tree.topLevelItem(0).background(0).style() == Qt.BrushStyle.NoBrush


def test_rescue_tab_content_view(win, media):
    t = win.rescue_tab
    win.vols = [volume(3, media)]
    win.disks = [disk(3)]
    t.refresh_disks()
    t.cb_disk.setCurrentIndex(0)
    cv = t.content_view
    assert cv.btn_show.isEnabled() and cv.tree.tree.topLevelItemCount() == 0
    QTest.mouseClick(cv.btn_show, Qt.MouseButton.LeftButton)
    assert wait_for(lambda: cv.tree.tree.topLevelItemCount() == 3)
    t.refresh_disks()
    assert cv.tree.tree.topLevelItemCount() == 3
    t.cb_disk.setCurrentIndex(-1)
    assert cv.tree.tree.topLevelItemCount() == 0 and not cv.btn_show.isEnabled()


def test_close_stops_content_threads_and_closes_reader(win, media):
    top, folder = open_volume(win, media)
    tree_of(win).setCurrentItem(find(folder, "bin.bin"))
    t0 = time.monotonic()
    win.close()
    assert time.monotonic() - t0 < 10
    assert wait_for(lambda: not win.content_view.busy())
    assert all(r.closed for r in media.readers)


def test_pure_helpers():
    assert fp.detect_signature(b"%PDF-1.7") == "PDF" and fp.detect_signature(b"MZ\x90").startswith("実行ファイル")
    assert "JFIF" in fp.detect_signature(b"\xff\xd8\xff\xe0\x00\x10JFIF") and "Exif" in fp.detect_signature(
        b"\xff\xd8\xff\xe1\x00\x10Exif")
    assert "SQLite" in fp.detect_signature(b"SQLite format 3\x00") and "OLE2" in fp.detect_signature(
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    assert "E01" in fp.detect_signature(b"EVF\x09\x0d\x0a\xff\x00") and "PNG" in fp.detect_signature(b"\x89PNG\r\n\x1a\n")
    assert fp.detect_signature(b"zzzz") == ""
    assert fp.hex_dump(b"AB\x00").startswith("00000000  41 42 00") and fp.hex_dump(b"AB\x00").endswith("|AB.|")
    cut = "あいう".encode("utf-8")[:-1]
    assert fp.decode_text(cut, truncated=True) == ("あい", "UTF-8", "utf-8")
    assert fp.decode_text(b"\x00\x01\x02", False) is None


BL_PATH = r"\\?\Volume{bl}"


def bl_vol(media, **bl):
    v = volume(3, media, mount="D:\\", label="暗号", fs="NTFS", guid="bl")
    v.bitlocker = bl
    return v


def test_target_for_bitlocker_volumes(win, media):
    cv = win.content_view
    cv.set_volumes([bl_vol(media, encrypted=True, locked=False)])
    t = cv._target()
    assert t["volume_path"] == BL_PATH and "region" not in t and len(t["volumes"]) == 1
    cv.set_volumes([bl_vol(media, encrypted=True, locked=True)])
    assert "region" in cv._target() and "volume_path" not in cv._target()
    cv.set_volumes([bl_vol(media, encrypted=None, text="不明")])
    assert "region" in cv._target()
    cv.set_volumes([volume(3, media)])
    assert cv._target()["region"] == tuple(media.spans[0]) and "volume_path" not in cv._target()


def test_unlocked_bitlocker_volume_shows_decrypted_contents(win, media, monkeypatch):
    opened = []

    def make(p, kind="disk"):
        opened.append((p, kind))
        return rawfs.ImageReader(str(media.path), 512) if kind == "disk" else VolReader()

    class VolReader(rawfs.ImageReader):
        def __init__(self):
            super().__init__(str(media.path))
            self.size = media.spans[0][1]
            self._f.seek(0)

        def _fetch(self, offset, length):
            return super()._fetch(offset + media.spans[0][0], length)

    monkeypatch.setattr(rawfs, "DeviceReader", make)
    win.vols = [bl_vol(media, encrypted=True, locked=False)]
    win.disks = [disk(3)]
    win._select_volume(win.vols[0])
    QTest.mouseClick(win.content_view.btn_show, Qt.MouseButton.LeftButton)
    t = tree_of(win)
    assert wait_for(lambda: t.topLevelItemCount() == 1 and t.topLevelItem(0).childCount() == 1)
    top = t.topLevelItem(0)
    assert "復号" in top.text(0) and opened == [(BL_PATH, "volume")]
    top.setExpanded(True)
    assert wait_for(lambda: any(top.child(i).text(0) == "資料" for i in range(top.childCount())))


def test_locked_bitlocker_volume_shows_locked_message(win, media):
    o, ln = media.spans[1]
    v = bl_vol(media, encrypted=True, locked=True)
    v.extents = [{"disk_number": 3, "offset": o, "length": ln}]
    win.vols = [v]
    win.disks = [disk(3)]
    win._select_volume(v)
    QTest.mouseClick(win.content_view.btn_show, Qt.MouseButton.LeftButton)
    t = tree_of(win)
    assert wait_for(lambda: t.topLevelItemCount() == 1 and t.topLevelItem(0).childCount() == 1)
    assert t.topLevelItem(0).child(0).text(0) == rawfs.BITLOCKER_LOCKED_MSG


def test_memory_first_follows_system_source_until_user_sets_it(win, media):
    win.vols = [volume(3, media)]
    win.disks = [disk(3, system=True), disk(4)]
    win._select_disk(win.disks[0])
    assert win.ck_memory_first.isChecked() and win.build_spec()["memory_first"]["enabled"]
    win._select_disk(win.disks[1])
    assert not win.ck_memory_first.isChecked()
    win.vols[0].is_system = True
    win._select_volume(win.vols[0])
    assert win.ck_memory_first.isChecked()
    win.ck_memory_first.click()
    win._select_disk(win.disks[0])
    assert not win.ck_memory_first.isChecked()
