"""一括検証: フォルダの中の取得ログからイメージを集め、1 つずつ検証して一覧を出す。"""
import csv
import json
import os
import shutil
import threading

import pytest

from simager.engine.job import Job
from simager.verification import batch

from test_job_end_to_end import make_spec


def _acquire(image_file, tmp_path, fmt, name, size=4 << 20):
    img = image_file(size)
    spec = make_spec(img, tmp_path, fmt)
    spec["output"]["base_name"] = name
    spec["log_dir"] = spec["output"]["dest_dir"]
    spec["verify"] = False
    r = Job(spec, lambda e: None).run()
    assert r["status"] == "COMPLETE", r["messages"]
    return r


def test_logs_in_a_moved_folder_are_found_and_verified(image_file, tmp_path):
    for fmt, name in (("E01", "A01"), ("AFF4", "B01"), ("RAW", "C01")):
        _acquire(image_file, tmp_path, fmt, name)
    moved = tmp_path / "case" / "evidence"
    shutil.move(str(tmp_path / "dest"), str(moved))
    items, problems = batch.find_items(str(tmp_path / "case"))
    assert problems == [] and sorted(it["format"] for it in items) == ["AFF4", "E01", "RAW"]
    assert all(os.path.dirname(it["files"][0]) == str(moved) for it in items)
    raw = next(it for it in items if it["format"] == "RAW")["files"][0]
    with open(raw, "r+b") as f:
        f.seek(1000)
        f.write(b"X")
    spec = {"items": items, "hashes": ["md5", "sha256"], "workers": 2, "independent": True,
            "log_dirs": [str(tmp_path / "vlogs")] * len(items), "summary_dir": str(tmp_path / "summary")}
    events = []
    out = batch.run_batch_job(spec, events.append, threading.Event())
    st = {it["format"]: x["status"] for it, x in zip(items, out["results"])}
    assert st == {"E01": "PASS", "AFF4": "PASS", "RAW": "FAIL"} and not out["stopped"]
    assert [e["index"] for e in events if e["type"] == "batch_item_result"] == [0, 1, 2]
    csv_path = next(f for f in out["summary_files"] if f.endswith(".csv"))
    rows = list(csv.reader(open(csv_path, encoding="utf-8-sig")))
    assert len(rows) == 4 and {r[0] for r in rows[1:]} == {"PASS（一致）", "FAIL（不一致または破損）"}
    assert all(r[5].endswith(".log.txt") and os.path.exists(r[5]) for r in rows[1:])
    assert "SHA256" in rows[1][3] and "MD5" in rows[1][3]


def test_missing_image_is_listed_and_verify_logs_are_ignored(image_file, tmp_path):
    r = _acquire(image_file, tmp_path, "E01", "D01")
    os.remove(r["output_files"][0])
    (tmp_path / "dest" / "D01_verify_20261212_000000.log.json").write_text("{}", encoding="utf-8")
    (tmp_path / "dest" / "broken.log.json").write_text("{", encoding="utf-8")
    items, problems = batch.find_items(str(tmp_path / "dest"))
    assert len(items) == 1 and items[0]["files"] == [] and items[0]["missing"]
    assert len(problems) == 1 and "broken.log.json" in problems[0]
    out = batch.run_batch_job({"items": items, "log_dirs": [str(tmp_path)], "summary_dir": str(tmp_path / "s")},
                              lambda e: None, threading.Event())
    assert [x["status"] for x in out["results"]] == [batch.MISSING]
    txt = open(next(f for f in out["summary_files"] if f.endswith(".txt")), encoding="utf-8-sig").read()
    assert "イメージが見つかりません" in txt


def test_parts_of_one_log_disk_volumes_and_memory(tmp_path):
    for n in ("EV.E01", "EV_C.E01", "EV.mem"):
        (tmp_path / n).write_bytes(b"x")
    h = {"md5": "0" * 32, "sha256": "1" * 64}
    log = {"spec": {"output": {"format": "E01"}}, "status": "COMPLETE", "acquisition_hashes": h, "source_size": 10,
           "output_files": [str(tmp_path / "EV.E01"), str(tmp_path / "EV_C.E01")],
           "volume_parts": [{"volume": "C:\\", "suffix": "C", "acquisition_hashes": h, "source_size": 5,
                             "output_files": [str(tmp_path / "EV_C.E01")]}],
           "memory": {"acquisition_hashes": h, "output_files": [str(tmp_path / "EV.mem")]}}
    p = tmp_path / "EV_20261212.log.json"
    p.write_text(json.dumps(log), encoding="utf-8")
    items, problems = batch.log_items(str(p))
    assert [(os.path.basename(it["recorded"]), it["format"], it["expected_size"]) for it in items] == [
        ("EV.mem", "RAW", None), ("EV.E01", "E01", 10), ("EV_C.E01", "E01", 5)]
    assert items[2]["label"] == "復号済みボリューム C:\\"
    assert os.path.basename(items[0]["files"][0]) == "EV.mem"
    assert all(not it["files"] and "署名" in it["missing"][0] for it in items[1:]) and len(problems) == 2
    for mode in ("convert", "restore"):
        p.write_text(json.dumps(dict(log, mode=mode)), encoding="utf-8")
        assert batch.items_from_log(str(p)) == []


def test_stop_keeps_finished_results_and_writes_no_log_for_the_stopped_one(image_file, tmp_path):
    _acquire(image_file, tmp_path, "E01", "E01A", 4 << 20)
    _acquire(image_file, tmp_path, "E01", "E01B", 96 << 20)
    items, _ = batch.find_items(str(tmp_path / "dest"))
    items.sort(key=lambda it: it["files"][0])
    stop = threading.Event()

    def emit(ev):
        if ev.get("type") == "verify_progress" and ev.get("index") == 1 and ev["bytes"] > 0:
            stop.set()
    vlogs = tmp_path / "vlogs"
    out = batch.run_batch_job({"items": items, "workers": 1, "log_dirs": [str(vlogs)] * 2,
                               "summary_dir": str(tmp_path / "s")}, emit, stop)
    assert out["stopped"] and [x["status"] for x in out["results"]] == ["PASS"]
    assert len([f for f in os.listdir(vlogs) if f.endswith(".log.json")]) == 1


def test_engine_runs_the_batch(image_file, tmp_path):
    from test_job_end_to_end import _engine
    _acquire(image_file, tmp_path, "E01", "F01")
    items, _ = batch.find_items(str(tmp_path / "dest"))
    p = _engine({"verify_batch": True, "items": items, "log_dirs": [str(tmp_path / "v")], "summary_dir": str(tmp_path / "s"),
                 "log_dir": str(tmp_path / "s"), "work_dir": str(tmp_path / "work")})
    res = None
    for line in p.stdout:
        ev = json.loads(line)
        if ev["type"] == "batch_result":
            res = ev["result"]
    p.wait(60)
    assert [x["status"] for x in res["results"]] == ["PASS"] and len(res["summary_files"]) == 2


def test_verify_tab_lists_and_runs_the_batch(image_file, tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets as QtW
    from simager.gui import main_window as mwmod
    import time
    app = QtW.QApplication.instance() or QtW.QApplication([])
    _acquire(image_file, tmp_path, "E01", "G01")
    _acquire(image_file, tmp_path, "AFF4", "G02")
    w = mwmod.MainWindow()
    played = []
    monkeypatch.setattr(w.announcer, "play", lambda key, name, queue=False: played.append(key))
    v = w.verify_tab
    v.add_dropped([str(tmp_path / "dest")])
    t0 = time.time()
    while v._find is not None and time.time() - t0 < 30:
        app.processEvents()
    assert v.batch_table.rowCount() == 2 and v.btn_batch.isEnabled()
    w.ed_work.setText(str(tmp_path / "work"))
    v.start_batch()
    t0 = time.time()
    while w.proc is not None and time.time() - t0 < 120:
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()
    assert [v.batch_table.item(r, 0).text() for r in range(2)] == ["PASS（一致）"] * 2
    assert played == ["batch_ok"] and "一括検証が終わりました" in v.lbl_status.text()
    w.close()
