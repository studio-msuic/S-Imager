# S-Imager — fast forensic imaging tool for Windows

[日本語](README.md)

S-Imager is a Windows 11 GUI tool that creates **RAW / E01 / AFF4** images from physical disks and logical volumes.
It prevents acquisition mistakes by **checking the source, the program's own location, the destination and the work folders at the physical-disk level**, and after acquisition it re-reads the image and verifies the hashes.

S-One Imager (`S-OneImager/`) is a separate app that uses this acquisition engine (`src/simager`), the pinned dependencies (`requirements.lock.txt`) and the build checks (`tools/build_deps.py`) as they are. Its published source code is in the [S-OneImager repository](https://github.com/studio-msuic/S-OneImager/tree/main/source), together with the engine files needed to build it.

- User manual: [docs/en/UserManual.md](docs/en/UserManual.md)
- Display language: Japanese / English (chosen automatically from the Windows display language; can be changed at the top right of the window; acquisition logs are written in the language in use at acquisition time — user manual, chapter 12)
- Build instructions: [docs/en/Build.md](docs/en/Build.md)
- Known limitations: [docs/en/KnownLimitations.md](docs/en/KnownLimitations.md)
- Test reports and development records are available in Japanese only (`docs/*.md`).

## Screen layout

The tabs at the top (each with its tool icon) switch between the functions. Screenshots: [project page](https://github.com/studio-msuic/S-Imager)

| Tab | Purpose |
|---|---|
| Physical | The steps 1 to 5 (physical disk or volume to RAW / E01 / AFF4; existing images are converted in the "Convert Image" tab). "Auto-tune during acquisition" can be selected |
| Logical | Acquires files, folders and drives into AFF4-L 1.1. NTFS, FAT and exFAT are read directly from the sectors (access times unchanged, files in use can be acquired); at the start `$MFT`, `$LogFile` and `$UsnJrnl:$J` are saved and each file's times at that point and its `$FILE_NAME` times are recorded (User Manual chapter 15). Owner, ACL, ADS, timestamps and hashes are recorded in manifest.json / manifest.csv, and the MD5 / SHA-256 of the whole container are recorded in the log. With auto-tuning. FTK Imager cannot open it (it only supports AD1 and L01 logical images) |
| Memory | Saves the physical memory of the running PC as `<name>.mem` (RAW). Only the driver is extracted from the bundled WinPmem; S-Imager loads it under its own service name `SImagerPmem` and reads the memory itself (WinPmem.exe is not executed and the Windows `pmem` service is not touched). Unreadable pages are filled with zeros and their locations are recorded. MD5 / SHA-256 are computed while reading and checked by re-reading. The destination must not be the disk Windows is installed on. Every action (extracting, registering, loading, unloading and deleting the driver) is logged with a timestamp. The physical acquisition settings also offer "Also acquire memory before the disk acquisition" |
| Rescue | Multi-pass acquisition for failing media (Copy → Trim → Scrape → Retry, with reverse passes). The Rescue Map allows resuming on the same, re-identified medium after an interruption. When resuming, the final image can also be created from the results so far without reading the rest (ranges not read are zero-filled and logged with their state). When ranges remain unread, the files and folders in them are found from the file system (NTFS, FAT, etc.: those The Sleuth Kit reads, as in the content view) and listed in the log and a CSV. Shows the SMART / TRIM state of the source, re-reads it at the start and records it in the acquisition log. Before starting, the safety check is shown on the "Safety check and start" tab. The time Windows waits at a bad spot (`TimeOutValue`) can be viewed, changed and restored on screen. While waiting at a bad spot the elapsed time is shown, and reads that take 30 s or more are logged. Scrape and Retry show an estimated remaining time. With "Resume automatically" under "On disconnection", media such as SD cards that drop off when their power cuts out for a moment are handled by waiting for the same media to reconnect (repeating the identity check, the safety check and the comparison of acquired data) and continuing automatically. A range where the media disconnects the set number of times (3 by default) is put aside as unreadable; disconnections and resumes are recorded in the log section [Disconnections and automatic resumes]. The logs of every run (each stop and resume) are kept together in the `<name>_rescue_logs` folder; directly in the log folder only the latest result (`<name>.rescue.log.txt` / `.json`) is kept (a run stopped by the safety check does not replace it). With "Enhanced read (pass-through)", READ commands go to the drive directly, with a time limit per command, the drive's error (sense data) in the log, and an HDD internal read-retry limit (SCT ERC, volatile, restored at the end); the source is then opened with a write-capable handle and only read / identify / SCT ERC commands are sent |
| Verify Image | Verifies a saved image again (formerly "Verify (standalone)"). For AFF4-L, the hash of the whole container and every file inside (against the manifest) are checked |
| Convert Image | Converts RAW / E01 / AFF4 / VHD / VHDX into RAW / E01 / AFF4. The SHA-256 of the contents is compared with an independent reader, and the result is recorded as Derived Evidence |
| Restore / Clone | Writes an image (E01 / Ex01 / AFF4 / RAW / VHD / VHDX) back to another physical disk, or clones disk to disk directly (D2D). Before writing it checks again that the disk is the one selected, locks its volumes, writes the partition table last, and reads back to compare MD5 / SHA-256. The only feature in which S-Imager writes to a disk |
| Benchmark | Measures speed, CPU and compression ratio per format |
| USB Write Blocker | Makes Windows refuse writes to the source (USB storage `WriteProtect`, the new-disk policy `OfflineAll` that brings newly connected disks up offline and read-only, and per-disk offline + read-only for a disk selected in the list; all are Windows settings, nothing is written to the disks). Shows for each connected USB storage device whether it can be written, its state and its USB device instance ID. Disabling restores the previous settings. Whether it actually takes effect on the source is recorded in the pre-acquisition confirmation and in the acquisition log, with a notice in the safety check when it does not. If it is still enabled when S-Imager exits, you are asked whether to disable it. The same tab also disables / re-enables automount (the same setting as `mountvol /N` / `/E`); its state is recorded in the acquisition log |
| Initial settings | Creates the organization defaults (`org_settings.json`) on screen. Only the ticked items are decided by the organization; the content to be saved is shown before saving. From the next start they become the initial values for everyone who uses S-Imager from that folder (chapter 9 of the user manual) |

## Starting

| Form | How to start | Rights |
|---|---|---|
| Distribution (onedir) | Run `S-Imager\S-Imager.exe` (no Python needed, works offline) | **Always starts as administrator** (manifest requireAdministrator; a UAC prompt appears at start) |
| Development | `.venv\Scripts\python app.py` | Without administrator rights it **restarts itself as administrator** |
| Development (no elevation) | `.venv\Scripts\python app.py --no-elevate` | No administrator rights. Only image conversion and image verification are possible |

Acquiring physical disks and volumes requires administrator rights, so starting as administrator is the default.
The acquisition engine subprocess is started from the elevated GUI, so no additional UAC prompt appears.

## Usage (overview)

1. **Source**: choose from the list of physical disks / logical volumes. Always check the model, serial number and capacity. Selecting a physical disk shows its SMART (NVMe: health information) and TRIM state; values that need attention are yellow or red.
2. **Settings**: format (E01 / RAW / AFF4), compression, segment size, destination, work folder, log folder, queue depth, workers, buffer, hashes (MD5, SHA-1, SHA-256), verification, case information.
3. **Safety check and start**: "Start acquisition" can only be pressed when every item is SAFE (green) and you have ticked the box confirming that you visually checked the target. If any item is red (not allowed) or yellow (cannot be determined), acquisition cannot start.
4. **Progress**: read / write speed, average speed, compression ratio, CPU, memory, remaining time, number of read errors, hash progress.
5. **Result**: acquisition hashes, verification hashes, verification result (PASS / FAIL / INCOMPLETE / NOT_VERIFIED), acquisition time, verification time, list of errors. The TXT/JSON logs are written to the log folder. The acquisition log is written when the acquisition finishes and updated after verification (the log remains even if verification is interrupted).
6. **Verification (standalone)**: a saved image can be verified again against the acquisition log, manually entered hashes and the hashes stored in the image.

## Safety restrictions (please read)

- **The physical disk that contains this tool's EXE (including the bundled libraries and interpreter) cannot be acquired**, even if it is on another partition. There is no override.
- Saving the image, temporary files, logs, settings, cache or crash dumps to the same physical disk as the source is not possible.
- Acquisition is also impossible when an item cannot be determined (UNKNOWN).
- The source is opened only with a `GENERIC_READ` handle. This is **read-only in software** and **not write protection equivalent to a hardware write blocker**.
- The "USB Write Blocker" tab is write protection in software. It applies to USB storage devices connected after it is enabled, and a USB destination disk also becomes unwritable. See chapter 11 of the user manual.
- The standard procedure is to run S-Imager on a separate acquisition PC, not on the PC being acquired. When it runs on the target PC itself, updates by Windows (logs, registry, Prefetch and so on) cannot be prevented.
- An image whose acquisition was interrupted, disconnected or ran out of space remains as `*.partial` and is not renamed to its final name (`<name>.INCOMPLETE.txt` is written).
- Sectors with read errors are zero-filled and recorded in the log and in the error2 section of the E01. In this case the result says that it is not a complete acquisition of the original media.
- BitLocker recovery passwords are read (read-only) with "Acquire BitLocker recovery keys" in the settings (on by default) and are saved only in separate files at the destination (`<name>.bitlocker.txt`, external keys as `<name>.<ID>.BEK`). They are not written to the normal logs (TXT/JSON). BitLocker settings such as protection or lock state are not changed.

## Folder structure

```
app.py                     entry point (--engine runs the acquisition engine process)
src/simager/
  winapi/                  Win32 API (ctypes): CreateFileW, DeviceIoControl, overlapped I/O, ...
  device/                  physical disk / volume enumeration, identification, BitLocker detection, recovery keys, SMART / TRIM (smart.py)
                           (bitlocker_keys.py), choice of acquisition method (bitlocker_plan.py)
  safety/                  path -> volume -> physical disk resolution, network checks, safety checks (GUI independent)
  engine/                  reader (overlapped I/O), pipeline (hashing, parallel compression, ordered writing), job
  engine/formats/          raw.py / ewf.py / aff4.py (independent per format)
  verification/            post-acquisition verification (libewf, pyaff4, built-in readers)
  acqlog/                  TXT/JSON logs
  benchmark/               benchmark
  i18n/                    display / log language (Japanese text is the key; English catalog in i18n/catalog/)
  gui/                     PySide6 GUI
tests/                     pytest
tools/                     benchmark, tests of the EXE build, write audit, administrator tests on real hardware,
                           i18n_check.py (English catalog check), i18n_screens.py (screens per language)
docs/                      documents, reference specifications, test results (Japanese); docs/en/ English documents
s_imager.spec              PyInstaller (onedir)
```

## License

Copyright (c) 2026 msuic

S-Imager, S-One Imager and S-Triage are licensed under the Apache License 2.0 (`LICENSE`; copyright notice in `NOTICE`). The distribution folder contains `THIRD_PARTY_NOTICES.txt`, the list of bundled third-party software, and the `licenses` folder with their license texts. The UI uses Qt for Python (PySide6, LGPL v3). PyQt6 (GPL) is not used because it cannot be distributed together with the bundled The Sleuth Kit (IBM Public License / CPL).
