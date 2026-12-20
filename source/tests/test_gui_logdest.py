"""ログ保存先の既定（イメージの保存先フォルダ）、設定タブの配置、ファイルドロップ。オフスクリーン。"""
import ctypes
import os
from ctypes import wintypes as wt

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import QPoint  # noqa: E402

from simager.gui import dropfiles  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    yield QtW.QApplication.instance() or QtW.QApplication([])


@pytest.fixture
def win(qapp, monkeypatch):
    from simager.gui import main_window as mwmod
    monkeypatch.setattr(mwmod.MainWindow, "refresh_inventory", lambda self: None)
    w = mwmod.MainWindow()
    w.ck_log_to_dest.setChecked(True)
    yield w
    w.close()
    qapp.processEvents()


def test_default_is_on():
    from simager import config
    assert config.DEFAULTS["log_to_dest"] is True


def test_physical_log_follows_dest(win, tmp_path):
    ck = win.ck_log_to_dest
    assert ck.text() == "ログをイメージの保存先フォルダに保存する" and ck.isChecked()
    win.ed_dest.setText(str(tmp_path / "d1"))
    assert not win.ed_log.isEnabled() and not win.btn_log_pick.isEnabled()
    assert win.ed_log.text() == str(tmp_path / "d1")
    assert win.build_spec()["log_dir"] == str(tmp_path / "d1")
    win.ed_dest.setText(str(tmp_path / "d2"))
    assert win.ed_log.text() == str(tmp_path / "d2") and win.build_spec()["log_dir"] == str(tmp_path / "d2")
    ck.setChecked(False)
    assert win.ed_log.isEnabled() and win.btn_log_pick.isEnabled()
    win.ed_log.setText(str(tmp_path / "mylogs"))
    spec = win.build_spec()
    assert spec["log_dir"] == str(tmp_path / "mylogs") and spec["output"]["dest_dir"] == str(tmp_path / "d2")
    ck.setChecked(True)
    assert win.ed_log.text() == str(tmp_path / "d2") and win.log_settings() == {
        "log_dir": str(tmp_path / "mylogs"), "log_to_dest": True}
    ck.setChecked(False)
    assert win.ed_log.text() == str(tmp_path / "mylogs")


def test_other_tabs_use_their_own_destination(win, tmp_path):
    lt, rt, ct = win.logical_tab, win.rescue_tab, win.convert_tab
    lt.ed_dest.setText(str(tmp_path / "L"))
    rt.ed_dest.setText(str(tmp_path / "R"))
    ct.ed_dest.setText(str(tmp_path / "C"))
    win.ed_dest.setText(str(tmp_path / "P"))
    assert lt.build_spec()["log_dir"] == str(tmp_path / "L")
    assert lt.ro_log.text() == str(tmp_path / "L")
    assert rt.build_spec()["log_dir"] == str(tmp_path / "R")
    assert ct.build_spec()["log_dir"] == str(tmp_path / "C")
    rt.resume_map = str(tmp_path / "M" / "X.rescue.map.json")
    assert rt.build_spec()["log_dir"] == str(tmp_path / "M")
    win.ck_log_to_dest.setChecked(False)
    win.ed_log.setText(str(tmp_path / "shared"))
    for t in (lt, rt, ct):
        assert t.build_spec()["log_dir"] == str(tmp_path / "shared")
    assert lt.ro_log.text() == str(tmp_path / "shared")


def test_safety_checks_validate_log_next_to_image(win, tmp_path):
    from simager.safety import checks
    win.source = {"kind": "image", "mode": "image", "image_paths": [str(tmp_path / "a.raw")], "label": "x", "size": 1}
    (tmp_path / "a.raw").write_bytes(b"\0" * 512)
    win.ed_dest.setText(str(tmp_path / "dest"))
    win.ed_base.setText("LOGT")
    win.ed_work.setText(str(tmp_path / "work"))
    win.run_safety()
    items = {i.label: i for i in win.report.items}
    assert items["ログ保存先"].path == str(tmp_path / "dest")
    assert items["クラッシュダンプ出力先"].path == os.path.join(str(tmp_path / "dest"), "crash")
    assert items["ログ保存先"].status == items["保存先"].status == checks.SAFE
    assert items["クラッシュダンプ出力先"].status == checks.SAFE
    assert win.report.can_start, win.report.text()
    assert win.spec_checked == win.build_spec()
    win.ed_dest.setText(str(tmp_path / "dest"))
    assert win.spec_checked == win.build_spec()


def test_unique_log_base_never_overwrites(tmp_path):
    from simager.acqlog import report
    base = str(tmp_path / "IMG_20260101")
    (tmp_path / "IMG_20260101.log.json").write_text("{}")
    assert report.unique_base(base) == base + "_2"


def widgets_of(layout):
    out = []
    for i in range(layout.count()):
        w = layout.itemAt(i).widget()
        if w is not None:
            out.append(w)
    return out


def test_case_group_is_in_left_column(win):
    group = win.ed_case.parentWidget()
    assert isinstance(group, QtW.QGroupBox) and group.title().startswith("ケース情報")
    page = group.parentWidget()
    lay = page.layout()
    left, right = lay.itemAt(0).layout(), lay.itemAt(1).layout()
    assert [g.title() for g in widgets_of(left)] == [
        "出力", "ケース情報（E01 ヘッダー / AFF4 メタデータ）", "作業領域", "電源", "終了の知らせ"]
    assert [g.title() for g in widgets_of(right)] == ["性能", "ハッシュ・検証", "メモリ保全（任意）", "BitLocker", "時刻の照合（PC の時計のずれ）"]
    assert all(w.parentWidget() is group for w in (win.ed_case, win.ed_evid, win.ed_exam, win.ed_notes))
    assert win.evid_row.parentWidget() is group and win.ed_desc is not None


# ---------------------------------------------------------------- dropfiles
def test_read_hdrop_with_fake_query():
    paths = ["C:\\証拠\\a.txt", "D:\\dir"]

    def q(h, i, buf, cch):
        if i == 0xFFFFFFFF:
            return len(paths)
        if buf is None:
            return len(paths[i])
        buf.value = paths[i]
        return len(paths[i])
    assert dropfiles.read_hdrop(1, q) == paths


class FakeDll:
    def __init__(self):
        self.calls = []

    def DragAcceptFiles(self, hwnd, on):
        self.calls.append(("accept", hwnd, on))

    def ChangeWindowMessageFilterEx(self, hwnd, msg, action, change):
        self.calls.append(("filter", hwnd, msg, action, change))
        return msg != dropfiles.WM_COPYDATA

    def RevokeDragDrop(self, hwnd):
        self.calls.append(("revoke", hwnd))
        return 0


def test_register_window_calls(monkeypatch):
    fake = FakeDll()
    monkeypatch.setattr(dropfiles, "_win", lambda: {"shell32": fake, "user32": fake, "ole32": fake})
    res = dropfiles.register_window(777)
    assert res == {"accept": True, "revoke": None, "filters": {0x0233: True, 0x004A: False, 0x0049: True}}
    assert ("accept", 777, True) in fake.calls
    assert [c[2:] for c in fake.calls if c[0] == "filter"] == [(0x0233, 1, None), (0x004A, 1, None), (0x0049, 1, None)]
    assert not any(c[0] == "revoke" for c in fake.calls)
    assert dropfiles.register_window(777, revoke_ole=True)["revoke"] is True
    assert dropfiles.register_window(0) == {"accept": False, "filters": {}, "revoke": None}
    monkeypatch.setattr(dropfiles, "_win", lambda: {})
    assert dropfiles.register_window(777)["accept"] is False


def drop_setup(win):
    win.show()
    win.top.setCurrentWidget(win.logical_tab)
    QtW.QApplication.processEvents()
    router = dropfiles.DropRouter()
    router.add(4242, win, win.logical_tab.sources, win.logical_tab.add_dropped)
    return router


def test_router_adds_paths_without_duplicates(win, qapp, tmp_path):
    router = drop_setup(win)
    src = win.logical_tab.sources
    inside = src.mapTo(win, QPoint(6, 6))
    ratio = win.devicePixelRatioF()
    p1, p2 = str(tmp_path / "a"), str(tmp_path / "b")
    assert router.dispatch(4242, [p1, p2, p1], int(inside.x() * ratio), int(inside.y() * ratio)) == 1
    assert win.logical_tab.source_paths() == [os.path.normpath(p1), os.path.normpath(p2)]
    router.dispatch(4242, [p1.upper(), p2], int(inside.x() * ratio), int(inside.y() * ratio))
    assert src.count() == 2
    assert router.dispatch(4242, ["Z:\\x"], 1, 1) == 0 and src.count() == 2
    assert router.dispatch(9999, [p1], int(inside.x() * ratio), int(inside.y() * ratio)) == 0
    win.top.setCurrentWidget(win.bench)
    qapp.processEvents()
    assert router.dispatch(4242, ["Z:\\x"], int(inside.x() * ratio), int(inside.y() * ratio)) == 0
    router.remove(4242, win)
    assert not router.has(4242)


def test_native_filter_queues_drop(win, qapp, tmp_path):
    router = drop_setup(win)
    src = win.logical_tab.sources
    inside = src.mapTo(win, QPoint(6, 6))
    ratio = win.devicePixelRatioF()
    pt = (int(inside.x() * ratio), int(inside.y() * ratio))
    p = str(tmp_path / "dropped")
    flt = dropfiles.DropFilter(router, reader=lambda h: ([p], *pt))
    msg = wt.MSG()
    msg.hWnd, msg.message, msg.wParam = 4242, dropfiles.WM_DROPFILES, 1
    assert flt.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg)) == (True, 0)
    assert src.count() == 0
    qapp.processEvents()
    assert src.count() == 1 and src.item(0).text() == os.path.normpath(p)
    msg.message = 0x0200
    assert flt.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg)) == (False, 0)
    msg.message, msg.hWnd = dropfiles.WM_DROPFILES, 1
    assert flt.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg)) == (False, 0)
    msg.hWnd = 4242
    assert flt.nativeEventFilter(b"xcb_generic_event_t", ctypes.addressof(msg)) == (False, 0)


def test_filedrop_wrapper_registers_and_closes(win, monkeypatch):
    fake = FakeDll()
    monkeypatch.setattr(dropfiles, "_win", lambda: {"shell32": fake, "user32": fake, "ole32": fake})
    fd = dropfiles.FileDrop(win, win.logical_tab.sources, win.logical_tab.add_dropped, elevated=True)
    res = fd.refresh()
    assert res["accept"] and res["revoke"] is True and fd.hwnd == int(win.winId())
    assert dropfiles.router().has(fd.hwnd)
    fd.close()
    assert not dropfiles.router().has(int(win.winId()))


# ---------------------------------------------------------------- folder drop
def test_folder_of(tmp_path):
    f = tmp_path / "a.E01"
    f.write_bytes(b"x")
    assert dropfiles.folder_of([str(tmp_path)]) == os.path.normpath(str(tmp_path))
    assert dropfiles.folder_of([str(f)]) == os.path.normpath(str(tmp_path))
    assert dropfiles.folder_of([str(tmp_path / "none"), str(f)]) == os.path.normpath(str(tmp_path))
    assert dropfiles.folder_of([str(tmp_path / "none")]) is None


def qt_drop(widget, paths):
    from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
    from PySide6.QtGui import QDragEnterEvent, QDropEvent
    md = QMimeData()
    md.setUrls([QUrl.fromLocalFile(p) for p in paths])
    pt = widget.rect().center()
    enter = QDragEnterEvent(pt, Qt.DropAction.CopyAction, md, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QtW.QApplication.sendEvent(widget, enter)
    drop = QDropEvent(QPointF(pt), Qt.DropAction.CopyAction, md, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QtW.QApplication.sendEvent(widget, drop)
    return enter.isAccepted()


def test_folder_drop_on_every_dest_field(win, tmp_path):
    f = tmp_path / "sub" / "x.txt"
    f.parent.mkdir()
    f.write_bytes(b"x")
    fields = [win.ed_dest, win.ed_work, win.memory_tab.ed_dest, win.logical_tab.ed_dest, win.rescue_tab.ed_dest,
              win.convert_tab.ed_dest, win.restore_tab.ed_log, win.org_tab.ed_dest]
    win.org_tab.ed_dest.setText("")
    assert not win.org_tab.ed_dest.isEnabled() and not qt_drop(win.org_tab.ed_dest, [str(tmp_path)])
    assert win.org_tab.ed_dest.text() == ""
    win.org_tab.rows["dest_dir"].setChecked(True)
    for i, ed in enumerate(fields):
        ed.setText("")
        assert qt_drop(ed, [str(tmp_path)]), i
        assert ed.text() == os.path.normpath(str(tmp_path))
        qt_drop(ed, [str(f)])
        assert ed.text() == os.path.normpath(str(f.parent))
    win.ck_log_to_dest.setChecked(True)
    before = win.ed_log.text()
    win.folder_drops[2]._take([str(tmp_path)])
    assert win.ed_log.text() == before
    win.ck_log_to_dest.setChecked(False)
    win.folder_drops[2]._take([str(tmp_path)])
    assert win.ed_log.text() == os.path.normpath(str(tmp_path))


def test_folder_drop_adds_aff4_destinations_once(win, tmp_path):
    win.cb_format.setCurrentText("AFF4")
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    for p in (a, b, a):
        qt_drop(win.aff4_dist, [str(p)])
    assert [win.aff4_dist.item(i).text() for i in range(win.aff4_dist.count())] == [os.path.normpath(str(a)), os.path.normpath(str(b))]


def test_folder_drop_native_route_goes_to_field_under_cursor(win, qapp, tmp_path):
    win.show()
    win.top.setCurrentWidget(win.memory_tab)
    qapp.processEvents()
    router = dropfiles.DropRouter()
    fd = next(d for d in win.folder_drops if d.url.parent() is win.memory_tab.ed_dest)
    router.add(4343, win, win.memory_tab.ed_dest, fd._take)
    inside = win.memory_tab.ed_dest.mapTo(win, QPoint(4, 4))
    ratio = win.devicePixelRatioF()
    assert router.dispatch(4343, [str(tmp_path)], int(inside.x() * ratio), int(inside.y() * ratio)) == 1
    assert win.memory_tab.ed_dest.text() == os.path.normpath(str(tmp_path))
    assert router.dispatch(4343, [str(tmp_path / "x")], 1, 1) == 0


def test_physical_and_rescue_names_start_with_date(win):
    import time
    from simager.gui import main_window as mwmod
    win.ed_base.setText("")
    win.source = {"kind": "disk", "model": "Samsung SSD 870 EVO 1TB"}
    win._source_changed()
    assert win.ed_base.text() == time.strftime("%Y%m%d_")
    assert win.name_row.btn_model.isEnabled()
    win.name_row.btn_model.click()
    assert win.ed_base.text() == time.strftime("%Y%m%d_") + "Samsung_SSD_870_EVO_1TB"
    win.source = {"kind": "image", "label": "x.E01"}
    win._source_changed()
    assert not win.name_row.btn_model.isEnabled()
    assert win.rescue_tab.ed_base.text() == time.strftime("%Y%m%d_")
    assert not win.rescue_tab.name_row.btn_model.isHidden()
    assert mwmod is not None


def test_verify_button_on_result_opens_verify_tab_with_image_and_log(win, tmp_path):
    import json
    img = tmp_path / "20261213_PC.E01"
    vol = tmp_path / "20261213_PC_C.E01"
    for p in (img, vol):
        p.write_bytes(b"EVF\x09\x0d\x0a\xff\x00" + bytes(100))
    log = tmp_path / "20261213_PC_x.log.json"
    log.write_text(json.dumps({
        "spec": {"output": {"format": "E01"}}, "output_files": [str(img), str(vol)],
        "acquisition_hashes": {"md5": "a" * 32, "sha256": "b" * 64}, "source_size": 1000,
        "volume_parts": [{"volume": "C:", "output_files": [str(vol)], "acquisition_hashes": {"md5": "c" * 32}, "source_size": 500}]}),
        encoding="utf-8")
    assert not win.btn_verify_result.isEnabled()
    win.acquired_files = [str(img), str(vol)]
    win.result = {"log_files": [str(tmp_path / "x.log.txt"), str(log)]}
    win._set_view_enabled()
    assert win.btn_verify_result.isEnabled()
    win.verify_acquired(str(vol))
    vt = win.verify_tab
    assert win.top.currentWidget() is vt and vt.ed_image.text() == str(vol)
    assert vt.ed_log.text() == str(log) and vt.ed_md5.text() == "c" * 32 and vt.ed_sha256.text() == ""
    assert vt.expected_size == 500
    win.verify_acquired(str(img))
    assert vt.ed_image.text() == str(img) and vt.ed_md5.text() == "a" * 32 and vt.ed_sha256.text() == "b" * 64
    win.result = None
    win.acquired_files = [str(img)]
    win.verify_acquired()
    assert vt.ed_image.text() == str(img) and vt.ed_log.text() == "" and vt.ed_md5.text() == ""
