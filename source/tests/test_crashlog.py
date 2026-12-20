import faulthandler
import sys
from contextlib import contextmanager

import pytest

from simager import crashlog
from simager.device import bitlocker_keys


@pytest.fixture
def state(tmp_path):
    was = faulthandler.is_enabled()
    f = open(tmp_path / "crash.txt", "w", encoding="utf-8")
    yield f
    crashlog.disable()
    f.close()
    if was:
        faulthandler.enable(sys.__stderr__)   # sys.stderr is pytest's capture file, closed after this test


def test_suspended_disables_then_reenables(state):
    crashlog.enable(state)
    assert faulthandler.is_enabled()
    with crashlog.suspended():
        assert not faulthandler.is_enabled()
    assert faulthandler.is_enabled()


def test_nested_reenables_after_outer(state):
    crashlog.enable(state)
    with crashlog.suspended():
        with crashlog.suspended():
            assert not faulthandler.is_enabled()
        assert not faulthandler.is_enabled()
    assert faulthandler.is_enabled()


def test_not_enabled_stays_disabled(state):
    crashlog.disable()
    assert not faulthandler.is_enabled()
    with crashlog.suspended():
        assert not faulthandler.is_enabled()
    assert not faulthandler.is_enabled()


def test_reenable_survives_exception(state):
    crashlog.enable(state)
    with pytest.raises(ValueError):
        with crashlog.suspended():
            raise ValueError
    assert faulthandler.is_enabled()


def test_wmi_read_all_runs_suspended(state, monkeypatch):
    seen = []

    @contextmanager
    def rec():
        seen.append("in")
        try:
            yield
        finally:
            seen.append("out")

    monkeypatch.setattr(crashlog, "suspended", rec)
    monkeypatch.setitem(sys.modules, "pythoncom", None)
    with pytest.raises(bitlocker_keys.ProviderError):
        bitlocker_keys.WmiProvider().read_all()
    assert seen == ["in", "out"]


def test_unhandled_exception_is_written_and_the_hook_survives_a_closed_file(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(sys, "__excepthook__", lambda *a: None)
    p = tmp_path / "gui.txt"
    f = open(p, "w", encoding="utf-8")
    crashlog.log_unhandled(f)
    try:
        raise TypeError("スロットの例外")
    except TypeError:
        sys.excepthook(*sys.exc_info())
    f.close()
    text = p.read_text(encoding="utf-8")
    assert "TypeError: スロットの例外" in text and "test_crashlog.py" in text
    sys.excepthook(ValueError, ValueError("x"), None)          # after the file was closed: nothing is raised
