# PyInstaller spec: onedir distribution (onefile is not used: it unpacks to %TEMP% at every start).
import os
import sys

from PyInstaller.utils.hooks import collect_all, collect_submodules

sys.path.insert(0, os.path.join(SPECPATH, "tools"))
import build_deps  # noqa: E402

# Fails the build when the environment differs from requirements.lock.txt or a required
# dependency cannot be bundled; optional ones are skipped with the lost feature printed.
build_deps.check_lock()
datas, binaries, hiddenimports = build_deps.collect(collect_all)
hiddenimports += collect_submodules("simager")
datas += [("src/simager/verification/aff4_shim/fastchunking.py", "aff4_shim"), ("assets", "assets"),
          ("assets/winpmem", "assets/winpmem")]

a = Analysis(["app.py"], pathex=["src"], binaries=binaries, datas=datas, hiddenimports=hiddenimports,
             excludes=["tkinter", "matplotlib", "numpy", "pytest", "IPython"], noarchive=False)
# Only files of the pinned environment are bundled; a DLL picked up from another program on the PATH stops the build.
a.binaries = build_deps.prune_qt(build_deps.filter_binaries(a.binaries, [sys.prefix, sys.base_prefix, SPECPATH,
                                                                         os.environ.get("SystemRoot")]))
pyz = PYZ(a.pure)
# uac_admin: acquiring physical disks/volumes needs administrator rights, so the EXE always elevates.
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="S-Imager", console=False, uac_admin=True,
          version=None, icon="assets/s_imager.ico")
coll = COLLECT(exe, a.binaries, a.datas, name="S-Imager")

import third_party_notices  # noqa: E402

_missing = third_party_notices.write(os.path.join(DISTPATH, "S-Imager"), a, "S-Imager")
if _missing:
    raise SystemExit("ライセンス文が見つからない同梱部品があります: " + ", ".join(_missing))
