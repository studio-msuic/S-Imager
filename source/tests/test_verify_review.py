"""2026-12-18 review of verification: split files, stored hashes, the verify tab and batch verification."""
import hashlib
import json
import os
import threading
from types import SimpleNamespace

import pytest

from simager.convert import inputs
from simager.engine import reader
from simager.engine.formats.ewf import EwfWriter, segment_number
from simager.engine.job import Job
from simager.engine.pipeline import Pipeline, PipelineConfig
from simager.verification import batch, standalone
from simager.verification import verify as vmod


def split(folder, nums, size=4096, odd=None):
    os.makedirs(folder, exist_ok=True)
    for i, n in enumerate(nums):
        with open(os.path.join(folder, f"s.{n:03d}"), "wb") as f:
            f.write(bytes([i + 1]) * ((odd or {}).get(n, size)))
    return [os.path.join(folder, f"s.{n:03d}") for n in nums]


# ---------------------------------------------------------------- split images
def test_any_segment_chosen_gives_every_segment_from_the_first(tmp_path):
    files = split(str(tmp_path), [1, 2, 3])
    for chosen in files:
        got, notes = reader.image_segments(chosen)
        assert got == files
        assert bool(notes) == (chosen != files[0])
        assert standalone.detect(chosen) == ("RAW", files)
        assert inputs.detect(chosen).files == files


@pytest.mark.parametrize("nums, chosen, what", [([2, 3], 3, "先頭のファイル s.001"), ([1, 2, 4, 5], 1, "途中のファイル s.003"),
                                                ([1, 2, 4, 5], 4, "途中のファイル s.003")])
def test_a_missing_segment_stops_every_reader(tmp_path, nums, chosen, what):
    split(str(tmp_path), nums)
    path = str(tmp_path / f"s.{chosen:03d}")
    for call in (reader.image_segments, standalone.detect, standalone.detect_with_notes):
        with pytest.raises(reader.SegmentError, match=what):
            call(path)
    with pytest.raises(inputs.InputError, match=what):
        inputs.detect(path)


def test_a_lone_numbered_file_is_read_with_a_note(tmp_path):
    split(str(tmp_path), [7])
    files, notes = reader.image_segments(str(tmp_path / "s.007"))
    assert files == [str(tmp_path / "s.007")] and "s.001 が見つかりません" in notes[0]


def test_segments_of_different_sizes_are_noted(tmp_path):
    split(str(tmp_path), [1, 2, 3], odd={2: 1000})
    _files, notes = reader.image_segments(str(tmp_path / "s.001"))
    assert "大きさがそろっていません" in notes[0] and "s.002 は 1000 バイト" in notes[0]
    split(str(tmp_path / "b"), [1, 2], odd={2: 9000})
    assert "s.002 は 9000 バイト" in reader.image_segments(str(tmp_path / "b" / "s.001"))[1][0]
    split(str(tmp_path / "c"), [1, 2], odd={2: 10})                          # a shorter last file is normal
    assert reader.image_segments(str(tmp_path / "c" / "s.001"))[1] == []


def _e01(tmp_path, data, seg=1 << 20, stored=None):
    raw = str(tmp_path / "src.dd")
    with open(raw, "wb") as f:
        f.write(data)
    src = reader.open_image_files([raw])
    w = EwfWriter(str(tmp_path / "e" / "img"), src.size, segment_size=seg, compression="none", level=0)
    w.open()
    res = Pipeline(src, w, PipelineConfig(block_size=1 << 20, workers=2, buffer_mb=16, hashes=("md5", "sha1"))).run()
    w.finalize(stored or res.hashes, src.errors)
    files = w.commit()
    src.close()
    return files


def test_e01_segments_gap_and_neighbours(tmp_path):
    files = _e01(tmp_path, os.urandom(3 << 20))
    assert len(files) >= 3
    with open(os.path.splitext(files[0])[0] + ".txt", "w") as f:                # a note next to the image is no segment
        f.write("x")
    assert standalone.detect(files[1]) == ("E01", files)
    os.remove(files[1])
    with pytest.raises(reader.SegmentError, match="img.E02 が見つかりません"):
        standalone.detect(files[0])
    with pytest.raises(inputs.InputError):
        inputs.detect(files[0])
    assert segment_number("E01") == 1 and segment_number("EAA") == 100 and segment_number("exe") is None
    assert segment_number("TXT") is not None                                   # only after E99 does that matter


def test_aff4_volumes_with_a_gap(tmp_path, monkeypatch):
    monkeypatch.setattr(standalone.lv, "is_logical", lambda p: False)
    for n in (1, 3):
        (tmp_path / f"v_{n}.aff4").write_bytes(b"PK")
    with pytest.raises(reader.SegmentError, match="v_1.aff4"):           # volumes are matched by URN, never by name
        standalone.detect(str(tmp_path / "v_1.aff4"))


# ---------------------------------------------------------------- stored hashes
def test_a_stored_sha1_is_compared_even_when_not_asked_for(tmp_path):
    files = _e01(tmp_path, os.urandom(2 << 20))
    for indep in (True, False):
        spec = {"format": "E01", "files": files, "expected": {}, "hashes": ["md5", "sha256"], "independent": indep,
                "workers": 1, "log_dir": str(tmp_path / "vl")}
        v = standalone.run_verify_job(spec, lambda e: None, threading.Event())["verification"]
        stored = {c["item"] for c in v["comparisons"] if c["reference"] == "イメージ内格納値"}
        assert {"MD5", "SHA1"} <= stored and v["status"] == "PASS", (indep, v["messages"])
    v = vmod.verify("E01", files, {}, None, ("md5", "sha256"), workers=1)          # asked directly for less
    assert any("SHA1 は照合していません" in m for m in v["messages"])


def test_a_wrong_stored_sha1_fails(tmp_path):
    data = os.urandom(2 << 20)
    files = _e01(tmp_path, data, stored={"md5": hashlib.md5(data).hexdigest(), "sha1": "1" * 40})
    v = vmod.verify("E01", files, {}, None, ("md5", "sha1"), workers=1)
    assert v["status"] == "FAIL" and any("SHA1" in m for m in v["messages"])


def test_a_stored_hash_that_is_not_computed_or_cannot_be_read_is_reported(tmp_path, monkeypatch):
    files = _e01(tmp_path, os.urandom(1 << 20))
    real = vmod._read_ewf_internal

    def internal(fs, hs, progress):
        name, info = real(fs, hs, progress)
        return name, dict(info, stored_hashes={"blake2b": "ab" * 32}, stored_errors=["SHA256 を読めない"])
    monkeypatch.setattr(vmod, "_read_ewf_internal", internal)
    v = vmod.verify("E01", files, {}, None, ("md5",), independent=False, workers=1)
    assert any("BLAKE2B は照合していません" in m for m in v["messages"]) and "SHA256 を読めない" in v["messages"]


def test_libewf_stored_hash_read_error_is_reported(tmp_path, monkeypatch):
    pyewf = pytest.importorskip("pyewf")
    files = _e01(tmp_path, os.urandom(1 << 20))
    real = pyewf.handle

    class Handle:
        def __init__(self):
            self._h = real()

        def get_hash_value(self, name):
            if name == "SHA1":
                raise OSError("壊れた hash section")
            return self._h.get_hash_value(name)

        def __getattr__(self, name):
            return getattr(self._h, name)
    monkeypatch.setattr(pyewf, "handle", Handle)
    v = vmod.verify("E01", files, {}, None, ("md5",), workers=1)
    assert any("SHA1 を読み取れませんでした" in m and "壊れた hash section" in m for m in v["messages"])


def test_a_container_hash_failure_is_flagged(tmp_path, monkeypatch):
    files = _e01(tmp_path, os.urandom(1 << 20))
    monkeypatch.setattr(vmod, "container_hashes", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("ディスクが外れた")))
    v = vmod.verify("E01", files, {}, None, ("md5",), workers=1)
    assert v["status"] == "PASS" and "RuntimeError: ディスクが外れた" in v["container_error"]
    text = standalone.text_report({"verification": v, "reference": {}})
    assert "コンテナ（ファイルごと）のハッシュを計算できませんでした" in text


def test_convert_marks_a_source_whose_stored_hash_does_not_match(tmp_path):
    from simager.convert.converter import run_convert_job
    data = os.urandom(2 << 20)
    files = _e01(tmp_path, data, stored={"md5": hashlib.md5(data).hexdigest(), "sha1": "2" * 40})
    o = {"format": "RAW", "dest_dir": str(tmp_path / "dest"), "base_name": "out", "segment_size": 0}
    spec = {"mode": "convert", "input": files[0], "output": o, "hashes": ["md5", "sha256"], "verify": True,
            "verify_workers": 1, "perf": {"block_size": 1 << 20, "workers": 2}, "work_dir": str(tmp_path / "w"),
            "log_dir": str(tmp_path / "l"), "case": {}}
    r = run_convert_job(spec, lambda e: None, threading.Event())
    assert r["source_stored_hash_mismatch"] is True
    sha1 = next(c for c in r["source_stored_hash_check"] if c["algorithm"] == "SHA1")
    assert not sha1["match"] and r["source_evidence_stream_hashes"]["sha1"] == hashlib.sha1(data).hexdigest()


# ---------------------------------------------------------------- batch verification
def _log(folder, name, img, hashes, status="COMPLETE"):
    p = os.path.join(folder, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"status": status, "acquisition_hashes": hashes, "output_files": [img], "source_size": 1 << 20,
                   "spec": {"output": {"format": "RAW"}}}, f)
    return p


def test_batch_reports_duplicates_conflicts_and_skipped_logs(tmp_path):
    data = os.urandom(1 << 20)
    img = str(tmp_path / "ev.dd")
    with open(img, "wb") as f:
        f.write(data)
    good = {"md5": hashlib.md5(data).hexdigest(), "sha256": hashlib.sha256(data).hexdigest()}
    _log(str(tmp_path), "a.log.json", img, good)
    _log(str(tmp_path), "b.log.json", img, good)                               # the same again
    _log(str(tmp_path), "c.log.json", img, dict(good, md5="f" * 32))             # another MD5 for the same image
    _log(str(tmp_path), "d.log.json", img, {"md5": "XYZ"})
    _log(str(tmp_path), "e.log.json", img, {}, status="FAILED")
    items, problems = batch.find_items(str(tmp_path))
    assert [os.path.basename(i["log"]) for i in items] == ["a.log.json", "c.log.json"]
    text = "\n".join(problems)
    assert "b.log.json" in text and "1 回だけ検証します" in text
    assert "c.log.json" in text and "ハッシュまたは大きさが違います" in text
    assert "d.log.json" in text and "形式が正しくない" in text
    assert "e.log.json" in text and "取得結果: FAILED" in text
    spec = {"items": items, "hashes": ["md5", "sha256"], "workers": 1, "independent": True, "problems": problems,
            "log_dirs": [str(tmp_path / "v")] * len(items), "summary_dir": str(tmp_path / "sum")}
    out = batch.run_batch_job(spec, lambda e: None, threading.Event())
    assert [x["status"] for x in out["results"]] == ["PASS", "FAIL"]
    summary = open([f for f in out["summary_files"] if f.endswith(".txt")][0], encoding="utf-8-sig").read()
    assert f"検証しなかった取得ログ・注意: {len(problems)} 件" in summary and "[検証しなかった取得ログ・注意]" in summary


def test_batch_reports_a_split_image_with_a_missing_file(tmp_path):
    files = split(str(tmp_path), [1, 2, 3])
    data = b"".join(open(f, "rb").read() for f in files)
    _log(str(tmp_path), "a.log.json", files[0], {"md5": hashlib.md5(data).hexdigest()})
    os.remove(files[1])
    items, problems = batch.find_items(str(tmp_path))
    assert items and not items[0]["files"] and "s.002" in items[0]["missing"][0] and "s.002" in problems[0]


def test_batch_keeps_logs_that_differ_only_in_size(tmp_path):
    data = os.urandom(1 << 20)
    img = str(tmp_path / "ev.dd")
    with open(img, "wb") as f:
        f.write(data)
    good = {"md5": hashlib.md5(data).hexdigest()}
    _log(str(tmp_path), "a.log.json", img, good)
    p = _log(str(tmp_path), "b.log.json", img, good)
    d = json.load(open(p, encoding="utf-8"))
    d["source_size"] = (1 << 20) + 512
    json.dump(d, open(p, "w", encoding="utf-8"))
    items, problems = batch.find_items(str(tmp_path))
    assert [os.path.basename(i["log"]) for i in items] == ["a.log.json", "b.log.json"]
    assert "大きさが違います" in "\n".join(problems)
    spec = {"items": items, "hashes": ["md5"], "workers": 1, "independent": True, "problems": problems,
            "log_dirs": [str(tmp_path / "v")] * len(items), "summary_dir": str(tmp_path / "sum")}
    assert [x["status"] for x in batch.run_batch_job(spec, lambda e: None, threading.Event())["results"]] == ["PASS", "FAIL"]


@pytest.mark.parametrize("broken", [
    {"output_files": "ev.dd"}, {"acquisition_hashes": ["md5"]}, {"spec": ["RAW"]},
    {"acquisition_hashes": {"md5": 12345}}, {"source_size": "big"}, {"volume_parts": "x"}, {"memory": [1]},
    {"volume_parts": [{"acquisition_hashes": {"md5": "0" * 32}, "output_files": [None, 3]}]},
])
def test_batch_survives_a_broken_log(tmp_path, broken):
    data = os.urandom(4096)
    img = str(tmp_path / "ev.dd")
    open(img, "wb").write(data)
    p = _log(str(tmp_path), "a.log.json", img, {"md5": hashlib.md5(data).hexdigest()})
    d = json.load(open(p, encoding="utf-8"))
    d.update(broken)
    json.dump(d, open(p, "w", encoding="utf-8"))
    _log(str(tmp_path), "ok.log.json", img, {"sha256": hashlib.sha256(data).hexdigest()})
    items, problems = batch.find_items(str(tmp_path))
    assert any(os.path.basename(i["log"]) == "ok.log.json" for i in items)
    assert all(isinstance(x, str) for x in problems)


def test_raw_segments_past_999(tmp_path):
    folder = str(tmp_path)
    for n in range(1, 1003):
        with open(os.path.join(folder, f"big.{n:03d}"), "wb") as f:
            f.write(b"x")
    want = [os.path.join(folder, f"big.{n:03d}") for n in range(1, 1003)]
    for pick in ("big.001", "big.999", "big.1000", "big.1002"):
        got, notes = reader.image_segments(os.path.join(folder, pick))
        assert got == want, pick
    os.remove(os.path.join(folder, "big.1000"))
    with pytest.raises(reader.SegmentError, match=r"big\.1000"):
        reader.image_segments(os.path.join(folder, "big.1002"))


def test_batch_groups_striped_aff4_volumes_in_other_folders(tmp_path):
    import types
    from simager.engine.formats.aff4 import Aff4Writer
    data = os.urandom(512 * 200)
    w = Aff4Writer([str(tmp_path / "A" / "Ev"), str(tmp_path / "B" / "Ev")], len(data), 512, chunk_size=4096,
                   chunks_per_segment=2, meta={"tool": "S-Imager test"})
    w.open()
    blk = types.SimpleNamespace(data=data, offset=0)
    w.write(blk, w.prepare(blk))
    w.finalize({"md5": hashlib.md5(data).hexdigest()}, [])
    files = w.commit()
    p = os.path.join(str(tmp_path), "acq.log.json")
    json.dump({"status": "COMPLETE", "acquisition_hashes": {"md5": hashlib.md5(data).hexdigest()}, "output_files": files,
               "source_size": len(data), "spec": {"output": {"format": "AFF4"}}}, open(p, "w", encoding="utf-8"))
    items, problems = batch.find_items(str(tmp_path))
    assert len(items) == 1 and sorted(items[0]["files"]) == sorted(files), problems


# ---------------------------------------------------------------- verify tab
@pytest.fixture(scope="module")
def qapp():
    from PySide6 import QtWidgets as QtW
    yield QtW.QApplication.instance() or QtW.QApplication([])


@pytest.fixture
def tab(qapp, tmp_path):
    from PySide6.QtWidgets import QLineEdit
    from simager.gui.verify_tab import VerifyTab
    launched = []
    mw = SimpleNamespace(proc=None, ed_log=QLineEdit(str(tmp_path)), ed_work=QLineEdit(str(tmp_path / "w")),
                         log_dir_for=lambda p: str(tmp_path / "vl"), launch_engine=lambda spec, *a: launched.append(spec),
                         announcer=SimpleNamespace(play=lambda *a: None))
    t = VerifyTab(mw)
    t.launched = launched
    yield t
    t.close()


def press(tab):
    """The start button, as after the previous run finished."""
    tab.btn.setEnabled(True)
    tab.btn.click()


def _acquired(tmp_path, image_file):
    from test_job_end_to_end import make_spec
    spec = make_spec(image_file(1 << 20), tmp_path, "RAW")
    spec["verify"] = False
    r = Job(spec, lambda e: None).run()
    return r["output_files"][0], [f for f in r["log_files"] if f.endswith(".log.json")][0], r


def test_values_changed_from_the_log_are_recorded_with_the_log_values(tab, tmp_path, image_file):
    img, log, r = _acquired(tmp_path, image_file)
    tab.set_image(img)
    tab.load_log(log)
    press(tab)
    assert tab.launched[-1]["reference_source"] == "取得ログ" and tab.launched[-1]["expected_size"]
    tab.ed_md5.setText("0" * 32)
    press(tab)
    spec = tab.launched[-1]
    assert spec["reference_source"] == "手入力（取得ログの値から変更）" and spec["expected"]["md5"] == "0" * 32
    assert spec["reference_log_hashes"]["md5"] == r["acquisition_hashes"]["md5"] and spec["expected_size"] is None
    out = standalone.run_verify_job(dict(spec, log_dir=str(tmp_path / "vl")), lambda e: None, threading.Event())
    text = open([f for f in out["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert "手入力（取得ログの値から変更）" in text and r["acquisition_hashes"]["md5"] in text and "照合には使っていません" in text


def test_another_image_clears_the_reference_and_a_foreign_log_is_noted(tab, tmp_path, image_file):
    img, log, _r = _acquired(tmp_path, image_file)
    other = image_file(1 << 20, seed=5, name="other.raw")["path"]
    tab.set_image(img)
    tab.load_log(log)
    assert tab.ed_md5.text() and not tab.log_note
    tab.set_image(other)
    assert tab.ed_md5.text() == "" and tab.ed_log.text() == ""
    tab.load_log(log)
    assert "記録されていません" in tab.log_note and not tab.lbl_ref_note.isHidden()
    press(tab)
    assert tab.launched[-1]["reference_notes"] == [tab.log_note]


def test_a_split_image_with_a_missing_file_cannot_be_chosen(tab, tmp_path):
    split(str(tmp_path), [1, 2, 4])
    tab.set_image(str(tmp_path / "s.001"))
    assert tab.files == [] and "検証できません" in tab.lbl_files.text()
    split(str(tmp_path / "ok"), [1, 2, 3], odd={2: 100})
    tab.set_image(str(tmp_path / "ok" / "s.003"))
    assert len(tab.files) == 3 and "注意:" in tab.lbl_files.text()
    press(tab)
    assert len(tab.launched[-1]["image_notes"]) == 2


def test_a_folder_that_cannot_be_written_keeps_the_verify_result(tmp_path):
    data = os.urandom(1 << 20)
    img = tmp_path / "a.dd"
    img.write_bytes(data)
    blocker = tmp_path / "readonly"
    blocker.write_bytes(b"")                       # a file where the log folder would go: makedirs fails
    events = []
    spec = {"format": "RAW", "files": [str(img)], "expected": {"sha256": hashlib.sha256(data).hexdigest()},
            "hashes": ["sha256"], "workers": 1, "log_dir": str(blocker / "logs")}
    r = standalone.run_verify_job(spec, events.append, threading.Event())
    assert r["verification"]["status"] == "PASS" and r["log_files"] == []
    assert "書き込めませんでした" in r["log_error"]
    got = [e for e in events if e["type"] == "verify_result"]
    assert len(got) == 1 and got[0]["result"]["verification"]["status"] == "PASS"
    assert "書き込めませんでした" in standalone.text_report(got[0]["result"]) or got[0]["result"]["log_error"]


def test_a_summary_that_cannot_be_written_is_reported(tmp_path, monkeypatch):
    def fail(folder, out):
        raise PermissionError(13, "アクセスが拒否されました")
    monkeypatch.setattr(batch, "write_summary", fail)
    data = os.urandom(1 << 16)
    img = tmp_path / "b.dd"
    img.write_bytes(data)
    item = {"log": str(tmp_path / "x.log.json"), "label": "", "recorded": str(img), "format": "RAW", "files": [str(img)],
            "missing": [], "expected": {"sha256": hashlib.sha256(data).hexdigest()}, "expected_size": None}
    out = batch.run_batch_job({"items": [item], "hashes": ["sha256"], "workers": 1, "log_dirs": [str(tmp_path / "v")],
                               "summary_dir": str(tmp_path / "s")}, lambda e: None, threading.Event())
    assert out["results"][0]["status"] == "PASS" and "一括検証の一覧を書けません" in out["summary_error"]


def test_independent_e01_verification_in_a_folder_over_260_characters(long_dir, image_file):
    from test_convert import make_e01

    from simager.verification import verify as V
    img = image_file(size=3 << 20)
    files = make_e01(img, os.path.join(long_dir, "EV"))
    assert len(files[0]) > 260
    r = V.verify("E01", files, {"md5": img["md5"], "sha256": img["sha256"]}, img["size"], independent=True, workers=2)
    assert r["status"] == "PASS" and "libewf" in r["reader"], r
