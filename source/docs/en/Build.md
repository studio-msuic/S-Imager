# Build instructions

[日本語](../ビルド手順.md)

## Prerequisites (build PC only; not needed where S-Imager runs)

- Windows 11 64-bit, Python 3.12 (64-bit)
- No C/C++ compiler is needed (native parts come from published wheels; pytsk3 also has a cp312 wheel for Windows)
- The source folder may contain non-ASCII (e.g. Japanese) characters in its path; the build and the tests are run on Japanese Windows.

## 1. Virtual environment and dependencies

The tested versions are pinned in `requirements.lock.txt` (Python 3.12.10, all 47 packages: the set used for the tests and for building the release). Install exactly that set without dependency resolution (pyaff4 0.34 pins outdated dependencies, so normal resolution does not install it):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install --no-deps -r requirements.lock.txt
```

- Raise a version only when there is a reason to. Afterwards re-run all tests and "3.1 Checking that the distribution folder matches the source", then update `requirements.lock.txt`. Do not bulk-upgrade to the latest versions.
- `pip check` reports differences from pyaff4's old dependency pins; the set above is the tested one.
- `fastchunking` (used by pyaff4 for deduplication of logical images) needs a compiler to build, so it is not installed.
  It is not used for reading image streams and is replaced by an empty module, `src/simager/verification/aff4_shim/fastchunking.py`.

Main versions: PySide6 6.11.2 (Qt 6.11.2, LGPL v3) / libewf-python 20240506 / pyaff4 0.34 / lz4 4.4.5 / python-snappy 0.7.3 (cramjam 2.12.1) / PyInstaller 6.22.3 / pytsk3 20260715 (The Sleuth Kit 4.15.0, used by "Show contents" to parse raw disks)

### Dependency checks at build time (`tools/build_deps.py`, called from `s_imager.spec`)

- If any installed version differs from `requirements.lock.txt`, the build stops and lists the differences. Only for an experimental build, set `SIMAGER_ALLOW_UNPINNED=1` to continue with a warning (never for a release).
- If a **required** dependency (pyaff4 and the modules it loads, pyewf, lz4, cramjam, snappy, pytsk3, pywin32, ...) is missing or PyInstaller fails to collect it, the build stops and prints every package name, the feature that needs it and the exception (the spec used to ignore such errors and could produce an EXE with missing features).
- **Optional** dependencies (dateutil, pytz, tzlocal, html5lib, aes_keywrap, hexdump) were measured not to be loaded on any read path S-Imager uses (none was loaded during the 72 AFF4 / AFF4-L read and conversion tests). When missing, the build prints "not bundled" with the affected feature and continues.
- Basis for the required list: the modules that are actually loaded when pyaff4 is imported (Crypto, CryptoPlus, nacl and passlib are required too; the old spec listed them as if optional).
- **Where the bundled files come from** (`build_deps.filter_binaries`): PyInstaller also searches the build PC's PATH for DLLs it cannot find. If any DLL was taken from a place other than the virtual environment, the Python it was made from, this project or Windows, the build prints the list and stops.
  - `libcrypto-3-x64.dll` and `libssl-3-x64.dll` (OpenSSL for Qt's network module) are not bundled. PyInstaller's QtNetwork handling picks them up from the PATH; the builds of 2026-11-06 and 11-07 contained one from Poppler (3.5.2) and one from Git (3.2.4). No bundled file needs them, and they are not loaded when the spoken announcement (winrt) actually runs. S-Imager does not use the network.
  - The C runtime (`ucrtbase.dll` and `api-ms-win-*.dll`, 43 files) is let through as an exception. PyInstaller bundles it from the PATH for old Windows versions (on this build PC it comes from a JDK folder); Windows 10 and later use their own copy.
  - `s_triage.spec` of S-Triage has the same check.

## 1.1 Bundled tool: WinPmem (memory acquisition)

`assets\winpmem\` contains the unmodified executable of the official Velocidex/WinPmem release (no pip installation needed).
**This EXE is never executed**. S-Imager reads only the driver from the EXE's resources (type FILE, ID 104) as data, checks its SHA-256 and loads it under its own service name `SImagerPmem` (`src/simager/memory/pmem.py`). Running the EXE as is would stop and delete the Windows standard `pmem` service (the persistent-memory disk driver) (upstream issue #53).

| Item | Value |
|---|---|
| File | `winpmem_mini_x64_rc2.exe` (x64; minimal version that only creates RAW images; driver embedded) |
| Release | v4.0.rc1 (Release 4.0 RC2, 2020-10-12; the latest official release of the project) |
| Source of download | https://github.com/Velocidex/WinPmem/releases/download/v4.0.rc1/winpmem_mini_x64_rc2.exe |
| SHA-256 | `a4d516b6fcaf3b5b1d4ee709ce86f8eabf1d8028b3a83101479b7568b933d21b` (527,640 bytes) |
| Signature | Valid Authenticode signature (Velocidex Innovations); certificate expired 2021-01-09 |
| License | Apache License 2.0 (full text in `assets\winpmem\LICENSE`, also included in the distribution) |
| Source code | https://github.com/Velocidex/WinPmem |
| Extracted driver | 64-bit, 46,520 bytes, version 2.0.1, SHA-256 `b1b866f7cf86bd2bbbd8beca081e9df836911d938fd129cd615cfcb04399212b` (valid Authenticode, signed by Binalyze LLC) |

- The source, version and SHA-256 are also recorded in `assets\winpmem\SOURCE.txt`. A test (`tests/test_memory.py`) checks that the SHA-256 of the bundled file matches SOURCE.txt.
- When replacing it, update together: `WINPMEM_EXE` / `WINPMEM_RELEASE` / `WINPMEM_DRIVER_VERSION` in `src/simager/memory/job.py`, `DRIVER_SHA256_X64` / `DRIVER_SIZE_X64` in `src/simager/memory/pmem.py` (and check that the driver's I/O interface has not changed), `SOURCE.txt` and this table.
- `datas` in `s_imager.spec` contains `("assets/winpmem", "assets/winpmem")`; the files end up in `build\dist\S-Imager\_internal\assets\winpmem\`. At run time they are found with `config.asset_path("winpmem/...")`.
- The tests use a fake controller that does not load the driver (`tests/fake_pmem.py`). Extracting the driver, the SHA-256 check and reading the memory ranges from the registry are tested with the real files without administrator rights.
- Check on real hardware as administrator: right-click `tools\memory_admin_check.bat` → "Run as administrator". It loads the driver briefly, compares the memory ranges, reads the first 64 MiB, checks that nothing remains after unloading and that the Windows `pmem` registration is unchanged, and saves `logs\memory_admin_check_<date-time>.txt` (no memory image is created).

## 2. Tests

```powershell
.\.venv\Scripts\python -m pytest -q
```

The tests run in Japanese (`tests/conftest.py` sets `SIMAGER_LANG=ja`); `tests/test_i18n.py` checks the English catalog, the English screens and an English acquisition log.
To check the English catalog alone:

```powershell
.\.venv\Scripts\python tools\i18n_check.py
```

When you add or change a text, wrap the Japanese in `tr("...")` and add the English to an `EN` dict in `src/simager/i18n/catalog/`.

## 3. Building the EXE (onedir)

```powershell
.\.venv\Scripts\python -m PyInstaller --noconfirm --clean --distpath build\dist --workpath build\work s_imager.spec
```

`build\dist\S-Imager\` is the distribution folder (`S-Imager.exe` and `_internal\`). The onefile form is not used because it unpacks to %TEMP% at every start.

At the end of the build, `tools\third_party_notices.py` writes `LICENSE.txt` (Apache License 2.0), `THIRD_PARTY_NOTICES.txt` (the bundled third-party software with its license and, for the LGPL and similar components, where the source is available) and `licenses\` (each component's license texts) to the top of the distribution folder. Only the components PyInstaller actually bundled are listed, and the build stops when no license text is found for one of them. Qt's software OpenGL (`opengl32sw.dll`) is not bundled because the UI does not use OpenGL.

The EXE has a requireAdministrator manifest, so `S-Imager.exe` always starts as administrator (a UAC prompt appears).

## 3.1 Checking that the distribution folder matches the source

After building, or before distributing, check the contents without starting the EXE (run it with the .venv used for the build).

```powershell
.\.venv\Scripts\python tools\release_check.py build\dist\S-Imager
```

It checks that every module of `src\simager` and `app.py` has the same code in the EXE (line numbers are not compared), that no module is missing from or left over in the EXE, the administrator manifest, that the bundled files of `assets` and `aff4_shim` have the same contents, that `LICENSE.txt` equals the repository's `LICENSE` and `THIRD_PARTY_NOTICES.txt` and `licenses\` exist, and that neither the GPL PyQt6 nor GPL-v3-only Qt parts are bundled. It also looks for traces of the build PC (the user folder path, paths of the form `Users\<user name>`, OneDrive paths, `__pycache__` and `.pyc`, authors and local links in Office files) with `tools\release_privacy.py`, which prints counts only, never the values it found. Other words to look for, such as the PC name, can be given in the environment variable `RELEASE_PRIVATE_TERMS`, separated by `;`; they are counted wherever they appear. If anything differs it prints the mismatches (the messages are in Japanese) and exits with code 1; rebuild the EXE in that case. Modules that nothing imports are shown for reference and are not counted as mismatches.

## 4. Checking the EXE build (running the acquisition engine without Python on PATH)

Run this **from an administrator console** (the EXE requests elevation).

```powershell
python tools\test_frozen_engine.py build\dist\S-Imager\S-Imager.exe <work folder>
```

## 5. Offline distribution package

Pack the `build\dist\S-Imager` folder as it is into a 7z/zip. No internet connection, pip or additional downloads are needed at run time.
