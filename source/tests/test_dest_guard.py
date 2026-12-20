"""2026-12-19: a destination drive swapped under the same folder never receives a new file or folder, and the
per-file (container) hash can be switched off or fail without changing the verification result."""
import os

import pytest

from simager.acqlog import report
from simager.engine import dest_guard as dg
from simager.engine.formats.base import OutputSet
from simager.engine.job import Job
from simager.verification import verify as vmod

from test_job_end_to_end import make_spec


def test_volume_id_of_a_folder_that_does_not_exist_yet(tmp_path):
    vid = dg.volume_id(str(tmp_path / "a" / "b"))
    assert vid and vid.get("serial") and dg.same_volume(vid, dg.volume_id(str(tmp_path)))
    assert not dg.same_volume(dict(vid, serial="00000000"), vid)
    assert not dg.same_volume({}, vid) and not dg.same_volume(vid, None)


def test_guard_refuses_another_drive_and_ignores_paths_it_does_not_hold(tmp_path):
    here = dg.volume_id(str(tmp_path))
    g = dg.DestGuard({dg._key(str(tmp_path / "dest")): dict(here, serial="00000000")})
    with pytest.raises(OSError, match="同じドライブであることを確かめられない"):
        g.check(str(tmp_path / "dest" / "x.E01"))
    g.check(str(tmp_path / "other" / "x.E01"))
    dg.DestGuard({dg._key(str(tmp_path / "dest")): here}).check(str(tmp_path / "dest" / "sub" / "x.E01"))
    dg.DestGuard({dg._key(str(tmp_path / "dest")): None}).check(str(tmp_path / "dest" / "x.E01"))


def test_output_set_creates_nothing_when_the_guard_refuses(tmp_path):
    out = OutputSet()

    def refuse(path):
        raise OSError("別のドライブ")
    out.guard = refuse
    with pytest.raises(OSError, match="別のドライブ"):
        out.create(str(tmp_path / "dest" / "a.E01"))
    assert not (tmp_path / "dest").exists() and out.files == []


def test_handed_over_volume_is_used_for_sub_folders(tmp_path):
    here = dg.volume_id(str(tmp_path))
    spec = {"output": {"dest_dir": str(tmp_path / "usb" / "case")}, "log_dir": str(tmp_path / "usb" / "case" / "logs"),
            "dest_volumes": {str(tmp_path / "usb"): dict(here, serial="12345678")}}
    g = dg.DestGuard.for_spec(spec)
    assert all(v["serial"] == "12345678" for v in g.expected.values()) and len(g.expected) == 2


def test_job_on_a_swapped_drive_writes_no_image_and_no_log(image_file, tmp_path):
    img = image_file(4 << 20)
    spec = make_spec(img, tmp_path, "E01")
    here = dg.volume_id(str(tmp_path))
    spec["dest_volumes"] = {str(tmp_path / "dest"): dict(here, serial="00000000"),
                            str(tmp_path / "logs"): dict(here, serial="00000000")}
    events = []
    r = Job(spec, events.append).run()
    assert r["status"] != "COMPLETE"
    assert not (tmp_path / "dest").exists() and not (tmp_path / "logs").exists()
    assert any("同じドライブであることを確かめられない" in m for m in r["messages"])
    assert any(m.startswith("ログ書き込み失敗") and "同じドライブ" in m for m in r["messages"])


def test_job_on_the_same_drive_is_unchanged(image_file, tmp_path):
    img = image_file(4 << 20)
    spec = make_spec(img, tmp_path, "E01")
    spec["dest_volumes"] = {str(tmp_path): dg.volume_id(str(tmp_path))}
    r = Job(spec, lambda e: None).run()
    assert r["status"] == "COMPLETE" and r["verification"]["status"] == "PASS" and r["log_files"]


def test_container_hash_switched_off(image_file, tmp_path):
    img = image_file(4 << 20)
    spec = make_spec(img, tmp_path, "E01")
    spec["verify_container_hashes"] = False
    r = Job(spec, lambda e: None).run()
    v = r["verification"]
    assert v["status"] == "PASS" and not v["container_hashes"] and "container_error" not in v
    body = open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert "コンテナ SHA256" not in body and "コンテナ（ファイルごと）" not in body
    assert report.container_problems(r) == []


def test_container_hash_failure_keeps_pass_and_is_reported(image_file, tmp_path, monkeypatch):
    img = image_file(4 << 20)
    spec = make_spec(img, tmp_path, "E01")

    def broken(files, progress=None, cancel=None):
        raise OSError("ファイルを開けません")
    monkeypatch.setattr(vmod, "container_hashes", broken)
    r = Job(spec, lambda e: None).run()
    v = r["verification"]
    assert v["status"] == "PASS" and "ファイルを開けません" in v["container_error"]
    probs = report.container_problems(r)
    assert len(probs) == 1 and "ファイルを開けません" in probs[0]
    body = open([f for f in r["log_files"] if f.endswith(".log.txt")][0], encoding="utf-8-sig").read()
    assert "コンテナ（ファイルごと）のハッシュを計算できませんでした" in body
    assert report.VERIFY_JA["PASS"] in body


def test_verify_without_container_on_an_existing_image(image_file, tmp_path):
    img = image_file(4 << 20)
    r = Job(make_spec(img, tmp_path, "E01"), lambda e: None).run()
    files = list(r["output_files"])
    args = ("E01", files, r["acquisition_hashes"], r["source_size"])
    v = vmod.verify(*args, hash_names=("md5", "sha256"), container=False)
    assert v["status"] == "PASS" and not v["container_hashes"]
    v = vmod.verify(*args, hash_names=("md5", "sha256"))
    assert v["status"] == "PASS" and v["container_hashes"]
    assert os.path.basename(files[0]) in str(v["container_hashes"])


# ---------------------------------------------------------------- 2026-12-19: a drive letter made with SUBST
@pytest.fixture
def subst_drive(tmp_path):
    import string
    import subprocess
    free = [c for c in reversed(string.ascii_uppercase[3:]) if not os.path.exists(f"{c}:\\")]
    if not free:
        pytest.skip("空いているドライブ文字がありません")
    letter = free[0] + ":"
    r = subprocess.run(["subst", letter, str(tmp_path)], capture_output=True)
    if r.returncode or not os.path.isdir(letter + "\\"):
        pytest.skip("subst を使えません")
    try:
        yield letter
    finally:
        subprocess.run(["subst", letter, "/d"], capture_output=True)


def test_a_subst_drive_is_identified_as_the_volume_behind_it(tmp_path, subst_drive):
    (tmp_path / "out").mkdir()
    real = dg.volume_id(str(tmp_path / "out"))
    via = dg.volume_id(subst_drive + "\\out\\new")
    assert via and via.get("guid") and via.get("serial")
    assert via["guid"] == real["guid"] and dg.same_volume(real, via) and dg.same_volume(via, real)
    g = dg.DestGuard.for_spec({"output": {"format": "RAW", "dest_dir": subst_drive + "\\out"}})
    assert g.expected[dg._key(subst_drive + "\\out")] == via
    g.check(os.path.join(subst_drive + "\\out", "a.raw"))
