"""An AFF4 kept in several folders opens from the acquisition result, the verify tab and the rescue recheck
without the examiner adding the other volumes by hand."""
import json
import os
import time
from types import SimpleNamespace

import pytest

QtW = pytest.importorskip("PySide6.QtWidgets")


@pytest.fixture(scope="module")
def qapp():
    yield QtW.QApplication.instance() or QtW.QApplication([])


def wait(app, cond, timeout=120):
    t = time.time()
    while not cond():
        app.processEvents()
        time.sleep(0.02)
        if time.time() - t > timeout:
            raise TimeoutError
    app.processEvents()


@pytest.fixture(scope="module")
def striped(tmp_path_factory):
    from simager.engine.job import Job
    from test_job_end_to_end import make_spec
    from conftest import make_test_image
    tmp = tmp_path_factory.mktemp("striped")
    img = dict(make_test_image(str(tmp / "src.raw"), 20 << 20, seed=3), path=str(tmp / "src.raw"))
    spec = make_spec(img, tmp, "AFF4")
    os.makedirs(spec["output"]["dest_dir"], exist_ok=True)
    spec["output"]["destinations"] = [spec["output"]["dest_dir"], str(tmp / "d2")]
    spec["verify"] = False
    r = Job(spec, lambda e: None).run()
    assert r["status"] == "COMPLETE" and not any("失敗" in m for m in r["messages"]), r["messages"]
    log = [f for f in r["log_files"] if f.endswith(".log.json")][0]
    return r["output_files"], log, img


def test_verify_tab_prefill_and_log_bring_every_volume(qapp, striped, tmp_path):
    from PySide6.QtWidgets import QLineEdit
    from simager.gui.verify_tab import VerifyTab
    files, log, img = striped
    assert len(files) == 2 and os.path.dirname(files[0]) != os.path.dirname(files[1])
    mw = SimpleNamespace(proc=None, ed_log=QLineEdit(str(tmp_path)), ed_work=QLineEdit(str(tmp_path / "w")),
                         log_dir_for=lambda p: str(tmp_path / "vl"), launch_engine=lambda spec, *a: None,
                         announcer=SimpleNamespace(play=lambda *a: None))
    for pick in files:
        tab = VerifyTab(mw)
        assert tab.prefill(pick, log) is True
        assert tab.fmt == "AFF4" and sorted(tab.files) == sorted(files) and tab.btn_vol.isHidden()
        assert tab.ed_md5.text() == img["md5"]
        tab.close()
    tab = VerifyTab(mw)
    assert tab.prefill(files[1], None, files) is False and sorted(tab.files) == sorted(files)
    tab.close()
    tab = VerifyTab(mw)
    tab.load_log(log)
    assert sorted(tab.files) == sorted(files) and tab.ed_md5.text() == img["md5"]
    tab.close()


def test_acquisition_result_opens_contents_and_verify_with_every_volume(qapp, striped, monkeypatch):
    from simager.gui import image_content
    from simager.gui import main_window as mwmod
    files, log, img = striped
    opened = []

    class FakeDialog:
        def __init__(self, path, parent=None, extra=()):
            opened.append((path, list(extra)))

        def show(self):
            pass

        def isVisible(self):
            return True

        def close(self):
            pass
    monkeypatch.setattr(image_content, "ImageContentDialog", FakeDialog)
    w = mwmod.MainWindow()
    wait(qapp, lambda: w.btn_refresh.isEnabled())
    w._on_event({"type": "acquired", "files": list(files), "final": True, "verify": False, "status": "COMPLETE"})
    assert w.acquired_files == [files[0]] and w.btn_view_result.isEnabled()
    w.show_acquired_contents(files[0])
    assert opened == [(files[0], [files[1]])]
    w.result = {"log_files": [log]}
    w.verify_acquired(files[0])
    assert sorted(w.verify_tab.files) == sorted(files) and w.verify_tab.ed_md5.text() == img["md5"]
    w.close()


def test_rescue_recheck_hands_the_other_volumes_to_the_reader(tmp_path, monkeypatch):
    from simager.device import image_view as iv
    from simager.rescue import affected as A
    a, b = tmp_path / "x" / "R_1.aff4", tmp_path / "y" / "R_2.aff4"
    for p in (a, b):
        p.parent.mkdir()
        p.write_bytes(b"PK")
    log = tmp_path / "x" / "R.log.json"
    log.write_text(json.dumps({}), encoding="utf-8")
    seen = []

    class FakeReader:
        def __init__(self, path, block=None, extra=()):
            seen.append((path, list(extra)))

        def close(self):
            pass
    monkeypatch.setattr(iv, "InputReader", FakeReader)
    monkeypatch.setattr(A, "find_affected", lambda *a, **k: {"files": [], "partitions": [], "unread_total": 0,
                                                              "outside_partitions": 0})
    A.recheck({"output_files": [str(a), str(b)], "sector_size": 512, "bad_ranges": []}, str(log))
    assert seen == [(str(a), [str(b)])]
