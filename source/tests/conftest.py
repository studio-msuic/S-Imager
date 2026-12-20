import hashlib
import os
import random

import pytest

# the tests check the Japanese texts; the English UI is covered by test_i18n.py
os.environ["SIMAGER_LANG"] = "ja"
os.environ["SIMAGER_NO_SOUND"] = "1"


_program_root = [""]
_program_count = __import__("itertools").count(1)


@pytest.fixture(scope="session", autouse=True)
def _program_folders_in_temp(tmp_path_factory):
    """The GUI saves its settings next to the program (work\\settings): keep the tests out of the real folder."""
    from simager import config
    real = config.app_root()
    _program_root[0] = str(tmp_path_factory.mktemp("program"))
    orig = config.default_work_dir, config.default_log_dir
    here = lambda: _program_root[0] if config.app_root() == real else config.app_root()
    config.default_work_dir = lambda: os.path.join(here(), "work")
    config.default_log_dir = lambda: os.path.join(here(), "logs")
    yield
    config.default_work_dir, config.default_log_dir = orig


@pytest.fixture(autouse=True)
def _fresh_program_folder(_program_folders_in_temp, tmp_path_factory):
    """Each test starts from no saved settings, as on a newly copied program."""
    _program_root[0] = os.path.join(str(tmp_path_factory.getbasetemp()), "program", str(next(_program_count)))


@pytest.fixture(autouse=True)
def _no_leftover_check_at_start(monkeypatch):
    """The start-up look at this PC's settings is tested on its own (test_rollback.py), with fakes."""
    try:
        from simager.gui import main_window
    except Exception:
        return
    monkeypatch.setattr(main_window.MainWindow, "check_leftovers_at_start", False)


def make_test_image(path: str, size: int, seed: int = 1) -> dict:
    """Mixed content: zeros, text-like (compressible) and random (incompressible) regions."""
    rnd = random.Random(seed)
    md5, sha = hashlib.md5(), hashlib.sha256()
    with open(path, "wb") as f:
        written = 0
        while written < size:
            n = min(size - written, rnd.choice([4096, 65536, 1 << 20]))
            kind = rnd.randrange(3)
            if kind == 0:
                data = bytes(n)
            elif kind == 1:
                data = (b"forensic evidence sector %08d " % (written // 512) * (n // 30 + 1))[:n]
            else:
                data = rnd.randbytes(n)
            f.write(data)
            md5.update(data)
            sha.update(data)
            written += n
    return {"md5": md5.hexdigest(), "sha256": sha.hexdigest(), "size": size}


LONG_PART = "長い パス 試験_" + "あ" * 40


@pytest.fixture
def long_dir(tmp_path):
    """A folder whose full path is well over 260 characters (Japanese and spaces)."""
    from simager.winapi.fileinfo import long_path
    p = os.path.join(str(tmp_path), *[LONG_PART] * 4)
    os.makedirs(long_path(p))
    assert len(p) > 300
    return p


def unc_forms(path: str) -> list[str]:
    r"""``C:\x\y`` as ``\\localhost\C$\x\y`` and ``//localhost/C$/x/y``."""
    drive, rest = os.path.splitdrive(os.path.abspath(path))
    back = "\\\\localhost\\" + drive[0] + "$" + rest
    return [back, back.replace("\\", "/")]


@pytest.fixture
def image_file(tmp_path):
    def _make(size=48 << 20, seed=1, name="src.raw"):
        p = str(tmp_path / name)
        info = make_test_image(p, size, seed)
        info["path"] = p
        return info
    return _make


@pytest.fixture(autouse=True)
def _no_real_defrag_task(request, monkeypatch):
    """Keeps the tests away from the real ScheduledDefrag task (PowerShell / schtasks)."""
    if request.module.__name__.endswith("test_defrag_pause"):
        return
    import datetime
    from simager.device import defrag_pause as dp
    now = datetime.datetime.now(datetime.timezone.utc)
    monkeypatch.setattr(dp, "task_info", lambda run=None: {"enabled": True, "period": dp.DEFAULT_PERIOD,
                                                           "last_run": now, "error": ""})

    def refuse(action, run):
        raise AssertionError("schtasks must not run in tests")
    monkeypatch.setattr(dp, "_schtasks", refuse)


@pytest.fixture(autouse=True)
def _no_real_pc_info(request, monkeypatch):
    """Keeps the tests away from the real WMI / WTS of this PC."""
    if request.module.__name__.endswith("test_pcinfo"):
        return
    from simager.device import pcinfo
    monkeypatch.setattr(pcinfo, "collect", lambda query=None, sessions=None: {
        "collected_at": "2026-12-13 10:00:00+0900", "collected_at_utc": "2026-12-13 01:00:00", "errors": {}})


@pytest.fixture(autouse=True)
def _no_real_ntp(request, monkeypatch):
    """Keeps the tests off the network (time servers)."""
    if request.module.__name__.endswith("test_ntp"):
        return
    from simager.device import ntp
    monkeypatch.setattr(ntp, "check", lambda servers=ntp.SERVERS, q=None: {
        "server": None, "tried": list(servers), "errors": {s: "test" for s in servers}})
