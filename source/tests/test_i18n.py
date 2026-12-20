"""Display / log language: Japanese is the source text itself; English must cover every tr() text."""
import json
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
JP = re.compile(r"[、-ヿ㐀-鿿！-｠]")


def test_catalog_covers_every_text():
    import i18n_check
    assert i18n_check.run() == []


def test_japanese_is_the_key_unchanged():
    from simager import i18n
    assert i18n.LANG == "ja"
    assert i18n.tr("取得完了") == "取得完了"
    assert i18n.tr("[読み取りエラー] {n} 件", n=3) == "[読み取りエラー] 3 件"


def test_language_choice(monkeypatch):
    from simager import i18n
    monkeypatch.setattr(i18n, "os_language", lambda: "en")
    assert i18n.resolve("auto") == "en"
    assert i18n.resolve("ja") == "ja"
    monkeypatch.setattr(i18n, "os_language", lambda: "ja")
    assert i18n.resolve("auto") == "ja"
    assert i18n.resolve("en") == "en"


def test_org_settings_language(tmp_path, monkeypatch):
    from simager import config
    monkeypatch.setattr(config, "app_root", lambda: str(tmp_path))
    (tmp_path / config.ORG_FILE).write_text(json.dumps({"language": "en"}), encoding="utf-8")
    org, problem = config.load_org_defaults()
    assert org == {"language": "en"} and not problem
    assert config.load_settings(str(tmp_path / "work"))["language"] == "en"
    (tmp_path / config.ORG_FILE).write_text(json.dumps({"language": "fr"}), encoding="utf-8")
    org, problem = config.load_org_defaults()
    assert org == {} and "language" in problem


def _run_en(code: str, *args) -> subprocess.CompletedProcess:
    env = dict(os.environ, SIMAGER_LANG="en", PYTHONPATH=os.path.join(ROOT, "src"), PYTHONIOENCODING="utf-8",
               QT_QPA_PLATFORM="offscreen")
    return subprocess.run([sys.executable, *([code] if code.endswith(".py") else ["-c", code]), *args], env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=600)


def test_english_screens_have_no_japanese():
    p = _run_en(os.path.join(ROOT, "tools", "i18n_screens.py"), "en")
    assert p.returncode == 0, p.stderr[-3000:]
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["leftover"] == []


def test_english_acquisition_log(image_file, tmp_path):
    img = image_file(4 << 20)
    code = f"""
import json, sys
from simager.engine.job import Job
spec = {{"source": {{"kind": "image", "mode": "image", "image_paths": [{img['path']!r}], "label": "test.raw"}},
        "output": {{"format": "E01", "dest_dir": {str(tmp_path / 'dest')!r}, "base_name": "EN01", "segment_size": 0,
                    "compression": "deflate", "level": 1}},
        "perf": {{"block_size": 1 << 20, "queue_depth": 4, "workers": 2, "buffer_mb": 32}},
        "hashes": ["md5", "sha1", "sha256"], "verify": True,
        "case": {{"case_number": "C-1", "evidence_number": "E-1", "examiner": "tester", "description": "d", "notes": ""}},
        "work_dir": {str(tmp_path / 'work')!r}, "log_dir": {str(tmp_path / 'logs')!r}}}
events = []
r = Job(spec, events.append).run()
print(json.dumps({{"status": r["status"], "files": r["log_files"], "language": r.get("language"),
                  "events": [e.get("message", "") for e in events if e.get("type") == "log"]}}))
"""
    p = _run_en(code)
    assert p.returncode == 0, p.stderr[-3000:]
    out = json.loads(p.stdout.strip().splitlines()[-1])
    assert out["status"] == "COMPLETE" and out["language"] == "en"
    txt = [f for f in out["files"] if f.endswith(".log.txt")][0]
    body = open(txt, encoding="utf-8-sig").read()
    assert "Acquisition Log" in body and "Case number: C-1" in body and "PASS (match)" in body
    for line in body.splitlines() + out["events"]:
        line = line.replace(ROOT, "<root>").replace(sys.executable, "<python>")
        assert not JP.search(line), line
    data = json.load(open(txt.replace(".log.txt", ".log.json"), encoding="utf-8"))
    assert data["language"] == "en"
