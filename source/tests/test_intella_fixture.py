import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from intella_fixture import create_fixture  # noqa: E402
from test_logical import run_job  # noqa: E402


def test_fixture_acquires_with_identical_hashes(tmp_path):
    out = tmp_path / "fx"
    exp = create_fixture(str(out), small_files=50, large_mib=2)
    assert exp["summary"]["ads"] == 1 and exp["summary"]["longest_absolute_path"] > 300
    assert json.loads((out / "expected.json").read_bytes())["summary"]["files"] == exp["summary"]["files"]
    assert (out / "expected.csv").read_bytes().startswith(b"\xef\xbb\xbf")
    r, _ = run_job(out / "fixture", tmp_path)
    assert r["status"] == "COMPLETE", (r["messages"], r.get("failures"))
    assert r["verification"]["status"] == "PASS", r["verification"]
    assert all(x["status"] == "PASS" for x in r["verification"]["readers"])
    man = json.loads((tmp_path / "dest" / "LOG01.manifest.json").read_bytes())
    ents = {e["original_path"]: e for e in man["entries"]}
    for e in exp["entries"]:
        m = ents[e["absolute_path"]]
        assert m["size"] == e["size"], e["relative_path"]
        assert m["hashes"]["md5"] == e["md5"] and m["hashes"]["sha256"] == e["sha256"], e["relative_path"]


def test_refuses_non_empty_folder(tmp_path):
    (tmp_path / "x.txt").write_bytes(b"1")
    with pytest.raises(FileExistsError):
        create_fixture(str(tmp_path))
