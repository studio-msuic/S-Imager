"""No system sleep while S-Imager works (PowerSetRequest / SetThreadExecutionState)."""
import ctypes
import ctypes.wintypes as wt
import json
import os
import subprocess
import sys
import time

import pytest

from simager.winapi.power import KeepAwake

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ES_SYSTEM_REQUIRED = 0x1


def system_state() -> int:
    v = wt.ULONG(0)
    assert ctypes.WinDLL("powrprof").CallNtPowerInformation(16, None, 0, ctypes.byref(v), 4) == 0
    return v.value


def test_keep_awake_sets_and_clears_system_required():
    k = KeepAwake("S-Imager test")
    with k:
        assert k.active
        assert system_state() & ES_SYSTEM_REQUIRED
    assert not k.active


def test_engine_keeps_pc_awake_while_working(tmp_path):
    path = tmp_path / "src.raw"
    with open(path, "wb") as f:
        for _ in range(64):
            f.write(os.urandom(4 << 20))
    spec = {"source": {"kind": "image", "image_paths": [str(path)], "label": "t"},
            "output": {"format": "E01", "dest_dir": str(tmp_path / "d"), "base_name": "P", "compression": "deflate",
                       "level": 9, "segment_size": 0},
            "perf": {"block_size": 1 << 20, "queue_depth": 2, "workers": 1, "buffer_mb": 8},
            "hashes": ["md5"], "verify": True, "case": {},
            "work_dir": str(tmp_path / "w"), "log_dir": str(tmp_path / "l")}
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    p = subprocess.Popen([sys.executable, "-m", "simager.engine.main"], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
    p.stdin.write((json.dumps(spec) + "\n").encode())
    p.stdin.flush()
    seen_awake = False
    for line in p.stdout:
        ev = json.loads(line)
        if ev["type"] == "log" and "スリープを止めています" in ev["message"]:
            seen_awake = True
        if ev["type"] == "progress":
            assert system_state() & ES_SYSTEM_REQUIRED
        if ev["type"] == "result":
            assert ev["result"]["status"] == "COMPLETE"
            break
    p.stdin.close()
    p.wait(60)
    assert seen_awake


def test_gui_prevent_sleep_option(monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QtW = pytest.importorskip("PySide6.QtWidgets")
    app = QtW.QApplication.instance() or QtW.QApplication([])
    from simager.gui import main_window as mwmod
    import time as _t
    w = mwmod.MainWindow()
    t0 = _t.time()
    while not w.btn_refresh.isEnabled() and _t.time() - t0 < 60:
        app.processEvents()
        _t.sleep(0.02)
    w.ck_awake.setChecked(True)
    assert w.app_awake.active and system_state() & ES_SYSTEM_REQUIRED
    w.ck_awake.setChecked(False)
    assert not w.app_awake.active
    w.ck_awake.setChecked(True)
    assert w.app_awake.active
    w.close()
    assert not w.app_awake.active
