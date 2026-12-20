"""Point 5: the build uses the pinned dependency set and never hides a failed collection."""
import importlib.metadata
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_deps as bd  # noqa: E402


def ok_collect(name):
    return [(f"{name}.dat", "x")], [], [name]


def present(name):
    return object()


def test_required_missing_stops_build():
    with pytest.raises(bd.BuildDependencyError) as e:
        bd.collect(ok_collect, find_spec=lambda n: None if n == "pyaff4" else object(), log=lambda m: None)
    assert "pyaff4" in str(e.value) and "AFF4" in str(e.value)


def test_required_collect_failure_names_package_and_cause():
    def broken(name):
        if name == "pyewf":
            raise OSError("模擬: DLL を読めません")
        return ok_collect(name)
    with pytest.raises(bd.BuildDependencyError) as e:
        bd.collect(broken, find_spec=present, log=lambda m: None)
    msg = str(e.value)
    assert "pyewf" in msg and "OSError" in msg and "DLL を読めません" in msg


def test_every_required_failure_is_listed_at_once():
    with pytest.raises(bd.BuildDependencyError) as e:
        bd.collect(ok_collect, find_spec=lambda n: None if n in ("lz4", "pytsk3", "pythoncom") else object(),
                   log=lambda m: None)
    assert all(n in str(e.value) for n in ("lz4", "pytsk3", "pythoncom"))


def test_optional_missing_is_reported_not_fatal():
    logs = []
    datas, _b, hidden = bd.collect(ok_collect, find_spec=lambda n: None if n == "hexdump" else object(), log=logs.append)
    assert any("hexdump" in m and "影響" in m for m in logs)
    assert "hexdump" not in hidden and "pyaff4" in hidden


def test_optional_collect_failure_is_reported_not_fatal():
    logs = []

    def broken(name):
        if name == "html5lib":
            raise RuntimeError("模擬")
        return ok_collect(name)
    bd.collect(broken, find_spec=present, log=logs.append)
    assert any("html5lib" in m and "RuntimeError" in m for m in logs)


def test_lock_mismatch_stops_build(tmp_path, monkeypatch):
    lock = tmp_path / "lock.txt"
    lock.write_text("# c\npyaff4==0.34\nlz4==9.9.9\nnot-installed-pkg==1.0\n", encoding="utf-8")
    monkeypatch.delenv("SIMAGER_ALLOW_UNPINNED", raising=False)
    with pytest.raises(bd.BuildDependencyError) as e:
        bd.check_lock(str(lock), log=lambda m: None)
    assert "lz4" in str(e.value) and "not-installed-pkg" in str(e.value) and "pyaff4" not in str(e.value)
    logs = []
    monkeypatch.setenv("SIMAGER_ALLOW_UNPINNED", "1")
    bd.check_lock(str(lock), log=logs.append)
    assert logs and "警告" in logs[0]


def test_lock_file_matches_this_environment():
    """The tests themselves run on the pinned set (so a test record identifies its dependencies)."""
    assert bd.lock_mismatches(bd.read_lock()) == []


def test_required_list_covers_third_party_imports_of_the_app():
    pins = {bd._norm(n) for n in bd.read_lock()}
    for dist in ("pyaff4", "libewf-python", "lz4", "cramjam", "python-snappy", "pytsk3", "pywin32", "PySide6-Essentials", "PySide6-Addons", "shiboken6", "psutil"):
        assert bd._norm(dist) in pins, dist
    names = {n for n, _ in bd.REQUIRED_PACKAGES}
    assert {"pyaff4", "pyewf", "lz4", "cramjam", "pytsk3", "Crypto", "CryptoPlus", "nacl", "passlib"} <= names


def test_spec_uses_the_checks_and_swallows_nothing():
    spec = open(os.path.join(ROOT, "s_imager.spec"), encoding="utf-8").read()
    assert "build_deps.check_lock()" in spec and "build_deps.collect(collect_all)" in spec
    assert "except Exception" not in spec


def test_versions_are_read_with_importlib_metadata():
    assert bd.lock_mismatches({"pytest": importlib.metadata.version("pytest")}) == []


def test_binaries_from_other_programs_on_the_path(tmp_path):
    venv, other = str(tmp_path / "venv"), str(tmp_path / "Other App" / "bin")
    logs = []
    toc = [("PySide6/Qt6Core.dll", os.path.join(venv, "Lib", "Qt6Core.dll"), "BINARY"),
           ("libcrypto-3-x64.dll", os.path.join(other, "libcrypto-3-x64.dll"), "BINARY"),
           ("libssl-3-x64.dll", os.path.join(other, "libssl-3-x64.dll"), "BINARY"),
           ("ucrtbase.dll", os.path.join(other, "ucrtbase.dll"), "BINARY"),
           ("api-ms-win-crt-heap-l1-1-0.dll", os.path.join(other, "api-ms-win-crt-heap-l1-1-0.dll"), "BINARY")]
    kept = bd.filter_binaries(toc, [venv, None], log=logs.append)
    assert [e[0] for e in kept] == ["PySide6/Qt6Core.dll", "ucrtbase.dll", "api-ms-win-crt-heap-l1-1-0.dll"]
    assert len(logs) == 2 and all("同梱しません" in m for m in logs)
    with pytest.raises(bd.BuildDependencyError) as e:
        bd.filter_binaries(toc + [("zlib1.dll", os.path.join(other, "zlib1.dll"), "BINARY")], [venv], log=logs.append)
    assert "zlib1.dll" in str(e.value) and "Other App" in str(e.value)
    with pytest.raises(bd.BuildDependencyError):               # a folder that only starts with the trusted name
        bd.filter_binaries([("x.dll", venv + "2" + os.sep + "x.dll", "BINARY")], [venv], log=logs.append)


def test_the_gpl_virtual_keyboard_and_the_qt_libraries_only_it_needs_are_left_out(tmp_path):
    venv = str(tmp_path / "venv")
    links = {"QtCore.pyd": {"qt6core.dll"}, "QtGui.pyd": {"qt6gui.dll", "qt6core.dll"}, "Qt6Gui.dll": {"qt6core.dll"},
             "qpdf.dll": {"qt6pdf.dll", "qt6gui.dll"}, "Qt6Pdf.dll": {"qt6core.dll"},
             "qtvirtualkeyboardplugin.dll": {"qt6virtualkeyboard.dll", "qt6gui.dll"},
             "Qt6VirtualKeyboard.dll": {"qt6quick.dll", "qt6qml.dll"}, "Qt6Quick.dll": {"qt6qml.dll", "qt6opengl.dll"},
             "Qt6Qml.dll": {"qt6core.dll"}, "Qt6OpenGL.dll": {"qt6gui.dll"}}
    dests = ["PySide6/QtCore.pyd", "PySide6/QtGui.pyd", "PySide6/Qt6Core.dll", "PySide6/Qt6Gui.dll", "PySide6/Qt6Pdf.dll",
             "PySide6/plugins/imageformats/qpdf.dll", "PySide6/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll",
             "PySide6/Qt6VirtualKeyboard.dll", "PySide6/Qt6Quick.dll", "PySide6/Qt6Qml.dll", "PySide6/Qt6OpenGL.dll"]
    toc = [(d, os.path.join(venv, *d.split("/")), "BINARY") for d in dests]
    imports = lambda src: links.get(os.path.basename(src), set())
    logs = []
    kept = bd.prune_qt(bd.filter_binaries(toc, [venv], log=logs.append), imports, log=logs.append)
    assert [e[0] for e in kept] == dests[:6]
    assert sum("同梱しません" in m for m in logs) == 5
    with pytest.raises(bd.BuildDependencyError) as e:
        bd.prune_qt(toc + [("PySide6/QtVirtualKeyboard.pyd", "x.pyd", "BINARY")],
                    lambda s: {"qt6virtualkeyboard.dll"} if s == "x.pyd" else imports(s), log=logs.append)
    assert "GPL v3" in str(e.value) and "Qt6VirtualKeyboard.dll" in str(e.value)


def test_gpl_only_qt_modules_are_recognised_by_name():
    for p in ("PySide6\\Qt6VirtualKeyboard.dll", "PySide6/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll",
              "PySide6/Qt6Charts.dll", "PySide6/QtGraphs.pyd", "PySide6/Qt6Quick3DPhysics.dll", "PySide6/Qt6QmlCompiler.dll"):
        assert bd.gpl_only_qt(p), p
    for p in ("PySide6/Qt6Quick.dll", "PySide6/Qt6Qml.dll", "PySide6/Qt6Multimedia.dll", "PySide6/Qt6TextToSpeech.dll",
              "PySide6/Qt6Pdf.dll", "PySide6/Qt6Svg.dll", "PySide6/plugins/imageformats/qsvg.dll", "virtualkeyboard.txt"):
        assert not bd.gpl_only_qt(p), p


def test_the_real_pe_imports_are_read():
    qt = os.path.join(os.path.dirname(__import__("PySide6").__file__), "Qt6Gui.dll")
    assert "qt6core.dll" in bd.pe_imports(qt)


def test_gpl_only_qt_files_in_a_distribution_are_listed(tmp_path):
    qt = tmp_path / "S-Imager" / "_internal" / "PySide6"
    (qt / "plugins" / "platforminputcontexts").mkdir(parents=True)
    for f in ("Qt6VirtualKeyboard.dll", "Qt6Core.dll", "plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll"):
        (qt / f).write_bytes(b"MZ")
    assert bd.gpl_qt_files(str(tmp_path / "S-Imager")) == [
        os.path.join("PySide6", "Qt6VirtualKeyboard.dll"),
        os.path.join("PySide6", "plugins", "platforminputcontexts", "qtvirtualkeyboardplugin.dll")]
    assert bd.gpl_qt_files(str(tmp_path / "none")) == []
