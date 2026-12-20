"""Full job (safety -> acquire -> finalize -> verify -> logs) on RAW image sources,
both in-process and through the engine subprocess protocol."""
import json
import os
import subprocess
import sys

import pytest

from simager.engine.job import Job

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def make_spec(img, tmp_path, fmt="E01", **out):
    o = {"format": fmt, "dest_dir": str(tmp_path / "dest"), "base_name": "EV01", "segment_size": 0,
         "compression": "deflate", "level": 1}
    o.update(out)
    return {
        "source": {"kind": "image", "mode": "image", "image_paths": [img["path"]], "label": "test.raw"},
        "output": o,
        "perf": {"block_size": 1 << 20, "queue_depth": 4, "workers": 4, "buffer_mb": 32},
        "hashes": ["md5", "sha1", "sha256"],
        "verify": True,
        "case": {"case_number": "C-1", "evidence_number": "E-1", "examiner": "tester", "description": "d", "notes": ""},
        "work_dir": str(tmp_path / "work"),
        "log_dir": str(tmp_path / "logs"),
    }


@pytest.mark.parametrize("fmt", ["RAW", "E01"])
def test_job_in_process(image_file, tmp_path, fmt):
    img = image_file(12 << 20)
    events = []
    r = Job(make_spec(img, tmp_path, fmt), events.append).run()
    assert r["status"] == "COMPLETE", r["messages"]
    assert r["acquisition_hashes"]["md5"] == img["md5"]
    v = r["verification"]
    assert v["status"] == "PASS", v
    assert v["restored_hashes"]["sha256"] == img["sha256"]
    if fmt == "E01":
        assert v["reader"].startswith("libewf")
    assert v["container_hashes"]
    txt = [f for f in r["log_files"] if f.endswith(".log.txt")][0]
    body = open(txt, encoding="utf-8-sig").read()
    assert "PASS" in body and img["md5"] in body
    assert any(e["type"] == "progress" for e in events)
    assert any(e["type"] == "result" for e in events)


def test_e01_md5_sha1_without_sha256(image_file, tmp_path):
    import hashlib
    import pyewf
    img = image_file(12 << 20)
    spec = make_spec(img, tmp_path, "E01")
    spec["hashes"] = ["md5", "sha1"]
    r = Job(spec, lambda e: None).run()
    assert r["status"] == "COMPLETE", r["messages"]
    v = r["verification"]
    assert v["status"] == "PASS", v
    assert set(v["restored_hashes"]) == {"md5", "sha1"} and set(r["acquisition_hashes"]) == {"md5", "sha1"}
    sha1 = hashlib.sha1(open(img["path"], "rb").read()).hexdigest()
    assert r["acquisition_hashes"]["sha1"] == sha1
    h = pyewf.handle()
    h.open(pyewf.glob(r["output_files"][0]))
    try:
        assert h.get_hash_value("SHA1") == sha1 and h.get_hash_value("MD5") == img["md5"]
    finally:
        h.close()


def test_job_blocked_when_output_exists(image_file, tmp_path):
    img = image_file(1 << 20)
    os.makedirs(tmp_path / "dest")
    (tmp_path / "dest" / "EV01.E01").write_bytes(b"old")
    r = Job(make_spec(img, tmp_path), lambda e: None).run()
    assert r["status"] == "BLOCKED"
    assert (tmp_path / "dest" / "EV01.E01").read_bytes() == b"old"


def test_engine_subprocess_protocol(image_file, tmp_path):
    img = image_file(8 << 20)
    spec = make_spec(img, tmp_path)
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    p = subprocess.Popen([sys.executable, "-m", "simager.engine.main"], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True, encoding="utf-8", env=env)
    p.stdin.write(json.dumps(spec) + "\n")
    p.stdin.flush()
    res = None
    for line in p.stdout:
        ev = json.loads(line)
        if ev["type"] == "result":
            res = ev["result"]
            break
    p.stdin.close()
    p.wait(60)
    assert res["status"] == "COMPLETE" and res["verification"]["status"] == "PASS"


def test_engine_stops_when_gui_disappears(image_file, tmp_path):
    img = image_file(8 << 20)
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    p = subprocess.run([sys.executable, "-m", "simager.engine.main"], input=json.dumps(make_spec(img, tmp_path)) + "\n",
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=300)
    res = [json.loads(l) for l in p.stdout.splitlines() if '"result"' in l][-1]["result"]
    assert res["status"] in ("CANCELLED", "COMPLETE")
    if res["status"] == "CANCELLED":
        assert not os.path.exists(tmp_path / "dest" / "EV01.E01")


def test_cancel_during_verify_keeps_acquisition_log(image_file, tmp_path):
    import json as _json
    import threading
    img = image_file(96 << 20)
    cancel = threading.Event()
    seen = []

    def emit(ev):
        seen.append(ev)
        if ev.get("type") == "verify_progress" and ev["bytes"] > 0:
            cancel.set()
    spec = make_spec(img, tmp_path, "E01")
    spec["perf"]["workers"] = 1
    r = Job(spec, emit, cancel).run()
    assert r["status"] == "COMPLETE"                       # the acquisition itself completed
    assert r["verification"]["status"] == "SKIPPED"        # verification was stopped: nothing recorded about it
    assert os.path.exists(tmp_path / "dest" / "EV01.E01")  # image kept under its final name
    # the log written right after acquisition was updated in place, not duplicated
    logs = sorted(os.listdir(tmp_path / "logs"))
    assert len([f for f in logs if f.endswith(".log.json")]) == 1
    data = _json.load(open(tmp_path / "logs" / [f for f in logs if f.endswith(".log.json")][0], encoding="utf-8"))
    assert data["status"] == "COMPLETE" and data["acquisition_hashes"]["md5"] == img["md5"]
    assert data["verification"]["status"] == "SKIPPED"
    body = open(tmp_path / "logs" / [f for f in logs if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert "検証" not in body.split("[ハッシュ]")[1].split("[読み取りエラー]")[0]
    assert any("保全（取得）ログを出力しました" in e.get("message", "") for e in seen)


def test_skip_verify_only_stops_the_verification(image_file, tmp_path):
    import threading
    img = image_file(96 << 20)
    skip = threading.Event()
    seen = []

    def emit(ev):
        seen.append(ev)
        if ev.get("type") == "verify_progress" and ev["bytes"] > 0:
            skip.set()
    spec = make_spec(img, tmp_path, "E01")
    spec["perf"]["workers"] = 1
    r = Job(spec, emit, verify_cancel=skip).run()
    assert r["status"] == "COMPLETE" and r["verification"] == {"status": "SKIPPED"}
    acq = [e for e in seen if e["type"] == "acquired"]
    assert len(acq) == 1 and acq[0]["final"] and acq[0]["verify"] and acq[0]["files"] == r["output_files"]
    types = [e["type"] for e in seen]
    assert types.index("acquired") < types.index("verify_progress") < types.index("verify_skipped")
    txt = [f for f in r["log_files"] if f.endswith(".log.txt")][0]
    body = open(txt, encoding="utf-8-sig").read()
    assert "検証結果" not in body and "INCOMPLETE" not in body and "NOT_VERIFIED" not in body


def test_engine_skip_verify_line(image_file, tmp_path):
    img = image_file(512 << 20)
    spec = make_spec(img, tmp_path, "E01")
    spec["perf"]["workers"] = 1
    p = _engine(spec)
    res, sent = None, False
    for line in p.stdout:
        ev = json.loads(line)
        if ev["type"] == "verify_progress" and not sent:
            p.stdin.write(b"skip_verify\n")
            p.stdin.flush()
            sent = True
        if ev["type"] == "result":
            res = ev["result"]
            break
    p.stdin.close()
    p.wait(60)
    assert sent and res["status"] == "COMPLETE" and res["verification"]["status"] == "SKIPPED"


def test_acquisition_log_exists_before_verification_starts(image_file, tmp_path):
    img = image_file(8 << 20)
    snapshot = {}

    def emit(ev):
        if ev.get("type") == "stage" and ev["stage"] == "verify":
            snapshot["logs"] = os.listdir(tmp_path / "logs")
            txt = [f for f in snapshot["logs"] if f.endswith(".log.txt")][0]
            snapshot["text"] = open(tmp_path / "logs" / txt, encoding="utf-8-sig").read()
    r = Job(make_spec(img, tmp_path, "E01"), emit).run()
    assert r["verification"]["status"] == "PASS"
    assert "取得完了" in snapshot["text"] and img["md5"] in snapshot["text"]
    assert "検証結果" not in snapshot["text"] and "NOT_VERIFIED" not in snapshot["text"]


def _engine(spec):
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    p = subprocess.Popen([sys.executable, "-m", "simager.engine.main"], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
    p.stdin.write((json.dumps(spec) + "\n").encode("utf-8"))
    p.stdin.flush()
    return p


def test_engine_standalone_aff4_verify_with_worker_processes(image_file, tmp_path):
    """Regression: AFF4 verification spawns worker processes; they must not hang on the engine's stdin pipe."""
    img = image_file(16 << 20)
    r = Job(make_spec(img, tmp_path, "AFF4", compression="deflate", verify=False) if False else
            dict(make_spec(img, tmp_path, "AFF4"), verify=False), lambda e: None).run()
    spec = {"verify_only": True, "format": "AFF4", "files": r["output_files"], "expected": r["acquisition_hashes"],
            "expected_size": img["size"], "hashes": ["md5", "sha256"], "independent": True, "workers": 4,
            "log_dir": str(tmp_path / "vlogs"), "work_dir": str(tmp_path / "work")}
    p = _engine(spec)
    res = None
    for line in p.stdout:
        ev = json.loads(line)
        if ev["type"] == "verify_result":
            res = ev["result"]
    p.wait(60)
    assert res["verification"]["status"] == "PASS"
    assert "並列 4 プロセス" in res["verification"]["reader"]


def test_engine_cancel_line_stops_standalone_verify(tmp_path):
    # incompressible data so verification takes long enough to be interrupted
    path = tmp_path / "rnd.raw"
    with open(path, "wb") as f:
        for _ in range(48):
            f.write(os.urandom(8 << 20))
    import hashlib
    img = {"path": str(path), "size": 384 << 20}
    r = Job(dict(make_spec(img, tmp_path, "E01"), verify=False), lambda e: None).run()
    spec = {"verify_only": True, "format": "E01", "files": r["output_files"], "expected": r["acquisition_hashes"],
            "expected_size": img["size"], "hashes": ["md5", "sha256", "sha1"], "independent": True, "workers": 1,
            "log_dir": str(tmp_path / "vlogs"), "work_dir": str(tmp_path / "work")}
    p = _engine(spec)
    res, sent = None, False
    for line in p.stdout:
        ev = json.loads(line)
        if ev["type"] == "stage" and not sent:
            p.stdin.write(b"cancel\n")
            p.stdin.flush()
            sent = True
        if ev["type"] == "verify_result":
            res = ev["result"]
    p.wait(60)
    assert res["verification"]["status"] == "INCOMPLETE"
    assert any("中断" in m for m in res["verification"]["messages"])
