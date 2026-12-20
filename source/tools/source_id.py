"""Identifier of the source tree a test record refers to (the project is not under version control).

  python tools\\source_id.py

Prints one SHA-256 over app.py, s_imager.spec, requirements.lock.txt, tools/build_deps.py and
every file under src/simager (sorted relative path + content; __pycache__ excluded), and the
number of files.  Line endings are hashed as stored, so re-run it on the same checkout.
"""
from __future__ import annotations

import hashlib
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ("app.py", "s_imager.spec", "requirements.lock.txt", os.path.join("tools", "build_deps.py"))


def source_files(root: str = ROOT) -> list[str]:
    out = [f for f in FILES if os.path.isfile(os.path.join(root, f))]
    for d, dirs, files in os.walk(os.path.join(root, "src", "simager")):
        dirs[:] = sorted(x for x in dirs if x != "__pycache__")
        out += [os.path.relpath(os.path.join(d, f), root) for f in files if not f.endswith(".pyc")]
    return sorted(p.replace(os.sep, "/") for p in out)


def source_id(root: str = ROOT) -> tuple[str, int]:
    h = hashlib.sha256()
    files = source_files(root)
    for rel in files:
        with open(os.path.join(root, rel), "rb") as f:
            data = f.read()
        h.update(rel.encode("utf-8") + b"\0" + len(data).to_bytes(8, "little") + data)
    return h.hexdigest(), len(files)


if __name__ == "__main__":
    digest, n = source_id()
    print(f"source_id sha256={digest} files={n}")
