"""BitLocker checkbox on the three acquisition tabs, notices and the choice group in the physical safety tab (offscreen, fakes)."""
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")

sys.path.insert(0, os.path.dirname(__file__))
from test_bitlocker import (G_C, G_D, GiB, PID_NUM, PID_TPM, PW_D, FakeProvider, LogicalResolver, p_num, p_tpm,  # noqa: E402
                            rec)
from test_gui_memory import qapp, ready, win  # noqa: E402,F401
from test_memory import Resolver as MemResolver  # noqa: E402

from simager.device import bitlocker_keys as bk  # noqa: E402
from simager.device import enumerate as en  # noqa: E402
from simager.device.identity import DiskFingerprint  # noqa: E402
from simager.engine import job as jobmod  # noqa: E402
from simager.gui import main_window as mwmod  # noqa: E402
from simager.safety import checks  # noqa: E402


def fake_inventory(tmp_path):
    parts = [{"number": 1, "offset": 1 << 20, "length": 40 * GiB, "gpt_type": "basic", "gpt_id": "p1"},
             {"number": 2, "offset": 41 * GiB, "length": 20 * GiB, "gpt_type": "basic", "gpt_id": "p2"}]
    src = en.DiskInfo(number=5, path=r"\\.\PhysicalDrive5", model="Fast NVMe", serial="S5", bus_type="NVMe",
                      size=100 * GiB, logical_sector_size=512, physical_sector_size=4096, seek_penalty=False,
                      unique_id_digest="u5", partition_style="GPT", disk_id="gid", partitions=parts)
    dst = en.DiskInfo(number=1, path=r"\\.\PhysicalDrive1", model="USB Disk", serial="S1", bus_type="USB",
                      size=1000 * GiB, logical_sector_size=512, physical_sector_size=512, seek_penalty=True,
                      unique_id_digest="u1", partition_style="GPT", disk_id="gid1")
    c = en.VolumeInfo(guid_path=G_C, mount_points=["C:\\"], label="Win", filesystem="NTFS", size=40 * GiB,
                      extents=[{"disk_number": 5, "offset": 1 << 20, "length": 40 * GiB}], disk_numbers=[5],
                      bitlocker={"encrypted": True, "locked": False, "text": "BitLocker 暗号化"})
    d = en.VolumeInfo(guid_path=G_D, mount_points=["D:\\"], label="Data", filesystem="NTFS", size=20 * GiB,
                      extents=[{"disk_number": 5, "offset": 41 * GiB, "length": 20 * GiB}], disk_numbers=[5],
                      bitlocker={"encrypted": True, "locked": False, "text": "BitLocker 暗号化"})
    return [src, dst], [c, d]


def phys_provider():
    return FakeProvider([rec("C:", G_C, protectors=[p_tpm(PID_TPM)]), rec("D:", G_D, protectors=[p_num(PID_NUM, PW_D)])])


@pytest.fixture
def phys(win, tmp_path, monkeypatch, qapp):
    win.disks, win.vols = fake_inventory(tmp_path)
    monkeypatch.setattr(jobmod, "build_source_spec", lambda spec: (checks.SourceSpec(
        "disk", "PhysicalDrive5", [5], buses=["NVMe"], identity_status=checks.SAFE), []))
    sysdisk = tmp_path / "sysdisk"
    (sysdisk / "Windows").mkdir(parents=True)
    win.resolver = MemResolver(sysdisk)
    win.bl_provider = phys_provider()
    win.source = {"kind": "disk", "mode": "disk_bitlocker", "device_path": r"\\.\PhysicalDrive5", "size": 100 * GiB,
                  "fingerprint": DiskFingerprint.from_disk(win.disks[0]).to_dict(), "model": "Fast NVMe", "serial": "S5",
                  "buses": ["NVMe"], "label": "PhysicalDrive5  Fast NVMe"}
    win.cb_format.setCurrentText("RAW")
    win.ed_dest.setText(str(tmp_path / "out"))
    win.ed_work.setText(str(tmp_path / "work"))
    win.ed_base.setText("IMG1")
    win.free = [500 * GiB]
    monkeypatch.setattr(jobmod, "_dest_volume_info", lambda p: ("NTFS", win.free[0]))
    return win


def rows(w):
    return {w.safety_table.item(r, 2).text(): (w.safety_table.item(r, 0).text(), w.safety_table.item(r, 3).text(),
                                               w.safety_table.item(r, 0).background().color().name())
            for r in range(w.safety_table.rowCount())}


def test_checkbox_exists_on_the_three_tabs(win):
    for t in (win, win.logical_tab, win.memory_tab):
        assert t.ck_bitlocker.text() == "BitLocker の回復キーを取得する" and t.ck_bitlocker.isChecked()
        assert t.build_spec()["bitlocker_keys"] is True
        t.ck_bitlocker.setChecked(False)
        assert t.build_spec()["bitlocker_keys"] is False
    assert win.tabs.widget(1).isAncestorOf(win.ck_bitlocker)
    assert win.logical_tab.source_page.isAncestorOf(win.logical_tab.ck_bitlocker)
    assert win.memory_tab.source_page.isAncestorOf(win.memory_tab.ck_bitlocker)


def test_toggling_the_checkbox_invalidates_the_check(win):
    win.report = object()
    win.ck_bitlocker.setChecked(False)
    assert win.report is None


def test_panel_is_hidden_until_needed(win):
    assert win.bl_group.isHidden()
    assert "bitlocker_plan" not in win.build_spec()


def test_panel_shows_the_volumes_the_setting_and_the_estimate(phys, qapp):
    phys.run_safety()
    g = phys.bl_group
    assert not g.isHidden() and g.title() == "BitLocker ボリュームの取り方"
    assert g.lbl_vols.text() == "対象のボリューム: C:\\（40.00 GiB）, D:\\（20.00 GiB）"
    assert g.lbl_mode.text() == ("鍵を確かめられないときの取り方: 復号済みボリューム＋ディスクの残りの部分（おすすめ）"
                                 "（初期設定で変えられます）")
    assert "どの設定でも Windows が復号した状態で先に取得します" in g.lbl_text.text()
    # source NVMe 1500 MB/s, destination USB HDD 120 MB/s -> min 120; auto takes one disk's worth
    assert "通常 100.00 GiB・最大 160.00 GiB（失敗したとき。無圧縮）" in g.lbl_foot.text() and "約 15 分（目安：媒体種別の一般的な速度から計算）" in g.lbl_foot.text()
    assert "500.00 GiB" in g.lbl_foot.text() and "USB HDD" in g.lbl_foot.text() and "NVMe SSD" in g.lbl_foot.text()
    assert g.lbl_warn.isHidden()
    plan = phys.build_spec()["bitlocker_plan"]
    assert plan["choice"] == "AUTO" and plan["mode"] == "auto" and [v["suffix"] for v in plan["volumes"]] == ["C", "D"]
    assert [(v["offset"], v["length"]) for v in plan["volumes"]] == [(1 << 20, 40 * GiB), (41 * GiB, 20 * GiB)]
    r = rows(phys)
    assert r["C:\\"][0] == "NOTICE (注意)" and r["C:\\"][2] == "#ffe0b3"
    assert "回復パスワードが設定されていません" in r["C:\\"][1] and "D:\\" not in r
    assert phys.report.can_start and phys.ck_confirm.isEnabled()
    assert "鍵を確かめられないとき: 復号済みボリューム＋ディスクの残りの部分（対象ボリューム: C:\\, D:\\）" in \
        phys._confirm_html(phys.build_spec())


def test_setting_both_needs_the_space_for_the_volumes_too(phys, qapp):
    phys.settings["bitlocker_unconfirmed"] = "both"
    phys.free[0] = 120 * GiB
    phys.run_safety()
    g = phys.bl_group
    assert "通常 160.00 GiB" in g.lbl_foot.text() and not g.lbl_warn.isHidden()
    assert "取得する量より少なく" in g.lbl_warn.text()
    assert "時間がかかります" in g.lbl_mode.text()
    assert not phys.report.can_start                              # 160 GiB uncompressed does not fit in 120 GiB (RAW)
    assert any(i.status == checks.UNSAFE and "空き容量不足" in i.message for i in phys.report.items)
    phys.settings["bitlocker_unconfirmed"], phys.settings["bitlocker_size_gb"] = "size", 30
    phys.run_safety()
    assert "通常 120.00 GiB・最大 160.00 GiB" in phys.bl_group.lbl_foot.text()   # only D: (20 GiB < 30 GB) both ways
    assert "最大 160.00 GiB まで増えます（空き容量が 40.00 GiB 足りなくなります）" in phys.bl_group.lbl_warn.text()
    assert "30 GB 未満" in phys.bl_group.lbl_mode.text() and phys.report.can_start
    assert phys.build_spec()["bitlocker_plan"]["size_gb"] == 30


def test_no_panel_for_volume_source_or_without_bitlocker(phys):
    phys.bl_provider = FakeProvider([rec("C:", G_C, protectors=[p_num(PID_NUM, PW_D)]),
                                     rec("D:", G_D, protectors=[p_num(PID_NUM, PW_D)])])
    phys.run_safety()
    assert not phys.bl_group.isHidden()                            # recovery passwords: still checked during the job
    assert phys.report.can_start and not any(i.status == checks.NOTICE for i in phys.report.items)
    phys.bl_provider = FakeProvider([rec("C:", G_C, lock=1), rec("D:", G_D, lock=1)])
    phys.run_safety()
    assert phys.bl_group.isHidden() and "bitlocker_plan" not in phys.build_spec()
    phys.bl_provider = phys_provider()
    vol = phys.vols[0]
    phys.source = dict(phys.source, kind="volume", volume_fingerprint={"guid_path": vol.guid_path, "extents": []})
    phys.run_safety()
    assert phys.bl_group.isHidden() and "bitlocker_plan" not in phys.build_spec()
    assert any(i.status == checks.NOTICE and "回復パスワードが設定されていません" in i.message for i in phys.report.items)


def test_changing_the_source_hides_the_panel(phys):
    phys.run_safety()
    assert not phys.bl_group.isHidden()
    phys._source_changed()
    assert phys.bl_group.isHidden() and phys.bl_ctx is None


def test_org_tab_sets_the_way_for_unconfirmed_keys(win, tmp_path, monkeypatch):
    from simager import config
    monkeypatch.setattr(config, "app_root", lambda: str(tmp_path))
    tab = win.org_tab
    tab.load()
    tab.rows["bitlocker_unconfirmed"].setChecked(True)
    tab.cb_bl_mode.setCurrentIndex(tab.cb_bl_mode.findData("size"))
    tab.rows["bitlocker_size_gb"].setChecked(True)
    tab.sp_bl_gb.setValue(500)
    items = tab.collect()
    assert items["bitlocker_unconfirmed"] == "size" and items["bitlocker_size_gb"] == 500
    config.save_org_file(items)
    org, problem = config.load_org_defaults()
    assert not problem and org["bitlocker_unconfirmed"] == "size" and org["bitlocker_size_gb"] == 500
    tab.load()
    assert tab.cb_bl_mode.currentData() == "size" and tab.sp_bl_gb.value() == 500
    assert [tab.cb_bl_mode.itemData(i) for i in range(tab.cb_bl_mode.count())] == ["auto", "both", "size"]


def test_locked_and_undetermined_rows(phys):
    phys.bl_provider = FakeProvider([rec("C:", G_C, lock=1, protectors=[p_num(PID_NUM, PW_D)]),
                                     rec("D:", G_D, conv=2, pct=40, prot=0, protectors=[p_tpm(PID_TPM)])])
    phys.run_safety()
    r = rows(phys)
    assert "ロックされているため、中身は取得できません" in r["C:\\"][1]
    assert "暗号化（または復号）の途中です（進捗 40%）" in r["D:\\"][1]
    assert phys.report.can_start
    phys.bl_provider = FakeProvider([], admin=False)
    phys.run_safety()
    r = rows(phys)
    assert len([k for k in r if k.startswith("C:")]) == 1
    msg = next(v[1] for k, v in r.items() if k.startswith("C:"))
    assert msg == "BitLocker の状態を確認できません（管理者権限がありません）。管理者として起動して確認してください"
    assert phys.report.can_start


def test_start_confirmation_mentions_the_plan(phys, monkeypatch):
    phys.run_safety()
    shown = []
    monkeypatch.setattr(QtW.QMessageBox, "question", lambda *a, **k: shown.append(a[2]) or QtW.QMessageBox.StandardButton.No)
    launched = []
    monkeypatch.setattr(phys, "launch_engine", lambda *a: launched.append(a))
    phys.ck_confirm.setChecked(True)
    phys.start_acquisition()
    assert shown and "BitLocker の取り方: 鍵を確かめられないとき: 復号済みボリューム＋ディスクの残りの部分" in shown[0] and not launched


# ---------------------------------------------------------------- logical / memory rows
def test_logical_tab_shows_notice_rows_and_still_starts(win, tmp_path, qapp, monkeypatch):
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_bytes(b"x")
    monkeypatch.setattr(en, "query_volume", lambda g: en.VolumeInfo(guid_path=g, mount_points=["C:\\"], size=GiB))
    t = win.logical_tab
    t.resolver = LogicalResolver(src)
    t.bl_provider = FakeProvider([rec("C:", G_C, lock=1, protectors=[p_num(PID_NUM, PW_D)])])
    t.sources.add_path(str(src))
    t.ed_dest.setText(str(tmp_path / "out"))
    t.ed_base.setText("L1")
    t.run_safety()
    t.wait_checks()
    qapp.processEvents()
    items = [i for i in t.report.items if i.category == "BitLocker"]
    assert len(items) == 1 and items[0].status == checks.NOTICE and "ロックされているため" in items[0].message
    assert t.report.can_start, t.report.text()
    assert any(t.safety.table.item(r, 1).text() == "C:\\" and t.safety.table.item(r, 2).background().color().name() == "#ffe0b3"
               for r in range(t.safety.table.rowCount()))


def test_memory_tab_shows_notice_rows_for_every_bitlocker_volume(ready, qapp):
    t, _sys, _tmp = ready
    t.bl_provider = FakeProvider([rec("C:", G_C, protectors=[p_tpm(PID_TPM)]), rec("D:", G_D, conv=0, prot=0)])
    t.run_safety()
    t.wait_checks()
    qapp.processEvents()
    items = [i for i in t.report.items if i.category == "BitLocker"]
    assert [i.label for i in items] == ["C:\\"] and items[0].status == checks.NOTICE
    assert t.report.can_start, t.report.text()
    t.bl_provider = FakeProvider([], error="WMI 失敗")
    t.ck_verify.setChecked(False)
    t.ck_verify.setChecked(True)
    t.run_safety()
    t.wait_checks()
    qapp.processEvents()
    assert any("WMI 失敗" in i.message and i.status == checks.NOTICE for i in t.report.items) and t.report.can_start


def test_tpm_only_volume_searches_the_memory_for_the_key_without_saving_it(phys, qapp):
    from simager.device import bitlocker_plan as bp
    phys._mem_user_set = False
    phys.ck_memory_first.setChecked(False)
    phys.run_safety()
    spec = phys.build_spec()
    assert not phys.ck_memory_first.isChecked() and not spec["memory_first"]["enabled"] and spec["scan_memory"]
    assert bp.MSG_NO_RECOVERY in [i.message for i in phys.report.items if i.category == "BitLocker"]


def test_memory_capture_stays_off_when_every_volume_has_a_recovery_password(phys, qapp):
    phys._mem_user_set = False
    phys.ck_memory_first.setChecked(False)
    phys.bl_provider = FakeProvider([rec("C:", G_C, protectors=[p_tpm(PID_TPM), p_num(PID_NUM, PW_D)]),
                                     rec("D:", G_D, protectors=[p_num(PID_NUM, PW_D)])])
    phys.run_safety()
    assert not phys.ck_memory_first.isChecked()
