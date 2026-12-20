"""tools/release_check.py: code comparison ignores line numbers but not code changes."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import release_check as rc  # noqa: E402


def fp(src):
    return rc.fingerprint(compile(src, "x.py", "exec"))


def test_same_code_on_other_lines_matches():
    assert fp("def f(a):\n    return a + 1\n") == fp("\n\n# comment\ndef f(a):\n    return a + 1\n")


def test_changed_code_differs():
    base = "def f(a):\n    return a + 1\n"
    assert fp(base) != fp("def f(a):\n    return a + 2\n")
    assert fp(base) != fp("def f(b):\n    return b + 1\n")
    assert fp(base) != fp("def g(a):\n    return a + 1\n")
    assert fp("x = '日本語'\n") != fp("x = '日本'\n")


def test_frozenset_constant_order_does_not_matter():
    assert fp("def f(x):\n    return x in {'a', 'b', 'c'}\n") == fp("def f(x):\n    return x in {'c', 'a', 'b'}\n")


def test_every_source_module_is_found_and_used_ones_are_detected():
    mods = rc.source_modules()
    assert "simager" in mods and "simager.engine.formats.base" in mods and "simager.acqlog.csvsafe" in mods
    used = rc.imported_modules(mods)
    assert "simager.engine.formats.base" in used and "simager.acqlog.csvsafe" in used

