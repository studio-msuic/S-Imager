"""File-name / 証拠名 helpers, their widgets, the start checks and the per-format hash defaults."""
import datetime
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")

from simager.gui import naming  # noqa: E402

TODAY = datetime.date(2026, 10, 3)


def test_classify():
    assert naming.classify("20261003_Tokyo_01_PC-A") == ([], False)
    assert naming.classify("日本語") == ([], True)
    assert naming.classify("ＡＢＣ") == ([], True)
    assert naming.classify("a b") == ([], True)
    assert naming.classify("a　b") == ([], True)
    bad, warn = naming.classify('a:b?c:"d"')
    assert bad == [":", "?", '"'] and warn is False
    assert naming.classify("x\ty")[0] == ["\t"]
    assert naming.classify("")[0] == [] and naming.classify("")[1] is False


def test_to_halfwidth():
    assert naming.to_halfwidth("ＡＢＣ１２３－＿（ａ）") == "ABC123-_(a)"
    assert naming.to_halfwidth("案件　一") == "案件_一"
    assert naming.to_halfwidth("plain 日本語") == "plain 日本語"
    assert naming.to_halfwidth("～") == "~" and naming.to_halfwidth("！") == "!"


def test_date_prefixed():
    assert naming.date_prefixed("Tokyo_01", TODAY) == "20261003_Tokyo_01"
    assert naming.date_prefixed("20250101_Tokyo_01", TODAY) == "20261003_Tokyo_01"
    assert naming.date_prefixed("", TODAY) == "20261003_"
    assert naming.date_prefixed("2025010_x", TODAY) == "20261003_2025010_x"
    assert naming.date_prefixed("20250101x", TODAY) == "20261003_20250101x"
    assert naming.date_prefixed(naming.date_prefixed("a", TODAY), TODAY) == "20261003_a"


def test_texts():
    assert naming.GUIDE.endswith("例: 20261003_Tokyo_01_PC-A")
    assert "このまま開始しますか？" in naming.CONFIRM
    assert naming.CASE_NOTE.startswith("事件番号・担当者・備考は日本語も入力できます")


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


def type_into(edit, text):
    from PySide6.QtTest import QTest
    QTest.keyClicks(edit, text)


def test_date_button_prefixes_and_replaces(win, monkeypatch):
    monkeypatch.setattr(naming.datetime, "date", type("D", (datetime.date,), {"today": staticmethod(lambda: TODAY)}))
    w = win
    w.ed_base.setText("Tokyo_01")
    w.name_row.btn_date.click()
    assert w.ed_base.text() == "20261003_Tokyo_01"
    w.ed_base.setText("20200101_Tokyo_01")
    w.name_row.btn_date.click()
    w.name_row.btn_date.click()
    assert w.ed_base.text() == "20261003_Tokyo_01"
    w.ed_base.setText("")
    w.name_row.btn_date.click()
    assert w.ed_base.text() == "20261003_"


def test_halfwidth_button(win):
    win.ed_base.setText("ＰＣ－Ａ　０１")
    win.name_row.btn_half.click()
    assert win.ed_base.text() == "PC-A_01"


@pytest.mark.parametrize("where", ["physical", "logical", "rescue", "convert"])
def test_evidence_name_mirrors_until_manual_edit(win, where):
    t = {"physical": win, "logical": win.logical_tab, "rescue": win.rescue_tab, "convert": win.convert_tab}[where]
    ck = t.evid_row.check
    assert ck.isChecked() and t.ed_desc.text() == t.ed_base.text()
    t.ed_base.setText("Case_A")
    assert t.ed_desc.text() == "Case_A"
    t.ed_base.setText("Case_B")
    assert t.ed_desc.text() == "Case_B"
    type_into(t.ed_desc, "x")
    assert not ck.isChecked() and t.ed_desc.text() == "Case_Bx"
    t.ed_base.setText("Case_C")
    assert t.ed_desc.text() == "Case_Bx"
    ck.setChecked(True)
    assert t.ed_desc.text() == "Case_C"
    t.ed_desc.setText("programmatic")
    assert ck.isChecked()
    assert t.ed_base.text() == "Case_C"


def test_labels_everywhere(win):
    for t in (win, win.logical_tab, win.rescue_tab, win.convert_tab):
        labels = [x.text() for x in t.findChildren(QtW.QLabel)] if t is not win else \
            [x.text() for x in win.tabs.widget(1).findChildren(QtW.QLabel)]
        assert "証拠名（Description）" in labels
        assert "説明" not in labels
        assert naming.CASE_NOTE in labels and naming.GUIDE in labels
        assert t.evid_row.check.text() == "ファイル名と同じにする"
        assert t.name_row.btn_date.text() == "日付" and t.name_row.btn_half.text() == "半角に直す"


def test_status_labels(win):
    w = win
    st, ev = w.name_row.status, w.evid_row.status
    w.ed_base.setText("Plain-Name_01")
    assert st.text() == "" and ev.text() == ""
    w.ed_base.setText("事件01")
    assert st.text() == "日本語・全角文字・空白が含まれています（推奨しません）"
    assert "fff3c4" in st.styleSheet() and ev.text() == st.text()
    w.ed_base.setText("ＡＢＣ")
    assert "推奨しません" in st.text()
    w.ed_base.setText("a b")
    assert "推奨しません" in st.text()
    w.ed_base.setText("a:b")
    assert st.text() == "使えない文字があります: :" and "b00000" in st.styleSheet()
    assert ev.text() == st.text()
    w.ed_base.setText("OK")
    w.ed_desc.setText("日本語")
    assert st.text() == "" and "推奨しません" in ev.text()


class Answers:
    def __init__(self, monkeypatch, button):
        self.warnings, self.asked = [], []
        monkeypatch.setattr(QtW.QMessageBox, "warning", lambda *a, **k: self.warnings.append(a[2]))
        monkeypatch.setattr(QtW.QMessageBox, "question",
                            lambda *a, **k: self.asked.append(a[2]) or QtW.QMessageBox.StandardButton.Yes)
        self.confirm_texts, self.default = [], []

        def fake_exec(box):
            self.confirm_texts.append(box.text())
            self.default.append(box.defaultButton().text())
            next(b for b in box.buttons() if b.text() == self.button).click()
            return 0
        self.button = button
        monkeypatch.setattr(QtW.QMessageBox, "exec", fake_exec)


def physical_ready(w, tmp_path, monkeypatch):
    from simager.gui import main_window as mwmod
    w.source = {"kind": "image", "mode": "image", "image_paths": ["x"], "label": "x", "size": 1}
    w.ed_dest.setText(str(tmp_path / "d"))
    w.ed_work.setText(str(tmp_path / "w"))
    w.ed_log.setText(str(tmp_path / "l"))
    monkeypatch.setattr(mwmod.config, "save_settings", lambda *a: None)
    import types
    monkeypatch.setattr(mwmod.jobmod, "build_source_spec", lambda spec: (spec["source"], None))
    monkeypatch.setattr(mwmod.checks, "run_checks", lambda *a, **k: types.SimpleNamespace(items=[], can_start=True))
    monkeypatch.setattr(mwmod.jobmod, "output_checks", lambda spec: [])
    launched = []
    monkeypatch.setattr(w, "launch_engine", lambda spec, a, b: launched.append(spec))
    return launched


def test_physical_invalid_chars_block_start(win, tmp_path, monkeypatch):
    ans = Answers(monkeypatch, "このまま開始")
    launched = physical_ready(win, tmp_path, monkeypatch)
    win.ed_base.setText("bad:name")
    win.spec_checked = win.build_spec()
    win.start_acquisition()
    assert len(ans.warnings) == 1 and ":" in ans.warnings[0] and not ans.asked and not launched
    win.ed_base.setText("fine")
    win.evid_row.check.setChecked(False)
    win.ed_desc.setText("a?b")
    win.spec_checked = win.build_spec()
    win.start_acquisition()
    assert len(ans.warnings) == 2 and "?" in ans.warnings[1] and not launched and not ans.confirm_texts


def test_physical_warn_confirm_flow(win, tmp_path, monkeypatch):
    launched = physical_ready(win, tmp_path, monkeypatch)
    ans = Answers(monkeypatch, "戻って直す")
    win.ed_base.setText("日本語の名前")
    win.spec_checked = win.build_spec()
    win.start_acquisition()
    assert ans.confirm_texts == [naming.CONFIRM] and ans.default == ["戻って直す"]
    assert not ans.asked and not launched and not ans.warnings
    ans.button = "このまま開始"
    win.start_acquisition()
    assert ans.asked and len(launched) == 1
    assert launched[0]["output"]["base_name"] == "日本語の名前" and launched[0]["case"]["description"] == "日本語の名前"


def test_physical_stale_spec_still_detected(win, tmp_path, monkeypatch):
    ans = Answers(monkeypatch, "このまま開始")
    launched = physical_ready(win, tmp_path, monkeypatch)
    win.ed_base.setText("ok_name")
    win.spec_checked = win.build_spec()
    win.ed_base.setText("changed_name")
    win.start_acquisition()
    assert ans.warnings and "安全確認の後に設定が変更されました" in ans.warnings[0]
    assert not launched and win.report is None


def test_physical_requires_a_hash(win, tmp_path, monkeypatch):
    ans = Answers(monkeypatch, "このまま開始")
    launched = physical_ready(win, tmp_path, monkeypatch)
    for ck in (win.ck_md5, win.ck_sha1, win.ck_sha256):
        ck.setChecked(False)
    win.spec_checked = win.build_spec()
    win.start_acquisition()
    assert ans.warnings == ["ハッシュ方式を1つ以上選択してください"] and not launched


def test_logical_start_checks(win, tmp_path, monkeypatch):
    from simager.gui import logical_tab as lt
    ans = Answers(monkeypatch, "戻って直す")
    launched = []
    monkeypatch.setattr(win, "launch_engine", lambda spec, a, b: launched.append(spec))
    monkeypatch.setattr(lt.config, "save_settings", lambda *a: None)
    t = win.logical_tab
    t.sources.add_path(str(tmp_path))
    t.ed_dest.setText(str(tmp_path / "out"))
    win.ed_work.setText(str(tmp_path / "w"))
    win.ed_log.setText(str(tmp_path / "l"))
    t.ed_base.setText("OK_1")
    t.evid_row.check.setChecked(False)
    t.ed_desc.setText("bad|desc")
    t.start()
    assert "|" in ans.warnings[-1] and not launched and not ans.confirm_texts
    t.ed_desc.setText("日本語")
    t.start()
    assert ans.confirm_texts == [naming.CONFIRM] and not launched and not ans.asked
    ans.button = "このまま開始"
    from simager.safety import checks
    t.report = checks.SafetyReport([checks.CheckItem("保存先", "保存先", checks.SAFE, "ok")])
    t.spec_checked = t.build_spec()
    t.start()
    assert len(launched) == 1 and launched[0]["case"]["description"] == "日本語"


def test_rescue_and_convert_start_checks(win, tmp_path, monkeypatch):
    from simager.device import enumerate as en
    from simager.gui import convert_tab as ct
    from simager.gui import rescue_tab as rt
    ans = Answers(monkeypatch, "戻って直す")
    launched = []
    monkeypatch.setattr(win, "launch_engine", lambda spec, a, b: launched.append(spec))
    monkeypatch.setattr(rt.config, "save_settings", lambda *a: None)
    monkeypatch.setattr(ct.config, "save_settings", lambda *a: None)
    monkeypatch.setattr(rt.k, "is_admin", lambda: True)
    win.ed_work.setText(str(tmp_path / "w"))
    win.ed_log.setText(str(tmp_path / "l"))
    win.disks = [en.DiskInfo(number=3, path=r"\\.\PhysicalDrive3", interface_path="usb#x", instance_id="USB\\X\\1",
                             vendor="ACME", model="M", serial="SN1", bus_type="USB", removable=True, size=500 << 30,
                             logical_sector_size=512, physical_sector_size=4096, unique_id_digest="abc",
                             partition_style="GPT", disk_id="{1}", writable=True, os_read_only=False)]
    r = win.rescue_tab
    r.refresh_disks()
    r.cb_disk.setCurrentIndex(0)
    r.ed_dest.setText(str(tmp_path / "out"))
    r.ed_base.setText("R:1")
    r.start()
    assert ans.warnings and not launched
    r.ed_base.setText("R 1")
    r.start()
    assert ans.confirm_texts and not launched and not ans.asked
    from simager.safety import checks
    ok = checks.SafetyReport()
    ok.add("保存先", "容量", checks.SAFE, "OK")
    monkeypatch.setattr(rt.rjob, "preview_report", lambda spec, resolver=None: ok)
    r.run_safety()
    r.wait_checks()
    QtW.QApplication.processEvents()
    r.safety.ck_confirm.setChecked(True)
    ans.button = "このまま開始"
    r.start()
    assert len(launched) == 1 and launched[0]["mode"] == "rescue"

    src = tmp_path / "ev.dd"
    src.write_bytes(bytes(1024))
    c = win.convert_tab
    c.ed_input.setText(str(src))
    c.inspect_input(reset_name=True)
    c.ed_dest.setText(str(tmp_path / "cout"))
    c.evid_row.check.setChecked(False)
    c.ed_desc.setText("a*b")
    ans.warnings.clear()
    c.start()
    assert ans.warnings and "*" in ans.warnings[-1] and len(launched) == 1
    c.ed_desc.setText("説明")
    ans.button = "戻って直す"
    n = len(ans.confirm_texts)
    c.start()
    assert len(ans.confirm_texts) == n + 1 and len(launched) == 1
    ans.button = "このまま開始"
    c.start()
    assert len(launched) == 2 and launched[1]["mode"] == "convert"


def checked(t):
    return [n for ck, n in ((t.ck_md5, "md5"), (t.ck_sha1, "sha1"), (t.ck_sha256, "sha256")) if ck.isChecked()]


@pytest.mark.parametrize("where", ["physical", "rescue", "convert"])
def test_all_hashes_by_default_and_kept_across_formats(win, where):
    t = {"physical": win, "rescue": win.rescue_tab, "convert": win.convert_tab}[where]
    for fmt in ("RAW", "E01", "AFF4"):
        t.cb_format.setCurrentText(fmt)
        assert checked(t) == ["md5", "sha1", "sha256"]
    t.ck_sha1.setChecked(False)
    t.cb_format.setCurrentText("E01")
    assert checked(t) == ["md5", "sha256"]
    assert t.ck_sha256.isEnabled()


def test_physical_startup_ignores_saved_hashes(qapp, monkeypatch):
    from simager import config
    from simager.gui import main_window as mwmod
    monkeypatch.setattr(mwmod.MainWindow, "refresh_inventory", lambda self: None)
    real = config.load_settings

    def fake(work):
        s = real(work)
        s.update(hashes=["sha256"], format="AFF4")
        return s
    monkeypatch.setattr(mwmod.config, "load_settings", fake)
    w = mwmod.MainWindow()
    try:
        assert w.cb_format.currentText() == "AFF4" and checked(w) == ["md5", "sha1", "sha256"]
    finally:
        w.close()
    monkeypatch.setattr(mwmod.config, "load_settings", lambda work: dict(real(work), hashes=["sha256"], format="E01"))
    w = mwmod.MainWindow()
    try:
        assert checked(w) == ["md5", "sha1", "sha256"]
    finally:
        w.close()


def test_logical_hashes_stay_mandatory(win):
    t = win.logical_tab
    assert t.build_spec()["hashes"] == ["md5", "sha1", "sha256"]
    assert not t.ck_md5.isEnabled() and not t.ck_sha256.isEnabled()


def test_model_part_and_with_model():
    assert naming.model_part("Samsung SSD 870 EVO 1TB") == "Samsung_SSD_870_EVO_1TB"
    assert naming.model_part(" WDC  WD10EZEX-08WN4A0 ") == "WDC_WD10EZEX-08WN4A0"
    assert naming.model_part("ＳａｎＤｉｓｋ Ultra, Kingston/DT") == "SanDisk_Ultra_Kingston_DT"
    assert naming.model_part("") == "" and naming.model_part("日本語") == ""
    assert naming.with_model("20261003_", "Samsung SSD 870") == "20261003_Samsung_SSD_870"
    assert naming.with_model("20261003_Tokyo", "Samsung SSD 870") == "20261003_Tokyo_Samsung_SSD_870"
    assert naming.with_model("20261003_Tokyo-", "X1") == "20261003_Tokyo-X1"
    assert naming.with_model("", "X1") == "X1"
    assert naming.with_model("20261003_X1", "X1") == "20261003_X1"
    assert naming.with_model("20261003_", "") == "20261003_"


def test_name_row_model_button():
    QtW.QApplication.instance() or QtW.QApplication([])
    model = {"v": ""}
    row = naming.NameRow(QtW.QLineEdit("20261003_"), model=lambda: model["v"])
    assert not row.btn_model.isHidden() and not row.btn_model.isEnabled()
    model["v"] = "Samsung SSD 870 EVO 1TB"
    row.refresh_model()
    assert row.btn_model.isEnabled()
    row.btn_model.click()
    assert row.edit.text() == "20261003_Samsung_SSD_870_EVO_1TB"
    row.btn_model.click()
    assert row.edit.text() == "20261003_Samsung_SSD_870_EVO_1TB"
    assert naming.NameRow(QtW.QLineEdit()).btn_model.isHidden()


def test_failed_engine_start_keeps_the_failure_on_screen(win, tmp_path, monkeypatch):
    physical_ready(win, tmp_path, monkeypatch)
    Answers(monkeypatch, "このまま開始")
    monkeypatch.setattr(win, "launch_engine", lambda spec, ev, fin: fin(-1))
    win.ed_base.setText("fine")
    win.spec_checked = win.build_spec()
    win.start_acquisition()
    assert not win.btn_cancel.isEnabled() and win.tabs.currentIndex() == 4
    assert "異常終了" in win.lbl_stage.text() and "結果が返りませんでした" in win.result_view.toPlainText()


def test_confirmation_table_escapes_paths_and_labels(win, tmp_path, monkeypatch):
    physical_ready(win, tmp_path, monkeypatch)
    win.source = dict(win.source, label="<b>証拠 & テスト</b>")
    win.ed_dest.setText(str(tmp_path / "a<b>&c"))
    html_text = win._confirm_html(win.build_spec())
    assert "&lt;b&gt;証拠 &amp; テスト&lt;/b&gt;" in html_text and "a&lt;b&gt;&amp;c" in html_text
    assert "<b>証拠" not in html_text
