"""Convert tab (offscreen, no engine is launched)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtW = pytest.importorskip("PySide6.QtWidgets")


@pytest.fixture(scope="module")
def qapp():
    yield QtW.QApplication.instance() or QtW.QApplication([])


@pytest.fixture
def win(qapp):
    from simager.gui import main_window as mwmod
    w = mwmod.MainWindow()
    yield w
    w.close()
    qapp.processEvents()


def result(**over):
    r = {"status": "COMPLETE", "verification_result": "PASS", "evidence_type": "Derived Evidence（変換）",
         "source_format": "RAW", "source_image": [r"C:\in\a.dd"],
         "source_container_hashes": {r"C:\in\a.dd": {"sha256": "aa" * 32, "size": 1024}},
         "source_evidence_stream_hashes": {"md5": "bb" * 16, "sha256": "cc" * 32},
         "converted_format": "E01", "converted_image": [r"C:\out\a.E01"],
         "converted_container_hashes": {r"C:\out\a.E01": {"sha256": "dd" * 32, "size": 900}},
         "converted_evidence_stream_hashes": {"md5": "bb" * 16, "sha256": "cc" * 32},
         "carried_over": ["ケース情報（案件番号）を出力のメタデータに記録"], "not_carried": ["元の取得日時は引き継がれません"],
         "warnings": ["テスト警告"], "log_files": ["C:/log/a.log.json"]}
    r.update(over)
    return r


def test_tab_position(win):
    assert win.top.tabText(5) == "イメージ変換"
    assert win.top.widget(5) is win.convert_tab


def test_build_spec(win, tmp_path):
    t = win.convert_tab
    src = tmp_path / "evidence.dd"
    src.write_bytes(bytes(1024))
    t.ed_input.setText(str(src))
    assert t.inspect_input(reset_name=True).format == "RAW"
    assert "RAW" in t.lbl_detect.text() and "1024" in t.lbl_detect.text()
    assert t.ed_base.text() == "evidence_converted"
    t.ed_dest.setText(str(tmp_path / "out"))
    t.cb_format.setCurrentText("E01")
    t.sp_seg.setValue(2)
    t.ed_case.setText("C1")
    spec = t.build_spec()
    assert spec["mode"] == "convert" and spec["input"] == str(src)
    assert spec["output"] == {"format": "E01", "dest_dir": str(tmp_path / "out"), "base_name": "evidence_converted",
                              "compression": "deflate", "level": t.sp_level.value(), "segment_size": 2 << 20}
    assert spec["hashes"] == ["md5", "sha1", "sha256"] and spec["verify"] is True
    assert spec["case"]["case_number"] == "C1" and spec["case"]["description"] == "evidence_converted"
    assert spec["work_dir"] == win.ed_work.text().strip() and spec["log_dir"] == str(tmp_path / "out")
    assert t.validate(spec) == ""
    t.ck_sha1.setChecked(False)
    assert t.ck_sha256.isEnabled()
    t.cb_format.setCurrentText("AFF4")
    spec = t.build_spec()
    assert spec["hashes"] == ["md5", "sha256"] and spec["output"]["segment_size"] == 0
    for ck in (t.ck_md5, t.ck_sha256):
        ck.setChecked(False)
    assert t.validate(t.build_spec()) == "ハッシュ方式を 1 つ以上選択してください"
    assert not t.sp_seg.isEnabled() and t.cb_comp.count() == 4
    t.cb_format.setCurrentText("RAW")
    assert t.cb_comp.count() == 1 and not t.sp_level.isEnabled()


def test_validate_and_busy(win, tmp_path, monkeypatch):
    t = win.convert_tab
    assert "入力" in t.validate(t.build_spec())
    t.ed_input.setText(str(tmp_path / "missing.dd"))
    assert "読み取れません" in t.validate(t.build_spec())
    assert "読み取れません" in t.lbl_detect.text()
    shown = []
    monkeypatch.setattr(QtW.QMessageBox, "warning", lambda *a, **k: shown.append(a[2]))
    win.proc = object()
    try:
        t.start()
    finally:
        win.proc = None
    assert shown and "実行中" in shown[0]


def test_progress_and_result(win):
    t = win.convert_tab
    t.on_event({"type": "stage", "stage": "convert", "text": "変換中"})
    t.on_event({"type": "convert_progress", "bytes": 50, "total": 100, "elapsed": 1.0})
    assert "変換中 50.0%" in t.lbl_stage.text() and "残り" in t.lbl_stage.text() and t.bar.value() == 500
    t.on_event({"type": "verify_progress", "bytes": 100, "total": 100, "elapsed": 2.0})
    assert "検証中 100.0%" in t.lbl_stage.text()

    t.on_event({"type": "result", "result": result()})
    t.on_finished(0)
    txt = t.result_view.toPlainText()
    assert "dcf5dc" in t.banner.styleSheet()
    for key in ("Derived Evidence", "Source Container Hash", "Source Evidence Stream Hash", "Converted Image",
                "Converted Container Hash", "Converted Evidence Stream Hash", "引き継いだ情報", "引き継げなかった情報",
                "ログファイル", "a.log.json"):
        assert key in txt
    assert "別のもの" in txt


@pytest.mark.parametrize("over,color", [
    ({"verification_result": "FAIL"}, "ffd6d6"), ({"verification_result": "NOT_VERIFIED"}, "fff3c4"),
    ({"status": "COMPLETE_WITH_ERRORS"}, "fff3c4"), ({"status": "FAILED"}, "ffd6d6"),
    ({"status": "BLOCKED", "verification_result": "NOT_VERIFIED"}, "ffd6d6")])
def test_banner_colors(win, over, color):
    t = win.convert_tab
    t.on_event({"type": "result", "result": result(**over)})
    t.on_finished(0)
    assert color in t.banner.styleSheet()


def test_no_result(win):
    t = win.convert_tab
    t.result = None
    win.proc = None
    t.on_finished(1)
    assert "ffd6d6" in t.banner.styleSheet() and t.btn_start.isEnabled()
