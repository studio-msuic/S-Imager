"""Check the English catalog against the source.

    .venv\\Scripts\\python tools\\i18n_check.py [file-or-folder ...]

Reports, for the given files (default: all of src/simager and S-OneImager/src/soneimager; S-One Imager's own
English (soneimager/en.py) is checked together with the catalog it falls back to):
  LEAK      Japanese text that is not the literal first argument of tr()
            (a line containing "i18n-keep" is exempt: text that must stay Japanese,
            e.g. text matched against Japanese Windows output)
  FSTRING   tr() called with an f-string / non-literal (the key can never match)
  MISSING   tr() key that has no English entry
  FIELDS    English entry whose {placeholders} differ from the key's
  JAPANESE  English entry that still contains Japanese
  CONFLICT  same key with different English in two catalog parts
"""
from __future__ import annotations

import ast
import os
import re
import string
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
PKG = os.path.join(SRC, "simager")
ONE_SRC = os.path.join(ROOT, "S-OneImager", "src")
ONE = os.path.join(ONE_SRC, "soneimager")
ONE_SKIP = {"en.py", "i18n.py"}
JP = re.compile(r"[、-ヿ㐀-鿿！-｠]")


def fields(s: str) -> set[str]:
    try:
        return {f for _, f, _, _ in string.Formatter().parse(s) if f is not None}
    except ValueError:
        return {"<bad format>"}


def _files(targets):
    for t in targets:
        if os.path.isdir(t):
            for d, _, fs in os.walk(t):
                if os.sep + "catalog" in d or "__pycache__" in d:
                    continue
                for f in fs:
                    if f.endswith(".py"):
                        yield os.path.join(d, f)
        else:
            yield t


def scan_file(path: str):
    """(tr calls [(key, kwnames, line, formatted)], problems [(kind, line, text)])."""
    src = open(path, encoding="utf-8").read()
    lines = src.splitlines()
    tree = ast.parse(src)
    docs, keys = set(), set()
    calls, problems = [], []
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body \
                and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant):
            docs.add(id(n.body[0].value))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "tr":
            a = n.args[0] if n.args else None
            if isinstance(a, ast.Constant) and isinstance(a.value, str):
                keys.add(id(a))
                calls.append((a.value, {k.arg for k in n.keywords if k.arg}, n.lineno,
                              bool(n.keywords)))
            else:
                problems.append(("FSTRING", n.lineno, ast.get_source_segment(src, n) or ""))
                if a is not None:
                    for c in ast.walk(a):
                        keys.add(id(c))
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and JP.search(n.value) \
                and id(n) not in docs and id(n) not in keys:
            span = lines[n.lineno - 1:(n.end_lineno or n.lineno)]
            if not any("i18n-keep" in s for s in span):
                problems.append(("LEAK", n.lineno, n.value))
    return calls, problems


def run(targets=None, check_catalog=True) -> list[str]:
    sys.path.insert(0, SRC)
    from simager.i18n.catalog import parts
    cat_parts = parts()
    merged: dict[str, str] = {}
    out = []
    owner: dict[str, str] = {}
    for name, en in cat_parts:
        for k, v in en.items():
            if k in merged and merged[k] != v:
                out.append(f"CONFLICT catalog/{owner[k]}.py vs {name}.py: {k!r}: {merged[k]!r} / {v!r}")
            merged.setdefault(k, v)
            owner.setdefault(k, name)
            if JP.search(v):
                out.append(f"JAPANESE catalog/{name}.py: {k!r} -> {v!r}")
            if fields(k) != fields(v):
                out.append(f"FIELDS   catalog/{name}.py: {k!r} -> {v!r}")
    one_known = None
    if os.path.isdir(ONE):
        sys.path.insert(0, ONE_SRC)
        from soneimager.en import EN
        for k, v in EN.items():
            if JP.search(v):
                out.append(f"JAPANESE S-OneImager/src/soneimager/en.py: {k!r} -> {v!r}")
            if fields(k) != fields(v):
                out.append(f"FIELDS   S-OneImager/src/soneimager/en.py: {k!r} -> {v!r}")
        one_known = dict(merged, **EN)
    default = [PKG] + ([ONE] if one_known is not None else [])
    for f in _files(targets or default):
        one = one_known is not None and os.path.normcase(os.path.abspath(f)).startswith(os.path.normcase(ONE) + os.sep)
        if (one and os.path.basename(f) in ONE_SKIP) or (not one and os.sep + "i18n" + os.sep in f):
            continue
        known = one_known if one else merged
        rel = os.path.relpath(f, ROOT)
        calls, problems = scan_file(f)
        for kind, line, text in problems:
            out.append(f"{kind:<8} {rel}:{line}: {text!r}")
        if check_catalog:
            for key, kws, line, formatted in calls:
                if key not in known:
                    out.append(f"MISSING  {rel}:{line}: {key!r}")
                elif formatted and fields(key) - kws:
                    out.append(f"FIELDS   {rel}:{line}: {key!r} needs {sorted(fields(key) - kws)}")
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    res = run(sys.argv[1:] or None)
    for r in res:
        print(r)
    print(f"{len(res)} problem(s)")
    sys.exit(1 if res else 0)
