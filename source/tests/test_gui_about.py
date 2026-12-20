"""About dialog: the MSUIC logo is drawn, the header button opens it, license texts open inside the dialog."""
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")

sys.path.insert(0, os.path.dirname(__file__))
from test_gui_memory import qapp, win  # noqa: E402,F401

from simager.gui import about  # noqa: E402
from simager.winapi.fileinfo import long_path  # noqa: E402

NAVY, WHITE = (0x1B, 0x39, 0x69), (0xFF, 0xFF, 0xFF)


def colors(pm):
    img = pm.toImage()
    ink, navy, white = 0, 0, 0
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            c = img.pixelColor(x, y)
            if c.alpha() < 250:
                continue
            ink += 1
            rgb = (c.red(), c.green(), c.blue())
            navy += max(abs(a - b) for a, b in zip(rgb, NAVY)) < 12
            white += min(rgb) > 243
    return ink / (((img.height() + 1) // 2) * ((img.width() + 1) // 2)), navy, white


@pytest.mark.parametrize("name,dark", [("msuic_full", False), ("msuic_full_on_dark", True), ("msuic_mark", False),
                                       ("msuic_mark_on_dark", True)])
def test_logo_is_drawn(qapp, name, dark):
    pm = about.logo(name, height=60)
    assert round(pm.height() / pm.devicePixelRatio()) == 60
    ink, navy, white = colors(pm)
    assert 0.1 < ink < 0.7, name
    assert (navy == 0 and white > 0) if dark else (navy > 0 and white == 0), name


@pytest.mark.parametrize("dark", [False, True])
def test_logo_follows_the_window_background(qapp, monkeypatch, tmp_path, dark):
    monkeypatch.setattr(about, "is_dark", lambda: dark)
    d = about.AboutDialog(None, "S-One Imager", "1.0.4", "x", folder=str(tmp_path))
    b = about.credit_button(None, 18, "S-One Imager", lambda: None)
    for pm in (d.logo.pixmap(), b.icon().pixmap(b.iconSize())):
        _, navy, white = colors(pm)
        assert (navy == 0 and white > 0) if dark else (navy > 0 and white == 0)


def test_header_button_opens_about(win, monkeypatch):
    shown = []
    monkeypatch.setattr(about.AboutDialog, "exec", lambda self: shown.append(self) or 0)
    b = win.btn_credit
    assert b.text() == "© 2026 msuic" and not b.icon().isNull()
    assert b.parentWidget().objectName() == "header"
    b.click()
    d = shown[0]
    assert d.windowTitle() == "S-Imager について"
    assert about.COPYRIGHT in d.lines and not d.logo.pixmap().isNull()
    shown_text = "\n".join(lab.text() for lab in d.lgpl.findChildren(QtW.QLabel))
    assert all(f"{name}  {owner}" in shown_text for name, owner in about.LGPL_PARTS)
    assert "licenses" in shown_text and "LGPL" in shown_text


def write(path, text):
    with open(long_path(path), "w", encoding="utf-8") as f:
        f.write(text)


@pytest.mark.parametrize("deep", [False, True])
def test_license_texts_open_inside_the_dialog(qapp, tmp_path, monkeypatch, deep):
    folder = str(tmp_path)
    if deep:
        folder = os.path.join(folder, *["配布フォルダ_" + "x" * 40] * 6)
        os.makedirs(long_path(folder))
        assert len(folder) > 260
    write(os.path.join(folder, "LICENSE.txt"), "Apache License\nVersion 2.0")
    write(os.path.join(folder, "THIRD_PARTY_NOTICES.txt"), "\ufeffPySide6 — LGPL-3.0")
    opened = []
    monkeypatch.setattr(about.TextDialog, "exec", lambda self: opened.append(self.text.toPlainText()) or 0)
    d = about.AboutDialog(None, "S-Imager", "0.1.0", "x", folder=folder)
    assert not d.btn_license.isHidden() and not d.btn_notices.isHidden()
    d.btn_license.click()
    d.btn_notices.click()
    assert opened == ["Apache License\nVersion 2.0", "PySide6 — LGPL-3.0"]


def test_missing_license_files_hide_their_buttons(qapp, tmp_path):
    d = about.AboutDialog(None, "S-Imager", "0.1.0", "x", folder=str(tmp_path))
    assert d.btn_license.isHidden() and d.btn_notices.isHidden()


@pytest.mark.parametrize("lang", ["ja", "en"])
def test_no_line_of_the_dialog_is_cut_off(qapp, lang):
    from simager import i18n
    i18n.set_language(lang)
    try:
        d = about.AboutDialog(None, "S-One Imager", "1.0.5", "x")
        d.show()
        qapp.processEvents()
        for lab in d.findChildren(QtW.QLabel):
            if lab.wordWrap():
                assert lab.height() >= lab.heightForWidth(lab.width()), lab.text()
        d.close()
    finally:
        i18n.set_language("ja")
