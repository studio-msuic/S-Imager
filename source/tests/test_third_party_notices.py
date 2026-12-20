"""配布フォルダに書き出すライセンス文の一式（tools/third_party_notices.py）。"""
import ast
import glob
import importlib.metadata as md
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import third_party_notices as tpn  # noqa: E402


def test_writes_license_texts_for_what_was_bundled(tmp_path):
    a = SimpleNamespace(pure=[("pyaff4.container", "", "PYMODULE"), ("cramjam", "", "PYMODULE"),
                              ("CryptoPlus.Cipher", "", "PYMODULE"), ("aes_keywrap", "", "PYMODULE")],
                        binaries=[("PySide6/Qt6Core.dll", "", "BINARY"), ("pytsk3.cp312-win_amd64.pyd", "", "EXTENSION"),
                                  ("pyewf.cp312-win_amd64.pyd", "", "EXTENSION"), ("shiboken6/shiboken6.abi3.dll", "", "BINARY")],
                        datas=[])
    dist = tmp_path / "S-Imager"
    (dist / "_internal" / "PySide6").mkdir(parents=True)
    (dist / "_internal" / "PySide6" / "avcodec-61.dll").write_bytes(b"")
    assert tpn.write(str(dist), a, "S-Imager") == []
    assert (dist / "LICENSE.txt").read_text(encoding="utf-8").lstrip().startswith("Apache License")
    lic = {p.name for p in (dist / "licenses").iterdir()}
    assert {"PySide6_Essentials-6.11.2", "shiboken6-6.11.2", "pytsk3-20260715", "libewf-python-20240506", "FFmpeg"} <= lic
    assert not any(n.lower().startswith("pyqt6") for n in lic)
    qt = dist / "licenses" / "PySide6_Essentials-6.11.2"
    assert sorted(p.name for p in qt.iterdir()) == ["GPL-3.0.txt", "LGPL-3.0.txt"]
    tsk = {p.name for p in (dist / "licenses" / "pytsk3-20260715").rglob("*") if p.is_file()}
    assert {"IBM-LICENSE", "cpl1.0.txt"} <= tsk
    assert "Copyright (c) 2008 Christophe Oosterlynck" in (dist / "licenses" / "pycryptoplus-0.0.1" / "LICENSE").read_text(encoding="utf-8")
    text = (dist / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8-sig")
    assert text.splitlines()[1] == "Copyright (c) 2026 msuic"
    assert "Copyright (c) 2026 msuic" in (dist / "NOTICE.txt").read_text(encoding="utf-8-sig")
    assert "Common Public License 1.0" in text and "sleuthkit-4.15.0" in text and "qt-everywhere-src-6.11.2" in text
    assert "* cramjam 2.12.1\n    License: MIT License" in text.replace("\r\n", "\n")
    assert "LicenseRef-Qt-Commercial" not in text
    flat = text.replace("\r\n", "\n")
    assert "* PySide6_Essentials 6.11.2\n    License: LGPL-3.0-only" in flat
    for owner in (tpn.QT_COPYRIGHT, tpn.FFMPEG_COPYRIGHT, tpn.LIBEWF_COPYRIGHT, "talloc: " + tpn.TALLOC_COPYRIGHT):
        assert f"    Copyright: {owner}\n" in flat, owner
    assert tpn.LIBEWF_COPYRIGHT in (dist / "licenses" / "libewf-python-20240506" / "COPYRIGHT").read_text(encoding="utf-8")


def test_the_copyright_holder_is_written_the_same_everywhere():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    line = tpn.copyright_line()
    assert line == "Copyright (c) 2026 msuic"
    readmes = ["README.md", "README.en.md"]
    abouts = [os.path.join("src", "simager", "gui", "about.py")]
    if HAS_ONEIMAGER:
        readmes.append(os.path.join("S-OneImager", "README.md"))
    if HAS_TRIAGE:
        readmes.append(os.path.join("S-Triage", "README.md"))
        abouts.append(os.path.join("S-Triage", "src", "striage", "gui", "about.py"))
    for readme in readmes:
        with open(os.path.join(root, readme), encoding="utf-8") as f:
            assert line in f.read().splitlines(), readme
    for about in abouts:
        with open(os.path.join(root, about), encoding="utf-8") as f:
            assert f'COPYRIGHT = "{line}"' in f.read().splitlines(), about


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ABOUTS = {"S-Imager": os.path.join("src", "simager", "gui", "about.py"),
          "S-One Imager": os.path.join("src", "simager", "gui", "about.py"),
          "S-Triage": os.path.join("S-Triage", "src", "striage", "gui", "about.py")}
DISTS = {"S-Imager": os.path.join("build", "dist", "S-Imager"),
         "S-One Imager": os.path.join("S-OneImager", "build", "dist", "S-OneImager"),
         "S-Triage": os.path.join("S-Triage", "build", "dist", "S-Triage")}
HAS_TRIAGE = os.path.isdir(os.path.join(ROOT, "S-Triage"))  # 公開しているソースには入れていない
HAS_ONEIMAGER = os.path.isdir(os.path.join(ROOT, "S-OneImager"))  # 公開ソースは S-OneImager のリポジトリ
if not HAS_TRIAGE:
    del ABOUTS["S-Triage"], DISTS["S-Triage"]
if not HAS_ONEIMAGER:
    del DISTS["S-One Imager"]


def lgpl_parts(about: str) -> tuple:
    with open(os.path.join(ROOT, about), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "LGPL_PARTS" for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(about)


def test_about_dialogs_show_the_same_lgpl_notices_as_the_notices_file():
    known = {tpn.QT_COPYRIGHT, tpn.FFMPEG_COPYRIGHT, tpn.LIBEWF_COPYRIGHT, tpn.TALLOC_COPYRIGHT}
    for app, about in ABOUTS.items():
        owners = {o for _, o in lgpl_parts(about)}
        assert owners <= known and tpn.QT_COPYRIGHT in owners and tpn.TALLOC_COPYRIGHT in owners, app


def test_notices_match_the_bundled_files():
    import win32api
    qt = os.path.dirname(md.distribution("PySide6_Essentials").locate_file("PySide6/Qt6Core.dll"))

    def legal(path):
        lang, cp = win32api.GetFileVersionInfo(path, "\\VarFileInfo\\Translation")[0]
        return win32api.GetFileVersionInfo(path, "\\StringFileInfo\\%04x%04x\\LegalCopyright" % (lang, cp))
    assert legal(os.path.join(qt, "Qt6Core.dll")) == tpn.QT_COPYRIGHT
    av = glob.glob(os.path.join(qt, "avcodec-*.dll"))
    assert av and legal(av[0]) == tpn.FFMPEG_COPYRIGHT
    assert tpn.LIBEWF_COPYRIGHT.endswith(", " + md.distribution("libewf-python").metadata["Author"])


@pytest.mark.parametrize("app", sorted(DISTS))
def test_built_notices_lgpl_entries_are_all_in_the_about_dialog(app):
    path = os.path.join(ROOT, DISTS[app], "THIRD_PARTY_NOTICES.txt")
    if not os.path.isfile(path):
        pytest.skip("not built")
    with open(path, encoding="utf-8-sig") as f:
        entries = f.read().replace("\r\n", "\n").split("\n* ")[1:]
    owners = {o for _, o in lgpl_parts(ABOUTS[app])}
    lgpl = [e for e in entries if "LGPL" in e.split("\n")[1]]
    assert lgpl
    for e in lgpl:
        line = next((x for x in e.split("\n") if x.startswith("    Copyright: ")), "")
        assert line and line[len("    Copyright: "):].removeprefix("talloc: ") in owners, (app, e.split("\n")[0])
