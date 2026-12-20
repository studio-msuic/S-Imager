"""Theme: every tool tab has an icon, start / cancel buttons are marked, the stylesheet's assets exist."""
import os
import re
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")

sys.path.insert(0, os.path.dirname(__file__))
from test_gui_memory import qapp, win  # noqa: E402,F401

from simager.gui import theme  # noqa: E402


def test_every_tool_tab_has_an_icon(win):
    top = win.top
    assert top.count() >= 7 and all(top.tabText(i) in theme.TOOL_ICONS for i in range(top.count()))
    for i in range(top.count()):
        assert not top.tabIcon(i).isNull()
        assert not top.tabIcon(i).pixmap(24, 24).toImage().isNull()


def test_icons_are_drawn(qapp):
    for name in theme.ICONS:
        img = theme._render(name, 32, None).toImage()
        opaque = sum(img.pixelColor(x, y).alpha() > 0 for x in range(32) for y in range(32))
        assert 40 < opaque < 32 * 32 * 0.7, name


def test_start_and_cancel_buttons_are_marked(win):
    for o in (win, win.logical_tab, win.memory_tab, win.rescue_tab, win.convert_tab):
        assert o.btn_start.property("primary") is True and o.btn_cancel.property("danger") is True
    assert win.verify_tab.btn.property("primary") is True and win.bench.btn.property("primary") is True
    assert win.memory_tab.banner.objectName() == "banner" and win.result_banner.objectName() == "banner"


def test_header_shows_admin_state(win):
    assert win.findChild(QtW.QLabel, "appTitle").text() == "S-Imager"
    chips = [c for c in (win.findChild(QtW.QLabel, "chipOk"), win.findChild(QtW.QLabel, "chipWarn")) if c]
    assert len(chips) == 1


def test_stylesheet_assets_exist(qapp):
    qss = theme._arrows()
    paths = re.findall(r"url\(([^)]+)\)", qss)
    assert paths and all(os.path.isfile(p) for p in paths)
