"""tools/release_privacy.py: personal traces in a distribution folder are counted, common words are not."""
import os
import sys
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import release_privacy as rp  # noqa: E402

DLL_TEXT = b"user32.dll GetUserNameW test owner admin info guest"


def run(tmp_path, monkeypatch, user="Builder", terms=""):
    monkeypatch.setenv("USERNAME", user)
    monkeypatch.setenv("RELEASE_PRIVATE_TERMS", terms)
    return rp.privacy_problems(str(tmp_path))


def test_clean_folder_has_no_findings(tmp_path, monkeypatch):
    (tmp_path / "a.dll").write_bytes(DLL_TEXT)
    assert run(tmp_path, monkeypatch) == []


def test_common_user_names_are_not_reported(tmp_path, monkeypatch):
    (tmp_path / "a.dll").write_bytes(DLL_TEXT)
    (tmp_path / "test").mkdir()
    (tmp_path / "test" / "user_guide.txt").write_bytes(b"user")
    for name in ("user", "User", "test", "owner", "admin", "info", "guest"):
        assert run(tmp_path, monkeypatch, user=name) == [], name


def test_the_user_profile_path_is_reported_in_each_encoding(tmp_path, monkeypatch):
    (tmp_path / "a.pyz").write_bytes(b"x C:\\Users\\Builder\\proj\\m.py x")
    (tmp_path / "b.dll").write_bytes("c:/users/builder/x".encode("utf-16-le"))
    (tmp_path / "c.txt").write_bytes("C:\\Users\\Builder_x1\\".encode("utf-16-be"))
    assert run(tmp_path, monkeypatch) == ["Privacy check: private term (3)"]


def test_private_terms_are_found_anywhere_and_not_printed(tmp_path, monkeypatch):
    (tmp_path / "a.dll").write_bytes(b"built on DESKTOP-K7Q2 by builder")
    (tmp_path / "studio-x.txt").write_bytes(b"")
    problems = run(tmp_path, monkeypatch, terms="desktop-k7q2; studio-x")
    assert problems == ["Privacy check: private term (2)"]
    assert "k7q2" not in " ".join(problems).lower()


def test_onedrive_paths_and_loose_caches_are_reported(tmp_path, monkeypatch):
    (tmp_path / "a.txt").write_bytes(b"D:\\OneDrive\\docs")
    (tmp_path / "b.txt").write_bytes("x\\OneDrive\\y".encode("utf-16-le"))
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "m.cpython-312.pyc").write_bytes(b"")
    assert run(tmp_path, monkeypatch) == ["Privacy check: OneDrive path (2)",
                                         "Privacy check: loose Python cache (2)"]


def test_office_author_and_local_links_are_reported(tmp_path, monkeypatch):
    core = (b'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"'
            b' xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator>someone</dc:creator></cp:coreProperties>')
    with zipfile.ZipFile(tmp_path / "doc.docx", "w") as z:
        z.writestr("docProps/core.xml", core)
        z.writestr("word/_rels/document.xml.rels", b'<Relationships Target="file:///C:/x.png"/>')
    assert run(tmp_path, monkeypatch) == ["Privacy check: Office author (1)",
                                         "Privacy check: Office local link (1)"]


def test_a_broken_office_file_is_reported_not_raised(tmp_path, monkeypatch):
    (tmp_path / "bad.xlsx").write_bytes(b"PK\x03\x04 not a zip")
    assert run(tmp_path, monkeypatch) == ["Privacy check: unreadable file (1)"]
