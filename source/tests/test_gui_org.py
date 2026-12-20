"""Initial settings tab: org_settings.json made on screen."""
import json
import os
import time
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")

from simager import config  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QtW.QApplication.instance() or QtW.QApplication([])


@pytest.fixture
def org(tmp_path, monkeypatch):
    p = tmp_path / "設定 フォルダ" / "org_settings.json"
    p.parent.mkdir()
    monkeypatch.setattr(config, "org_settings_path", lambda: str(p))
    return p


def test_save_read_delete_round_trip(org):
    assert config.read_org_file() == (None, "")
    items = {"_メモ": "鑑識課", "segment_mb": 4095, "examiner": "鑑識 太郎", "hashes": ["md5", "sha256"]}
    assert config.save_org_file(items) == str(org)
    assert json.loads(org.read_text(encoding="utf-8")) == items
    assert config.read_org_file() == (items, "")
    assert config.load_org_defaults() == ({k: v for k, v in items.items() if k != "_メモ"}, "")
    assert not os.path.exists(str(org) + ".new")
    assert config.delete_org_file() is True
    assert config.delete_org_file() is False
    assert not org.exists()


def test_tab_loads_saves_and_keeps_other_items(qapp, org, monkeypatch):
    from simager.gui import org_tab
    org.write_text(json.dumps({"_メモ": "旧メモ", "_担当": "総務", "compression": "lz4", "segment_mb": 4095,
                               "queue_depth": 2, "verify": 1, "nope": True}, ensure_ascii=False), encoding="utf-8")
    t = org_tab.OrgTab(SimpleNamespace())
    assert t.rows["compression"].isChecked() and t.rows["format"].isChecked()   # lz4 is AFF4 only
    assert t.cb_format.currentText() == "AFF4" and t.cb_comp.currentData() == "lz4"
    assert t.rows["segment_mb"].isChecked() and t.sp_seg.value() == 4095
    assert not t.rows["verify"].isChecked() and set(t.bad) == {"verify", "nope"}
    assert t.kept == {"_担当": "総務", "queue_depth": 2}
    assert t.ed_memo.text() == "旧メモ" and not t.fields["examiner"].isEnabled()

    t.rows["examiner"].setChecked(True)
    t.ed_exam.setText("鑑識 太郎")
    t.rows["hashes"].setChecked(True)
    t.ck_sha1.setChecked(True)
    t.rows["format"].setChecked(False)
    assert not t.rows["compression"].isChecked()
    assert json.loads(t.preview.toPlainText()) == t.collect()
    infos = []
    monkeypatch.setattr(org_tab.QMessageBox, "information", lambda *a, **k: infos.append(a[2]))
    t.save()
    assert infos and str(org) in infos[0]
    saved = json.loads(org.read_text(encoding="utf-8"))
    assert saved == {"_メモ": "旧メモ", "segment_mb": 4095, "hashes": ["md5", "sha1", "sha256"], "examiner": "鑑識 太郎",
                     "_担当": "総務", "queue_depth": 2}
    assert config.load_org_defaults()[1] == ""
    assert not t.bad and t.rows["examiner"].isChecked()


def test_tab_refuses_empty_or_hashless_save(qapp, org, monkeypatch):
    from simager.gui import org_tab
    warns = []
    monkeypatch.setattr(org_tab.QMessageBox, "warning", lambda *a, **k: warns.append(a[2]))
    t = org_tab.OrgTab(SimpleNamespace())
    assert "まだありません" in t.lbl_file.text() and not t.btn_delete.isEnabled()
    t.ed_memo.setText("メモだけ")
    t.save()
    assert not org.exists() and len(warns) == 1
    t.rows["hashes"].setChecked(True)
    for ck in (t.ck_md5, t.ck_sha1, t.ck_sha256):
        ck.setChecked(False)
    t.save()
    assert not org.exists() and len(warns) == 2


def test_tab_broken_file_and_delete(qapp, org, monkeypatch):
    from simager.gui import org_tab
    org.write_text("{segment_mb: 1}", encoding="utf-8")
    t = org_tab.OrgTab(SimpleNamespace())
    assert "読めませんでした" in t.lbl_file.text() and t.btn_delete.isEnabled()
    t.rows["segment_mb"].setChecked(True)
    asked = []
    monkeypatch.setattr(org_tab.QMessageBox, "question",
                        lambda *a, **k: asked.append(a[2]) or org_tab.QMessageBox.StandardButton.No)
    t.save()
    assert asked and org.read_text(encoding="utf-8") == "{segment_mb: 1}"
    monkeypatch.setattr(org_tab.QMessageBox, "question", lambda *a, **k: org_tab.QMessageBox.StandardButton.Yes)
    t.delete()
    assert not org.exists() and "まだありません" in t.lbl_file.text()


def test_cp932_file_is_read(qapp, org):
    from simager.gui import org_tab
    org.write_bytes('{"_メモ": "メモ帳で作成", "examiner": "鑑識 花子"}'.encode("cp932"))
    t = org_tab.OrgTab(SimpleNamespace())
    assert t.ed_exam.text() == "鑑識 花子" and t.ed_memo.text() == "メモ帳で作成"


def test_english_note_key_is_kept(qapp, org):
    from simager.gui import org_tab
    org.write_text('{"_note": "unit XX", "_メモ": "second", "segment_mb": 0}', encoding="utf-8")
    t = org_tab.OrgTab(SimpleNamespace())
    assert t.ed_memo.text() == "unit XX"
    assert t.collect() == {"_note": "unit XX", "segment_mb": 0, "_メモ": "second"}


def test_org_hashes_win_over_default(qapp):
    from simager.gui.naming import apply_hash_defaults
    cks = [QtW.QCheckBox() for _ in range(3)]
    apply_hash_defaults(*cks)
    assert [c.isChecked() for c in cks] == [True, True, True]
    apply_hash_defaults(*cks, ["md5", "sha256"])
    assert [c.isChecked() for c in cks] == [True, False, True]


def test_main_window_has_tab_and_uses_org_hashes(qapp, org, monkeypatch):
    from simager.gui import main_window as mwmod
    org.write_text(json.dumps({"hashes": ["sha256"], "format": "E01"}), encoding="utf-8")
    w = mwmod.MainWindow()
    try:
        assert w.top.tabText(w.top.count() - 1) == "初期設定" and w.top.widget(w.top.count() - 1) is w.org_tab
        assert w._hashes() == ["sha256"]
        w.cb_format.setCurrentText("AFF4")
        assert w._hashes() == ["sha256"]
        w.cb_format.setCurrentText("E01")
        w.ed_exam.setText("鑑識 次郎")
        w.org_tab.take_current()
        assert w.org_tab.ed_exam.text() == "鑑識 次郎" and w.org_tab._get("hashes") == ["sha256"]
        assert not w.org_tab.rows["examiner"].isChecked()
        t = time.time()
        while not w.btn_refresh.isEnabled() and time.time() - t < 120:
            qapp.processEvents()
            time.sleep(0.02)
    finally:
        w.close()


def test_memory_and_logical_hashes_keep_md5_sha256():
    for k in ("memory_hashes", "logical_hashes"):
        assert config.DEFAULTS[k] == ["md5", "sha1", "sha256"]
        assert config.org_value_ok(k, ["md5", "sha256"])
        assert not config.org_value_ok(k, ["md5", "sha1"])
        assert not config.org_value_ok(k, ["md5", "sha256", "crc"])
    assert config.org_value_ok("hashes", ["sha1"])


def test_org_memory_and_logical_hashes(qapp, org, monkeypatch):
    from simager.gui import main_window as mwmod
    from simager.memory import job as memjob
    org.write_text(json.dumps({"memory_hashes": ["md5", "sha256"]}), encoding="utf-8")
    monkeypatch.setattr(mwmod.MainWindow, "refresh_inventory", lambda self: None)
    w = mwmod.MainWindow()
    try:
        assert w._hashes() == ["md5", "sha1", "sha256"]
        assert w.memory_tab.hashes() == ["md5", "sha256"]
        assert w.logical_tab.hashes() == ["md5", "sha1", "sha256"]
        spec = w.build_spec()
        assert memjob.embedded_spec({**spec, "output": {"dest_dir": "D:\\", "base_name": "X"}})["hashes"] == ["md5", "sha256"]
        t = w.org_tab
        assert t.rows["memory_hashes"].isChecked() and not t.ck_sha1_sub["memory_hashes"].isChecked()
        assert not t.rows["logical_hashes"].isChecked()
        t.rows["logical_hashes"].setChecked(True)
        t.ck_sha1_sub["logical_hashes"].setChecked(False)
        assert t.collect() == {"memory_hashes": ["md5", "sha256"], "logical_hashes": ["md5", "sha256"]}
        w.memory_tab.ck_sha1.setChecked(True)
        t.take_current()
        assert t._get("memory_hashes") == ["md5", "sha1", "sha256"] and t._get("logical_hashes") == ["md5", "sha1", "sha256"]
    finally:
        w.close()
