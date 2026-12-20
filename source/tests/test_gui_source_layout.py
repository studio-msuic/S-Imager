"""Source tab: the disk list keeps its rows on small screens; the lower pane can move to its own window."""
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")


@pytest.fixture(scope="module")
def qapp():
    app = QtW.QApplication.instance() or QtW.QApplication([])
    yield app


def pump(app, sec=0.3):
    t = time.time()
    while time.time() - t < sec:
        app.processEvents()
        time.sleep(0.02)


@pytest.fixture
def win(qapp, monkeypatch):
    from simager.gui import main_window as mwmod
    saved = {}
    monkeypatch.setattr(mwmod.config, "save_settings", lambda work, s: saved.update(s))
    w = mwmod.MainWindow()
    t = time.time()
    while not w.btn_refresh.isEnabled() and time.time() - t < 60:
        qapp.processEvents()
        time.sleep(0.02)
    w.resize(1280, 680)
    w.show()
    pump(qapp)
    yield w, saved
    w.close()
    pump(qapp, 0.1)


def rows_visible(t, h):
    rh = t.rowHeight(0)
    return (h - t.horizontalHeader().height() - t.horizontalScrollBar().sizeHint().height()) // rh


def test_disk_list_gets_its_rows_before_the_lower_pane(qapp, win):
    w, _ = win
    from simager.gui.main_window import ro_item
    w.disk_table.setRowCount(6)
    w.vol_table.setRowCount(8)
    for t in (w.disk_table, w.vol_table):
        for r in range(t.rowCount()):
            t.setItem(r, 0, ro_item(str(r)))
    w.src_split.setSizes([60, 300, 400])
    w._fit_source_tables()
    pump(qapp)
    assert rows_visible(w.disk_table, w.disk_table.height()) >= min(6, rows_visible(w.disk_table, 10 ** 6))
    assert w.vol_table.height() > 0 and w.src_split.sizes()[2] >= 100
    pump(qapp)
    assert w.src_groups[0].title() == "物理ディスク（6 台）"


def test_title_warns_when_disks_are_hidden(qapp, win):
    w, _ = win
    from simager.gui.main_window import ro_item
    w.disk_table.setRowCount(30)
    for r in range(30):
        w.disk_table.setItem(r, 0, ro_item(str(r)))
    w._fit_source_tables()
    pump(qapp)
    assert "入りきらない台があります" in w.src_groups[0].title()
    w.disk_table.setRowCount(2)
    pump(qapp)
    assert w.src_groups[0].title() == "物理ディスク（2 台）"


def test_lower_pane_moves_to_its_own_window_and_back(qapp, win):
    w, saved = win
    det = w.src_detail_tabs
    disk_before = w.src_split.sizes()[0] + w.src_split.sizes()[1]
    w.btn_detach.click()
    pump(qapp)
    assert w.detail_win is not None and det.window() is w.detail_win
    assert w.src_split.widget(2) is w.detail_bar
    assert saved.get("source_detail_detached") is True
    assert w.src_split.sizes()[0] + w.src_split.sizes()[1] > disk_before
    w.detail_win.close()
    pump(qapp)
    assert w.detail_win is None and w.src_split.widget(2) is det and det.window() is w
    assert saved.get("source_detail_detached") is False
    assert saved.get("source_detail_geometry")
