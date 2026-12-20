"""CSV formula guard, rollback of a part-way rename to the final names, and the
same-file check of committed images around verification."""
import csv
import json
import os

import pytest

from simager.acqlog import csvsafe
from simager.engine.formats import base
from simager.engine.job import Job
from simager.logical import manifest

from test_job_end_to_end import make_spec


@pytest.mark.parametrize("v", ["=1+1", "+81", "-2", "@SUM(A1)", "\tx", "\rx", "=HYPERLINK(\"http://x\")"])
def test_formula_like_cells_are_quoted(v):
    assert csvsafe.cell(v) == "'" + v


@pytest.mark.parametrize("v,out", [("C:\\証拠\\a.txt", "C:\\証拠\\a.txt"), (123, "123"), (None, ""), ("", ""),
                                   ("0x00000020 ARCHIVE", "0x00000020 ARCHIVE")])
def test_normal_cells_are_unchanged(v, out):
    assert csvsafe.cell(v) == out


def test_manifest_csv_quotes_formula_names_and_json_keeps_original(tmp_path):
    name = "=HYPERLINK(\"http://example.invalid\",\"x\").txt"
    entry = {"original_path": "D:\\証拠 フォルダー\\" + name, "stored_path": name, "type": "file", "size": 1,
             "hashes": {"sha256": "ab"}, "status": "OK", "owner": "+owner", "ads": [{"name": "@s", "size": 2}]}
    j, c = tmp_path / "m.json", tmp_path / "m.csv"
    manifest.write([entry], str(j), str(c), {"app": "t"})
    rows = list(csv.reader(c.open(encoding="utf-8-sig", newline="")))
    cols = [k for k, _ in manifest.CSV_COLUMNS]
    row = dict(zip(cols, rows[1]))
    assert row["stored_path"] == "'" + name
    assert row["owner"] == "'+owner"
    assert row["ads"] == "'@s(2)"
    assert row["original_path"] == entry["original_path"]
    assert json.loads(j.read_text(encoding="utf-8"))["entries"][0]["stored_path"] == name


def _outputs(tmp_path, n=3):
    o = base.OutputSet()
    for i in range(n):
        f = o.create(str(tmp_path / f"img.E0{i + 1}"))
        f.write(b"x" * (i + 1))
    return o


def _failing_rename(monkeypatch, fail_on_call, also_fail=lambda src, dst: False):
    real = os.rename
    calls = [0]

    def fake(src, dst):
        calls[0] += 1
        if calls[0] == fail_on_call or also_fail(src, dst):
            raise PermissionError(13, "denied", src)
        return real(src, dst)
    monkeypatch.setattr(base.os, "rename", fake)


def test_commit_failure_puts_renamed_files_back(tmp_path, monkeypatch):
    o = _outputs(tmp_path)
    _failing_rename(monkeypatch, 3)
    with pytest.raises(base.CommitError) as ei:
        o.commit()
    assert ei.value.unconfirmed == []
    assert sorted(os.listdir(tmp_path)) == ["img.E01.partial", "img.E02.partial", "img.E03.partial"]
    assert o.identities == {}


def test_commit_failure_reports_files_left_under_final_name(tmp_path, monkeypatch):
    o = _outputs(tmp_path)
    _failing_rename(monkeypatch, 3, also_fail=lambda src, dst: src.endswith("img.E02") and dst.endswith(".partial"))
    with pytest.raises(base.CommitError) as ei:
        o.commit()
    assert ei.value.unconfirmed == [str(tmp_path / "img.E02")]
    assert str(tmp_path / "img.E02") in str(ei.value)
    assert sorted(os.listdir(tmp_path)) == ["img.E01.partial", "img.E02", "img.E03.partial"]


def test_commit_checks_all_final_names_before_renaming(tmp_path):
    o = _outputs(tmp_path)
    (tmp_path / "img.E03").write_bytes(b"other")
    with pytest.raises(FileExistsError):
        o.commit()
    assert sorted(os.listdir(tmp_path)) == ["img.E01.partial", "img.E02.partial", "img.E03", "img.E03.partial"]


def test_changed_since_commit(tmp_path):
    o = _outputs(tmp_path, 2)
    files = o.commit()
    assert o.changed_since_commit() == []
    data = open(files[0], "rb").read()
    os.remove(files[0])
    open(files[0], "wb").write(data)
    with open(files[1], "ab") as f:
        f.write(b"y")
    bad = o.changed_since_commit()
    assert len(bad) == 2 and files[0] in bad[0] and files[1] in bad[1]


def test_job_commit_failure_is_failed_and_not_verified(image_file, tmp_path, monkeypatch):
    img = image_file(12 << 20)
    spec = make_spec(img, tmp_path, "RAW", segment_size=4 << 20)
    _failing_rename(monkeypatch, 2)
    r = Job(spec, lambda e: None).run()
    assert r["status"] == "FAILED"
    assert r["verification"]["status"] == "INCOMPLETE"
    assert all(f.endswith(".partial") and os.path.exists(f) for f in r["output_files"])
    assert len(r["output_files"]) == 3
    assert r["unconfirmed_output_files"] == []
    assert not any(n.endswith(".001") or n.endswith(".raw") for n in os.listdir(tmp_path / "dest"))


def test_job_image_replaced_during_verification_fails(image_file, tmp_path, monkeypatch):
    from simager.verification import verify as vmod
    img = image_file(12 << 20)
    real = vmod.verify

    def swap_then_verify(fmt, files, *a, **k):
        res = real(fmt, files, *a, **k)
        data = open(files[0], "rb").read()
        os.remove(files[0])
        open(files[0], "wb").write(data)
        return res
    monkeypatch.setattr(vmod, "verify", swap_then_verify)
    r = Job(make_spec(img, tmp_path, "RAW"), lambda e: None).run()
    assert r["status"] == "COMPLETE"
    v = r["verification"]
    assert v["status"] == "FAIL"
    assert any("同じファイルではありません" in m for m in v["messages"])
