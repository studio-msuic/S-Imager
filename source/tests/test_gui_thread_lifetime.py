"""A background thread that outlives the widget which started it must not end the program.

Each case runs in a child process: the failures being guarded against are Qt fatal errors
(exit code 0xC0000409), which would take the test run down with them.
"""
import os
import subprocess
import sys

import pytest

pytest.importorskip("PySide6.QtWidgets")
SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")

HEAD = r"""
import gc, os, sys, threading, time, types
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["SIMAGER_LANG"] = "ja"
from PySide6.QtWidgets import QApplication
app = QApplication([])
from simager.gui import threads


def pump(cond, sec=20):
    t0 = time.time()
    while not cond() and time.time() - t0 < sec:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
"""

SMART = HEAD + r"""
from simager.gui import smart_view
gate = threading.Event()
smart_view.smart.read_disk_with_timeout = lambda d, sec: (gate.wait(20), {"health": None})[1]


def start():
    c = smart_view.SmartCache()
    assert c.request(types.SimpleNamespace(number=0, serial="S")) is None


start()
gc.collect()
assert threads.running() == 1
gate.set()
pump(lambda: threads.running() == 0)
gc.collect()
pump(lambda: False, 0.3)
assert threads.running() == 0
print("ok")
"""

CHECK = HEAD + r"""
from PySide6.QtWidgets import QWidget
from simager.gui.safety_view import CheckThread
gate = threading.Event()
seen = []


class Owner(QWidget):
    def __init__(self):
        super().__init__()
        self.threads = []

    def go(self):
        t = CheckThread(1, lambda: gate.wait(20))
        t.done.connect(self.done)
        t.finished.connect(self.fin)
        self.threads.append(t)
        threads.keep_until_finished(t)
        t.start()

    def done(self, *a):
        seen.append("done")

    def fin(self):
        seen.append("finished")


def start(keep):
    o = Owner()
    o.go()
    return o if keep else None


kept = start(True)
start(False)
gc.collect()
assert threads.running() == 2
gate.set()
pump(lambda: threads.running() == 0)
gc.collect()
pump(lambda: False, 0.3)
assert threads.running() == 0 and sorted(seen) == ["done", "finished"], seen
print("ok")
"""


@pytest.mark.parametrize("script", [SMART, CHECK], ids=["smart_cache", "check_thread"])
def test_owner_gone_before_the_thread_finishes(script):
    env = dict(os.environ, PYTHONPATH=SRC, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=120)
    assert r.returncode == 0 and r.stdout.strip().endswith("ok"), (r.returncode, r.stdout[-500:], r.stderr[-1500:])
