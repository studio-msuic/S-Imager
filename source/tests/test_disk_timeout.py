"""Windows disk timeout (disk.sys TimeOutValue): reading, changing, restoring exactly what was there, the tab and the log."""
import os

import pytest

from simager.device import disk_timeout as dt
from test_removable_read import FakePolicyReg


def test_change_and_restore_existing_value():
    reg = FakePolicyReg(values={(dt.KEY, dt.VALUE): 65})
    st = dt.status(reg)
    assert st == {"seconds": 65, "set": True, "managed": False, "previous": None, "error": ""}
    assert "65 秒" in dt.describe(st) and "9 分 45 秒" in dt.describe(st)
    st = dt.set_seconds(15, reg)
    assert st["seconds"] == 15 and st["managed"] and st["previous"] == 65
    assert "変更前: 65 秒" in dt.describe(st)
    dt.set_seconds(20, reg)
    assert reg.values[(dt.STATE_KEY, dt.PREV_VALUE)] == 65
    st = dt.restore(reg)
    assert st["seconds"] == 65 and not st["managed"]
    assert (dt.STATE_KEY, dt.PREV_VALUE) not in reg.values


def test_change_and_restore_absent_value():
    reg = FakePolicyReg()
    st = dt.status(reg)
    assert st["seconds"] is None and st["set"] is False and "値なし" in dt.describe(st)
    dt.set_seconds(10, reg)
    assert reg.values[(dt.KEY, dt.VALUE)] == 10 and reg.values[(dt.STATE_KEY, dt.PREV_VALUE)] == dt.ABSENT
    assert "変更前: 値なし" in dt.describe(dt.status(reg))
    dt.restore(reg)
    assert reg.values == {}


def test_restore_without_record_changes_nothing_and_limits():
    reg = FakePolicyReg(values={(dt.KEY, dt.VALUE): 30})
    dt.restore(reg)
    assert reg.values == {(dt.KEY, dt.VALUE): 30}
    for bad in (dt.MIN_SECONDS - 1, dt.MAX_SECONDS + 1):
        with pytest.raises(ValueError):
            dt.set_seconds(bad, reg)
    assert reg.values == {(dt.KEY, dt.VALUE): 30}


def test_unreadable_registry():
    st = dt.status(FakePolicyReg(fail=True))
    assert st["set"] is None and "判定不能" in dt.describe(st)


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QtW = pytest.importorskip("PySide6.QtWidgets")
    yield QtW.QApplication.instance() or QtW.QApplication([])


@pytest.fixture
def tab(qapp, monkeypatch):
    from simager.gui import main_window as mwmod
    from simager.gui import rescue_tab as rt
    monkeypatch.setattr(mwmod.MainWindow, "refresh_inventory", lambda self: None)
    monkeypatch.setattr(rt.k, "is_admin", lambda: True)
    w = mwmod.MainWindow()
    t = w.rescue_tab
    t.dt_backend = FakePolicyReg(values={(dt.KEY, dt.VALUE): 65})
    t.update_timeout()
    yield t, rt
    w.close()


def test_tab_change_and_restore(tab, monkeypatch):
    t, rt = tab
    assert "65 秒" in t.lbl_timeout.text() and t.btn_timeout.isEnabled() and not t.btn_timeout_restore.isEnabled()
    asked = []
    monkeypatch.setattr(rt.QMessageBox, "question", lambda *a: asked.append(a[2]) or rt.QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(rt.QMessageBox, "information", lambda *a: None)
    t.sp_timeout.setValue(12)
    t.change_timeout()
    assert "12 秒" in asked[0] and "1 分 48 秒" in asked[0] and "再起動" in asked[0]
    assert t.dt_backend.values[(dt.KEY, dt.VALUE)] == 12
    assert "変更前: 65 秒" in t.lbl_timeout.text() and t.btn_timeout_restore.isEnabled()
    t.restore_timeout()
    assert t.dt_backend.values[(dt.KEY, dt.VALUE)] == 65 and not t.btn_timeout_restore.isEnabled()


def test_tab_declined_and_not_admin(tab, monkeypatch):
    t, rt = tab
    monkeypatch.setattr(rt.QMessageBox, "question", lambda *a: rt.QMessageBox.StandardButton.No)
    t.change_timeout()
    assert t.dt_backend.values == {(dt.KEY, dt.VALUE): 65}
    monkeypatch.setattr(rt.k, "is_admin", lambda: False)
    t.update_timeout()
    assert not t.btn_timeout.isEnabled() and not t.sp_timeout.isEnabled() and "管理者" in t.btn_timeout.toolTip()
