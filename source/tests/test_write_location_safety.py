"""Point 1: nothing (log / crash log / settings / tmp) is written to a location that is on
the acquisition source or that could not be confirmed safe.

* the engine opens its crash log only after the log folder is confirmed safe;
* a BLOCKED job keeps writing its log when the log folder is safe, and withholds it
  (reporting over IPC only) when the folder is the source disk;
* the GUI re-checks right before it creates the work folder / saves settings, so a
  mount change after the safety check does not lead to a write.

No real disk is touched: a fake resolver maps paths to physical disk numbers.
"""
import os

import pytest

from simager.engine import job as jobmod
from simager.engine import main as engine_main
from simager.safety import checks
from simager.safety.paths import Location


class Resolver(checks.Resolver):
    """Everything under ``src_root`` is on PhysicalDrive0 (the source); the rest on PhysicalDrive1."""

    def __init__(self, src_root, admin=True, unknown_root=None):
        self.src_root = os.path.normcase(str(src_root))
        self.unknown_root = os.path.normcase(str(unknown_root)) if unknown_root else None
        self.admin = admin

    def resolve(self, path):
        p = os.path.normcase(os.path.abspath(path))
        if self.unknown_root and p.startswith(self.unknown_root):
            return Location(path=path, kind="unknown", errors=["模擬: 解決不能"])
        return Location(path=path, kind="local", disk_numbers=[0 if p.startswith(self.src_root) else 1])

    def runtime_paths(self):
        return []

    def is_admin(self):
        return self.admin


def disk_spec(tmp_path, log_dir, work_dir=None):
    return {"source": {"kind": "disk", "mode": "disk", "label": "PD0", "device_path": r"\\.\PhysicalDrive0",
                       "fingerprint": {"number": 0}, "size": 1 << 20},
            "output": {"format": "RAW", "dest_dir": str(tmp_path / "dest"), "base_name": "EV",
                       "compression": "none", "level": 1, "segment_size": 0},
            "perf": {"block_size": 1 << 20, "queue_depth": 2, "workers": 1, "buffer_mb": 8},
            "hashes": ["md5", "sha256"], "verify": False, "case": {}, "bitlocker_targets": [],
            "work_dir": str(work_dir or tmp_path / "work"), "log_dir": str(log_dir)}


# ---------------------------------------------------------------- classification

def test_write_safety_same_disk_is_unsafe(tmp_path):
    res = Resolver(tmp_path / "srcdisk")
    rep = checks.write_safety(disk_spec(tmp_path, tmp_path / "srcdisk" / "logs"), res)
    assert not rep.can_start
    assert any(i.status == checks.UNSAFE for i in rep.items)
    assert not checks.log_destination_safe(disk_spec(tmp_path, tmp_path / "srcdisk" / "logs"), res)


def test_write_safety_other_disk_is_safe(tmp_path):
    res = Resolver(tmp_path / "srcdisk")
    rep = checks.write_safety(disk_spec(tmp_path, tmp_path / "logs"), res)
    assert rep.can_start and all(i.status == checks.SAFE for i in rep.items)


def test_write_safety_unresolvable_is_not_safe(tmp_path):
    """A location that cannot be confirmed (UNKNOWN) must not be treated as safe."""
    res = Resolver(tmp_path / "srcdisk", unknown_root=tmp_path / "mystery")
    assert not checks.log_destination_safe(disk_spec(tmp_path, tmp_path / "mystery" / "logs"), res)


def test_work_dir_on_source_blocks_but_safe_log_is_kept(tmp_path, fake_source):
    """An unsafe work folder blocks the job; the log still goes to the (safe) log folder."""
    res = Resolver(tmp_path / "srcdisk")
    spec = disk_spec(tmp_path, tmp_path / "logs", work_dir=tmp_path / "srcdisk" / "work")
    assert checks.log_destination_safe(spec, res)
    r = jobmod.Job(spec, lambda e: None, resolver=res).run()
    assert r["status"] == "BLOCKED"
    assert any(i["status"] == checks.UNSAFE and i["path"] == str(tmp_path / "srcdisk" / "work")
               for i in r["safety"]["items"])
    assert r.get("log_files") and all(os.path.isfile(f) for f in r["log_files"])
    assert not os.path.exists(tmp_path / "srcdisk" / "work")


def test_source_spec_from_spec_covers_logical_and_memory(tmp_path, monkeypatch):
    res = Resolver(tmp_path / "srcdisk")
    logical = {"mode": "logical", "sources": [str(tmp_path / "srcdisk" / "files")],
               "log_dir": str(tmp_path / "srcdisk" / "logs")}
    assert not checks.log_destination_safe(logical, res)
    logical["log_dir"] = str(tmp_path / "usb" / "logs")
    assert checks.log_destination_safe(logical, res)
    monkeypatch.setenv("SystemRoot", str(tmp_path / "srcdisk" / "Windows"))
    memory = {"mode": "memory", "log_dir": str(tmp_path / "srcdisk" / "logs")}
    assert not checks.log_destination_safe(memory, res)
    memory["log_dir"] = str(tmp_path / "usb" / "logs")
    assert checks.log_destination_safe(memory, res)


def test_safe_to_write_logs_never_raises(tmp_path):
    class Broken(Resolver):
        def resolve(self, path):
            raise OSError("模擬: 解決中の例外")
    assert checks.safe_to_write_logs(disk_spec(tmp_path, tmp_path / "logs"), Broken(tmp_path)) is False


# ---------------------------------------------------------------- engine crash log

def test_engine_crash_log_not_created_on_unsafe_location(tmp_path, monkeypatch):
    log_dir = tmp_path / "srcdisk" / "logs"
    monkeypatch.setattr(checks, "Resolver", lambda: Resolver(tmp_path / "srcdisk"))
    events = []
    crash = engine_main.prepare_crash_log(disk_spec(tmp_path, log_dir), events.append)
    assert crash is None
    assert not os.path.exists(log_dir)                          # not even the folder
    assert any(e["type"] == "log_dir_unsafe" for e in events)  # reported over IPC instead


def test_engine_crash_log_created_on_safe_location(tmp_path, monkeypatch):
    from simager import crashlog
    log_dir = tmp_path / "logs"
    monkeypatch.setattr(checks, "Resolver", lambda: Resolver(tmp_path / "srcdisk"))
    events = []
    crash = engine_main.prepare_crash_log(disk_spec(tmp_path, log_dir), events.append)
    try:
        assert crash is not None and os.path.isfile(crash.name)
        from simager.winapi.fileinfo import display_path
        assert os.path.dirname(display_path(crash.name)) == str(log_dir / "crash")
        assert not any(e["type"] == "log_dir_unsafe" for e in events)
    finally:
        crashlog.disable()
        crashlog.close_file(crash)
    assert os.path.isdir(log_dir) and not os.path.exists(log_dir / "crash")


def test_crash_file_of_a_deep_japanese_folder_is_opened_and_cleaned_up(tmp_path):
    from simager import crashlog
    deep = tmp_path / ("証拠フォルダ　長い名前" * 6) / ("階層" * 40)
    folder = str(deep / "crash")
    assert len(folder) > 260
    f = crashlog.open_file(folder, "engine_1.txt")
    assert f is not None
    crashlog.close_file(f)
    from simager.winapi.fileinfo import long_path as L
    assert not os.path.exists(L(folder)) and os.path.isdir(L(str(deep)))
    f = crashlog.open_file(folder, "engine_2.txt")
    f.write("boom")
    crashlog.close_file(f)
    assert os.listdir(L(folder)) == ["engine_2.txt"]


# ---------------------------------------------------------------- job logs after BLOCKED

@pytest.fixture
def fake_source(monkeypatch):
    def build(spec):
        return checks.SourceSpec("disk", "PD0", [0], identity_status=checks.SAFE), []
    monkeypatch.setattr(jobmod, "build_source_spec", build)
    monkeypatch.setattr(jobmod, "_dest_volume_info", lambda p: ("NTFS", 100 << 30))


def test_blocked_job_withholds_log_on_source_disk(tmp_path, fake_source):
    log_dir = tmp_path / "srcdisk" / "logs"
    events = []
    r = jobmod.Job(disk_spec(tmp_path, log_dir), events.append, resolver=Resolver(tmp_path / "srcdisk")).run()
    assert r["status"] == "BLOCKED"
    assert not os.path.exists(log_dir)                          # nothing written onto the source disk
    assert "log_files" not in r
    assert any(e["type"] == "result" for e in events)          # the result still reaches the GUI


def test_blocked_job_keeps_log_when_location_is_safe(tmp_path, fake_source):
    """Blocked for another reason (no admin rights) but the log folder is safe: the log is kept."""
    log_dir = tmp_path / "logs"
    r = jobmod.Job(disk_spec(tmp_path, log_dir), lambda e: None,
                   resolver=Resolver(tmp_path / "srcdisk", admin=False)).run()
    assert r["status"] == "BLOCKED"
    assert r.get("log_files") and all(os.path.isfile(f) for f in r["log_files"])
    assert all(os.path.dirname(f) == str(log_dir) for f in r["log_files"])


def test_job_failing_before_its_safety_check_still_checks_the_log_folder(tmp_path, monkeypatch):
    def boom(spec):
        raise RuntimeError("模擬: 取得元の情報を読めない")
    monkeypatch.setattr(jobmod, "build_source_spec", boom)
    res = Resolver(tmp_path / "srcdisk")
    r = jobmod.Job(disk_spec(tmp_path, tmp_path / "srcdisk" / "logs"), lambda e: None, resolver=res).run()
    assert r["status"] == "FAILED" and not os.path.exists(tmp_path / "srcdisk" / "logs")
    r = jobmod.Job(disk_spec(tmp_path, tmp_path / "logs"), lambda e: None, resolver=res).run()
    assert r["status"] == "FAILED" and r.get("log_files")       # the failure itself is still recorded


def rescue_spec(tmp_path, log_dir):
    return dict(disk_spec(tmp_path, log_dir), mode="rescue", rescue={})


def test_rescue_blocked_withholds_log_on_source_disk(tmp_path, fake_source):
    from simager.rescue.job import RescueJob
    log_dir = tmp_path / "srcdisk" / "logs"
    r = RescueJob(rescue_spec(tmp_path, log_dir), lambda e: None, resolver=Resolver(tmp_path / "srcdisk")).run()
    assert r["status"] == "BLOCKED" and not os.path.exists(log_dir) and not r.get("log_files")


def test_rescue_blocked_keeps_log_when_location_is_safe(tmp_path, fake_source):
    from simager.rescue.job import RescueJob
    r = RescueJob(rescue_spec(tmp_path, tmp_path / "logs"), lambda e: None,
                  resolver=Resolver(tmp_path / "srcdisk", admin=False)).run()
    assert r["status"] == "BLOCKED" and r.get("log_files") and all(os.path.isfile(f) for f in r["log_files"])


def test_logical_blocked_withholds_log_on_source_disk(tmp_path):
    from simager.logical.job import LogicalJob
    src = tmp_path / "srcdisk" / "files"
    src.mkdir(parents=True)
    (src / "a.txt").write_bytes(b"evidence")
    log_dir = tmp_path / "srcdisk" / "logs"
    spec = {"mode": "logical", "sources": [str(src)], "output": {"dest_dir": str(tmp_path / "dest"), "base_name": "L"},
            "perf": {"auto_tune": False}, "work_dir": str(tmp_path / "w"), "log_dir": str(log_dir)}
    r = LogicalJob(spec, lambda e: None, resolver=Resolver(tmp_path / "srcdisk")).run()
    assert r["status"] == "BLOCKED" and not os.path.exists(log_dir) and not r.get("log_files")
    assert sorted(os.listdir(tmp_path / "srcdisk")) == ["files"]   # nothing added next to the evidence


# ---------------------------------------------------------------- GUI re-check before writing

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def win(monkeypatch, tmp_path):
    QtW = pytest.importorskip("PySide6.QtWidgets")
    app = QtW.QApplication.instance() or QtW.QApplication([])
    from simager.gui import main_window as mwmod
    monkeypatch.setattr(mwmod.MainWindow, "refresh_inventory", lambda self: None)
    w = mwmod.MainWindow()
    w.source = {"kind": "disk", "mode": "disk", "label": "PD0", "fingerprint": {"number": 0}, "size": 1 << 20}
    w.ed_dest.setText(str(tmp_path / "dest"))
    w.ed_base.setText("EV")
    w.ed_work.setText(str(tmp_path / "work"))
    calls = {"warn": [], "launch": 0, "save": 0}
    monkeypatch.setattr(mwmod, "check_names", lambda *a: True)
    monkeypatch.setattr(mwmod.QMessageBox, "question", lambda *a, **k: mwmod.QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(mwmod.QMessageBox, "warning", lambda *a, **k: calls["warn"].append(a[2]))
    monkeypatch.setattr(mwmod.config, "save_settings", lambda *a: (calls.__setitem__("save", calls["save"] + 1),
                                                                    calls.__setitem__("saved_to", a[0])))
    monkeypatch.setattr(w, "launch_engine", lambda *a: calls.__setitem__("launch", calls["launch"] + 1))
    monkeypatch.setattr(jobmod, "build_source_spec",
                        lambda spec: (checks.SourceSpec("disk", "PD0", [0], identity_status=checks.SAFE), []))
    monkeypatch.setattr(jobmod, "output_checks", lambda spec: [])
    w.spec_checked = w.build_spec()
    yield w, mwmod, calls
    w.close()
    app.processEvents()


def test_gui_mount_change_after_check_blocks_writes(win, tmp_path, monkeypatch):
    w, mwmod, calls = win

    def now_unsafe(*a, **k):
        rep = checks.SafetyReport()
        rep.add("作業領域", "作業フォルダ", checks.UNSAFE, "取得元と同一物理ディスク（模擬: 再マウント）")
        return rep
    monkeypatch.setattr(mwmod.checks, "run_checks", now_unsafe)
    w.start_acquisition()
    assert calls["launch"] == 0 and calls["save"] == 0
    assert not os.path.exists(tmp_path / "work")                # no folder created
    assert calls["warn"] and "再確認" in calls["warn"][-1]


def test_gui_start_proceeds_when_recheck_is_safe(win, tmp_path, monkeypatch):
    w, mwmod, calls = win

    def safe(*a, **k):
        rep = checks.SafetyReport()
        rep.add("作業領域", "作業フォルダ", checks.SAFE, "別ディスク")
        return rep
    monkeypatch.setattr(mwmod.checks, "run_checks", safe)
    w.start_acquisition()
    assert calls["launch"] == 1 and calls["save"] == 1
    assert calls["saved_to"] == w.work_dir                       # next to the program, read again at the next start
    assert not os.path.exists(tmp_path / "work" / "settings")


# ---------------------------------------------------------------- VHD files

class VhdResolver(Resolver):
    """``vhd_root`` is a volume on PhysicalDrive6, a VHD file stored on PhysicalDrive0 (the source)."""

    def __init__(self, src_root, vhd_root, error=""):
        super().__init__(src_root)
        self.vhd_root, self.error = os.path.normcase(str(vhd_root)), error

    def resolve(self, path):
        if os.path.normcase(os.path.abspath(path)).startswith(self.vhd_root):
            return Location(path=path, kind="local", disk_numbers=[6], vhd_error=self.error,
                            vhd_hosts=[] if self.error else [{"host_volume": r"\\?\Volume{0}", "path": r"\bl\out.vhdx",
                                                               "level": 1, "disk_numbers": [0]}])
        return super().resolve(path)


def test_destination_on_a_vhd_file_stored_on_the_source_disk_is_unsafe(tmp_path):
    res = VhdResolver(tmp_path / "srcdisk", tmp_path / "vhd")
    st, msg, disks, notes = checks.classify_path(res, str(tmp_path / "vhd" / "out"), checks.SourceSpec("disk", "PD0", [0]))
    assert st == checks.UNSAFE and disks == [0, 6]
    assert any(r"\bl\out.vhdx" in n for n in notes)
    st, _msg, _d, _n = checks.classify_path(res, str(tmp_path / "vhd" / "out"), checks.SourceSpec("disk", "PD1", [1]))
    assert st == checks.SAFE


def test_destination_on_a_vhd_whose_file_cannot_be_located_is_unknown(tmp_path):
    res = VhdResolver(tmp_path / "srcdisk", tmp_path / "vhd", error="模擬: 実体不明")
    st, _msg, _disks, notes = checks.classify_path(res, str(tmp_path / "vhd" / "out"), checks.SourceSpec("disk", "PD1", [1]))
    assert st == checks.UNKNOWN and "模擬: 実体不明" in notes


def test_memory_source_includes_the_disk_holding_a_booted_vhd(tmp_path, monkeypatch):
    from simager.memory import job as mj
    monkeypatch.setenv("SystemRoot", str(tmp_path / "vhd" / "Windows"))
    disks, _root = mj.system_disks(VhdResolver(tmp_path / "srcdisk", tmp_path / "vhd"))
    assert disks == [0, 6]
