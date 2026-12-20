"""復元・複製タブ（offscreen、エンジンは起動しない）。"""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")

from simager.device.enumerate import DiskInfo  # noqa: E402

MIB = 1 << 20


@pytest.fixture(scope="module")
def qapp():
    yield QtW.QApplication.instance() or QtW.QApplication([])


@pytest.fixture
def win(qapp, monkeypatch):
    from simager.gui import main_window as mwmod
    monkeypatch.setattr(mwmod.MainWindow, "refresh_inventory", lambda self: None)
    w = mwmod.MainWindow()
    yield w
    w.close()
    qapp.processEvents()


def disk(n, size, **kw):
    d = DiskInfo(number=n, path=rf"\\.\PhysicalDrive{n}", model=f"M{n}", serial=f"S{n}", size=size,
                 logical_sector_size=512, writable=True, bus_type="USB")
    d.__dict__.update(kw)
    return d


DISKS = [disk(0, 500 << 30, is_system=True, bus_type="NVMe"), disk(1, 8 * MIB), disk(2, 64 * MIB),
         disk(3, 64 * MIB, writable=False), disk(4, 32 * MIB)]


@pytest.fixture
def tab(win, tmp_path, monkeypatch):
    t = win.restore_tab
    from simager.gui import restore_tab as rt
    monkeypatch.setattr(rt.RestoreTab, "_disks_of", lambda self, paths: set())
    monkeypatch.setattr(rt.checks, "app_disk_numbers", lambda res=None: set())
    monkeypatch.setattr(rt, "write_place_problems", lambda spec, n, sn=None, res=None: [])
    p = tmp_path / "a.dd"
    p.write_bytes(os.urandom(16 * MIB))
    t.ed_input.setText(str(p))
    t.set_disks(DISKS, [])
    return t


def states(t):
    return {t.disks[r].number: t.table.item(r, 1).text() for r in range(t.table.rowCount())}


def test_tab_position_and_icon(win):
    from simager.gui import theme
    assert win.top.tabText(6) == "復元・複製" and win.top.widget(6) is win.restore_tab
    assert "復元・複製" in theme.TOOL_ICONS


def test_unusable_targets_are_greyed(tab):
    assert states(tab) == {0: "Windows のディスク", 1: "容量不足", 2: "選択できます", 3: "書き込み禁止", 4: "選択できます"}
    tab.table.selectRow(0)
    assert tab.selected_target() is None
    tab.table.selectRow(2)
    assert tab.selected_target().number == 2
    assert "PhysicalDrive2" in tab.lbl_target.text()


def test_d2d_source_cannot_be_target(tab):
    tab.rb_disk.setChecked(True)
    tab.cb_source.setCurrentIndex(tab.cb_source.findData(4))
    st = states(tab)
    assert st[4] == "コピー元" and st[2] == "選択できます" and st[1] == "容量不足"
    tab.table.selectRow(2)
    s = tab.build_spec(tab.selected_target())
    assert s["source_disk"]["fingerprint"]["number"] == 4 and "input" not in s
    assert s["target"]["fingerprint"]["number"] == 2
    assert s["source"]["extra_disk_numbers"] == [4]


def _start(tab, monkeypatch, answer):
    from simager.gui import restore_tab as rt
    launched = []
    monkeypatch.setattr(rt.k, "is_admin", lambda: True)
    monkeypatch.setattr(rt.QInputDialog, "getText", staticmethod(lambda *a, **k: (answer, True)))
    monkeypatch.setattr(rt.QMessageBox, "warning", staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(tab.mw, "launch_engine", lambda spec, ev, fin: launched.append(spec))
    tab.table.selectRow(2)
    tab.start()
    return launched


def test_wrong_disk_number_does_not_start(tab, monkeypatch):
    assert _start(tab, monkeypatch, "4") == []


def test_typed_disk_number_starts_engine(tab, monkeypatch):
    launched = _start(tab, monkeypatch, "2")
    assert len(launched) == 1
    s = launched[0]
    assert s["mode"] == "restore" and s["input"].endswith("a.dd") and s["verify"] is True
    assert s["target"]["fingerprint"]["serial"] == "S2"
    assert tab.btn_cancel.isEnabled()


def test_the_disk_s_imager_runs_from_cannot_be_a_target(win, monkeypatch):
    from simager.gui import restore_tab as rt
    monkeypatch.setattr(rt.RestoreTab, "_disks_of", lambda self, paths: set())
    monkeypatch.setattr(rt.checks, "app_disk_numbers", lambda res=None: {4})
    t = win.restore_tab
    t.set_disks(DISKS, [])
    assert states(t)[4] == "S-Imager を起動したディスク"


def test_targets_leave_out_the_disk_holding_the_vhd_of_the_log_folder(win, monkeypatch):
    from simager.gui import restore_tab as rt
    from simager.safety.paths import Location
    loc = Location(path=r"V:\logs", kind="local", disk_numbers=[7])
    loc.vhd_hosts = [{"path": r"D:\v.vhdx", "disk_numbers": [2]}]
    monkeypatch.setattr("simager.safety.paths.resolve_location", lambda p: loc)
    monkeypatch.setattr(rt.checks, "app_disk_numbers", lambda res=None: set())
    t = win.restore_tab
    t.ed_log.setText(r"V:\logs")
    t.set_disks(DISKS, [])
    assert states(t)[2] == "イメージ・ログと同じディスク"


def test_a_work_folder_on_the_source_disk_writes_nothing(tab, monkeypatch):
    from simager.gui import restore_tab as rt
    saved, warned = [], []
    monkeypatch.setattr(rt, "write_place_problems", lambda spec, n, sn=None, res=None:
                        ["作業フォルダ: コピー元と同じ物理ディスク（PhysicalDrive4）上にあります"])
    monkeypatch.setattr(rt.config, "save_settings", lambda *a, **k: saved.append(a))
    launched = _start(tab, monkeypatch, "2")
    monkeypatch.setattr(rt.QMessageBox, "warning", staticmethod(lambda *a, **k: warned.append(a[2])))
    tab.start()
    assert launched == [] and saved == [] and "フォルダの作成・設定の保存もしていません" in warned[0]


def test_result_banner(tab):
    tab.on_event({"type": "restore_progress", "bytes": 5, "total": 10, "elapsed": 1})
    assert "書き込み中 50.0%" in tab.lbl_stage.text()
    tab.on_event({"type": "result", "result": {"status": "COMPLETE", "verification_result": "PASS",
                                               "target_state": "コピー元の全セクタを書き込みました",
                                               "source_format": "RAW", "source_image": ["a.dd"],
                                               "source_evidence_stream_hashes": {"sha256": "aa"},
                                               "readback_hashes": {"sha256": "aa"}, "log_files": ["x.log.txt"]}})
    tab.on_finished(0)
    assert "復元完了" in tab.banner.text()
    assert "読み戻したハッシュ" in tab.result_view.toPlainText()
