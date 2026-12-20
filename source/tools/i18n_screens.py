"""Open the main window in one language on an offscreen display; list leftover Japanese, optionally save screenshots.

    .venv\\Scripts\\python tools\\i18n_screens.py en [--shots <folder>]

Prints a JSON object {"leftover": [...], "shots": [...]}.  Paths of this machine (program folder,
user folders) are removed before checking, since they are data, not UI text.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time

lang = sys.argv[1]
shots = sys.argv[sys.argv.index("--shots") + 1] if "--shots" in sys.argv else ""
os.environ["SIMAGER_LANG"] = lang
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QApplication, QComboBox, QGroupBox, QLabel, QLineEdit,  # noqa: E402
                             QPlainTextEdit, QTableWidget, QTabWidget, QTextEdit, QTreeWidget, QWidget)

JP = re.compile(r"[、-ヿ㐀-鿿！-｠]")
LOCAL = [p for p in {ROOT, os.path.expanduser("~"), os.path.dirname(sys.executable), sys.executable} if p]


def strip_paths(s: str) -> str:
    for p in sorted(LOCAL, key=len, reverse=True):
        for v in (p, p.replace("\\", "/"), p.replace("\\", "¥")):
            s = s.replace(v, "<path>")
    return re.sub(r"[A-Za-z]:[\\/][^\s\"'<>|]*", "<path>", s)


def texts(w: QWidget):
    if w.objectName() == "language":
        return
    yield w.toolTip()
    yield w.windowTitle() if w.isWindow() else ""
    if isinstance(w, (QLabel, QAbstractButton)):
        yield w.text()
    if isinstance(w, QGroupBox):
        yield w.title()
    if isinstance(w, QLineEdit):
        yield w.placeholderText()
    if isinstance(w, (QPlainTextEdit, QTextEdit)):
        yield w.placeholderText()
        yield w.toPlainText()
    if isinstance(w, QComboBox):
        for i in range(w.count()):
            yield w.itemText(i)
            yield str(w.itemData(i, Qt.ItemDataRole.ToolTipRole) or "")
    if isinstance(w, QTabWidget):
        for i in range(w.count()):
            yield w.tabText(i)
            yield w.tabToolTip(i)
    if isinstance(w, QTableWidget):
        for i in range(w.columnCount()):
            it = w.horizontalHeaderItem(i)
            yield it.text() if it else ""
    if isinstance(w, QTreeWidget):
        h = w.headerItem()
        for i in range(w.columnCount()):
            yield h.text(i)


def main() -> int:
    app = QApplication(sys.argv[:1])
    from simager.gui import theme
    theme.apply(app)
    from simager.gui.main_window import MainWindow
    w = MainWindow()
    w.resize(1280, 860)
    w.show()
    t = time.time()
    while not w.btn_refresh.isEnabled() and time.time() - t < 120:
        app.processEvents()
        time.sleep(0.05)
    app.processEvents()
    left = set()
    for x in [w] + w.findChildren(QWidget):
        for s in texts(x):
            s = strip_paths(s or "")
            if JP.search(s):
                left.add(f"{type(x).__name__}[{x.objectName()}]: {s[:200]}")
    for s in (w.statusBar().currentMessage(),):
        s = strip_paths(s)
        if JP.search(s):
            left.add(f"statusbar: {s[:200]}")
    saved = []
    if shots:
        os.makedirs(shots, exist_ok=True)
        for i in range(w.top.count()):
            w.top.setCurrentIndex(i)
            app.processEvents()
            if w.top.widget(i) is w.tabs:
                for j in range(w.tabs.count()):
                    w.tabs.setCurrentIndex(j)
                    app.processEvents()
                    p = os.path.join(shots, f"{lang}_{i}{chr(97 + j)}.png")
                    w.grab().save(p)
                    saved.append(p)
                w.tabs.setCurrentIndex(0)
            else:
                p = os.path.join(shots, f"{lang}_{i}.png")
                w.grab().save(p)
                saved.append(p)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"leftover": sorted(left), "shots": saved}, ensure_ascii=False))
    sys.stdout.flush()
    w.close()
    os._exit(0)


if __name__ == "__main__":
    main()
