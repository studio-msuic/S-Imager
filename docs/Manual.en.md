[日本語](Manual.md) | **English**

# S-Imager User Manual


**Build 5** adds a bug report button at the top of the window. Choose GitHub Issues or Google Forms, or copy the URL if the browser cannot open. [Reporting and privacy](../README.en.md#report-a-bug)

## 1. Operating assumptions

- Put the S-Imager folder on a **separate acquisition Windows PC** (a USB stick is fine), not on the PC being acquired; connect the source media to that PC and run S-Imager there.
- Use a hardware write blocker for the source whenever possible. S-Imager's read-only control is implemented in software.
- `S-Imager.exe` **always starts as administrator** (a UAC prompt appears at start). There is no need to right-click and choose "Run as administrator".

## 2. Screens and operation

### 2.1 Source

- Physical disk list: PhysicalDrive number, program disk, vendor, model, serial number, capacity, logical / physical sector size, bus type, HDD/SSD, last retrim, VSS, number of partitions, BitLocker, read-only state, system disk.
- "Program disk": shows "S-Imager" on the physical disk this S-Imager (EXE and bundled libraries) is on (also in the logical volume list). That disk cannot be the source. When you start S-Imager from a USB drive, the mark is on that USB drive.
- Logical volume list: volumes without a drive letter are also listed, with the last retrim, the number of shadow copies (VSS), the physical disks they consist of and their BitLocker state.
- "Last retrim": the last time this PC's Windows re-sent TRIM with "Optimize Drives" (in this PC's time zone). The physical disk list shows the most recent one among the disk's volumes, with its drive letter.
  - It is read from Defrag event 258 (retrim) in the Application event log. An event is matched to a volume only when the drive letter and label match and this PC's optimizer statistics (registry `HKLM\SOFTWARE\Microsoft\Dfrg\Statistics`) have the same volume GUID (so that a different volume that later got the same drive letter is not mixed up).
  - **These are this PC's records only.** Retrims while the evidence disk was used in another PC can only be found by analysing the event log of the Windows on that disk.
  - The TRIM Windows sends each time files are deleted is not logged. "TRIM on file deletion (this PC's setting)" in the details shows whether this PC sends it (the same value as `fsutil behavior query DisableDeleteNotify`).
  - Old events are removed from the event log, so "No record" does not prove that no retrim took place.
- "VSS": the number of volume shadow copies, counted the same way as the "VSS info" button (reading the volume's sectors directly with a read-only handle). They are counted only when S-Imager is started as administrator; otherwise "Needs administrator" is shown. Volumes other than NTFS, locked BitLocker volumes and volumes spanning several disks are not covered. The physical disk list shows the volumes that have shadow copies and their number ("None" if there are none). Each time the lists are loaded, the first 64 KB of each volume and, if it has shadow copies, their management data (about 64 KB each) are read with a read-only handle.
- The last retrim, VSS and TRIM on file deletion are also shown in the details when a row is selected, in the confirmation before starting the acquisition and in the acquisition log (TXT: [Source]; JSON: `vss_text`, `trim_text` and `delete_notify_text` in `spec.source`). The values are those at the time the lists were loaded.
- Pausing "Optimize Drives": in physical and rescue acquisition, the next run is estimated as the last retrim (or, when it is not known, the scheduled task's last run) plus the task's interval (7 days by default). When that falls within 24 hours, or before the expected end of the acquisition (acquisition and verification), the scheduled task `\Microsoft\Windows\Defrag\ScheduledDefrag` is disabled during the acquisition only and enabled again afterwards.
  - The expected end is recalculated every minute while acquiring; if it grows past the next run, the task is paused at that point. The task is also paused when the last run is not known. A task that was already disabled is left alone. The TRIM sent on file deletion (this PC's setting) is not changed.
  - A near run is shown on the "3. Safety check / Start" tab; the pause and the restore are recorded in the acquisition log (`defrag_pause` in the JSON). Pausing needs administrator rights.
  - If S-Imager ended before restoring the task, it is restored the next time S-Imager starts.
- The heights of the physical disk list and the logical volume list follow the number of disks (up to 8) and volumes (up to 5); beyond that the list scrolls. The dividers can be dragged.
- Selecting a row shows the acquisition method and the details (interface path, instance ID, unique ID, partition table, information that could not be obtained) in the "Details" tab below. The layout and contents of the medium are in the "Layout / contents" tab.
- On a small screen, "Open in separate window" at the top right of "Details" / "Layout / contents" moves this part into its own window, so the physical disk and logical volume lists get more room. "Back to main window" puts it back (S-Imager opens the same way next time). The lists give the physical disk rows (up to 8 disks) their height first.
- The physical disk heading shows the number of disks (e.g. Physical disks (10)). When the screen is too small for all of them, the heading turns red and says that some disks do not fit in the list and you should scroll to check them all.
- "Next TRIM (estimate)": the details and the confirmation before starting the acquisition show the next run calculated from the last retrim (or, when it is not known, the scheduled task's last run) plus the task's interval, and how long until then (example: "Last retrim 2026-12-07 21:00 + interval 7 days -> next run around 2026-12-14 21:00 (in 1 d 11 h)"). Windows runs it when the PC is idle after the scheduled time, so it is an estimate. When the scheduled task is disabled, that is shown instead.
- The acquisition method is a full sector-by-sector acquisition. For a physical disk it includes the partition table and the areas outside partitions; for a volume it includes unallocated space.
- For RAID logical disks, Storage Spaces and VHDs, S-Imager shows that they are "logical / virtual disks as seen by the OS" and that acquiring them is not an acquisition of the underlying physical disks.
- The identification at the time of selection (number, device path, model, serial number, unique ID, capacity, sector size, partitions) is recorded and checked again when the acquisition starts and after the device has been opened.
- "VSS info" button (below "Show contents"): shows the Volume Shadow Copies (VSS) of the selected disk or volume in a separate window.
  It reads the volume sectors directly and read-only and parses the VSS metadata (the Windows VSS service and vssadmin are not used; administrator rights are required).
  - Shown: creation time (this PC's time zone and UTC), shadow copy ID, shadow copy set ID, type, attributes, originating machine, service machine, store ID. Per volume it also shows the VSS header version, maximum diff area size and volume ID.
  - No. counts from the oldest creation time. It is not the Windows `HarddiskVolumeShadowCopyN` number.
  - Type and attributes use vssadmin's English names (e.g. ClientAccessibleWriters, Persistent); the table tooltips explain them.
  - NTFS only. A locked BitLocker volume cannot be shown (an unlocked one is read through the content Windows decrypts).
  - "Save as CSV" (UTF-8 with BOM, opens directly in Excel) and "Copy as text". Saving to the same physical disk as the source is refused.

### 2.2 Settings

| Item | Description |
|---|---|
| Image format | E01 / RAW / AFF4 |
| Compression | E01: Deflate, none / AFF4: Deflate, Snappy, LZ4, none / RAW: none |
| Compression level | Deflate level (1 = fastest to 9 = highest compression) |
| Segment size | E01 (.E01, .E02 ...) and RAW (.001, .002 ...). **Default 50 GiB** (51200 MiB; can be changed per organization, chapter 9). 0 = no splitting. Image conversion starts from the same value. The segment size does not affect the acquisition speed (measured differences were within noise) |
| Destination | Destination folder and file name (without extension). If a file with the same name exists, S-Imager stops instead of overwriting. When a name of a file to be made (logs, key files and the parts taken separately included) would go past the Windows limit of 255 characters, or is a Windows reserved name (CON, PRN, AUX, NUL, COM0-9, LPT0-9), the safety check before the start stops and shows how many characters the file name may have. When a source is chosen, the file name starts as "date_" (e.g. `20261213_`). "Model" adds the model name of the selected disk to the end (spaces and similar characters become `_`, e.g. `20261213_Samsung_SSD_870_EVO_1TB`). Rescue acquisition works the same way. The destination folder can also be set by dragging a folder from Explorer onto the field (dropping a file sets the folder it is in). The same works for the work folder, the log folder, the AFF4 distributed destinations and the destination folder of each tab |
| AFF4 distributed output | With two or more locations, the volumes are written simultaneously (striped). All files are needed for analysis. Select a location and press "Remove" (or the Delete key) to take it off the list. Locations cannot be added or removed unless the format is AFF4 |
| Work folder | Temporary files (TEMP/TMP are redirected here), settings, cache. Default: `work` in the folder of the EXE |
| Log folder | TXT/JSON logs. Default: "Save the log in the image destination folder" (the destination folder of each tab). When turned off, the specified folder is used (initially `logs` in the folder of the EXE) |
| Read queue depth | Number of asynchronous reads issued at the same time (guideline: HDD 1-2, NVMe 8 or more) |
| Compression workers | Number of parallel compression threads |
| Buffer limit | Memory limit for data that has been read but not yet processed (reading waits when it is exceeded) |
| Hashes | MD5 / SHA-1 (stored in the E01 digest) / SHA-256. All three are taken by default (changing the format does not change them). The organization defaults (chapter 9) can change this |
| Verification | Re-reads the image after acquisition and compares. Independent readers: E01 libewf, AFF4 pyaff4. Reading, MD5 and SHA-256 run in parallel (as many as the compression workers). During verification the speed, remaining time and estimated completion time are shown; afterwards the start / end time and duration of the verification are shown and recorded. For E01 and AFF4, "When verifying, also compute the hash of each image file" chooses whether the hash of each image file (container hash) is computed as well (on by default; it takes longer because the files are read once more; when off, it is neither computed nor shown; it can also be set in the organization defaults, chapter 9) |

### 2.3 Safety check and start

On the right, the "Confirmation before starting the acquisition" panel shows the disk number, model, serial number, capacity, sector size, executable, destination, work area, log, BitLocker, acquisition method, format, compression, segment size, hashes, verification and write-protection state.

Verdicts in the table on the left:

| Display | Meaning |
|---|---|
| Green SAFE | The safety condition has been confirmed |
| Red UNSAFE | A prohibited condition applies (e.g. the same physical disk as the source) |
| Yellow UNKNOWN | Information could not be obtained, so it cannot be determined (not treated as SAFE) |

The file system and free space of the destination are also checked.
- If the destination is FAT32 or similar and a single file would exceed 4 GiB (segment size over 4 GiB, no splitting, AFF4), acquisition cannot start. When saving to FAT32, set the segment size to 4095 MiB or less.
- Without compression (RAW, E01 none, AFF4 none), acquisition cannot start if the free space is smaller than the source capacity. With compression, a note says that space may run out.

Items checked: identity of the source, administrator rights, the physical disk of the executables (EXE, bundled DLLs, interpreter), the destination (each distributed destination), work folder, log, temporary files, settings, cache, work area of the engine process, crash dump location, the TEMP/TMP environment variables, GetTempPath, Windows Error Reporting LocalDumps (when configured), duplicate output file names.

Network destinations (UNC paths, network drives):
- A network drive is resolved to its real UNC path.
- If the server name is this PC itself (localhost, own host name, own IP, 127.x, ::1, wsl$), it is treated as a **loopback share**: the real path of the share is resolved and checked as a local disk. If it cannot be identified, the result is UNKNOWN.
- Only a server confirmed to be an independent remote server is SAFE (with a note that the internal configuration of a NAS cannot be checked). If the source is an iSCSI or virtual disk, the possibility of the same medium cannot be excluded, so the result is UNKNOWN. However, if the source is a mounted VHD or VHDX and its file is confirmed to be on an internal or USB-connected disk of this PC, the result is SAFE (the location of the file is shown).

When a place that will be written is on a virtual disk (a drive of a mounted VHD/VHDX), the physical disks that hold the VHD file are checked as well (nested VHDs are followed). For example, O: of a VHD stored on C: as the destination is a write to the Windows disk and is UNSAFE. When the location of the file cannot be determined, the result is UNKNOWN.

### 2.4 During acquisition

- The acquisition engine runs in a process separate from the GUI, so the GUI does not freeze.
- "Cancel acquisition" stops safely (the image stays `*.partial` and is treated as `INCOMPLETE`).
- When the acquisition ends, verification starts automatically. The button then reads "Stop verification (acquisition is complete)" and stops it at once, without a question (the image and the acquisition log stay as they are). Logical, memory and rescue acquisition work the same way (in logical acquisition the button also reads so while the time server is queried and the container hashes are computed, after the container has been finalized).
- From the end of the acquisition, "View contents" lists the files inside the acquired image, also while it is being verified (section 2.7). In logical acquisition it becomes available as soon as the AFF4-L container has been finalized.
- If the source is disconnected, the acquisition does not continue automatically even if another medium is connected under the same number (the opened handle continues to be used, so the other medium is never read).
- Running out of space on, or disconnection of, the destination stops the acquisition at that point.
- With a single destination, if about 10 minutes into the acquisition the destination still cannot keep up with writing, and restarting with two destinations is expected to finish at least 1 hour sooner (and at least 30% of the remaining time), the estimate is shown in yellow below the progress bar and announced by voice (once). Example: "The destination cannot keep up. Restarting with two destinations should finish about 3 hours sooner (continuing: about 8 hours left; restarting with two destinations: about 5 hours)". The acquisition is not stopped; whether to restart is decided on the spot. To split across two destinations, use AFF4 distributed output (section 2.2). Some portable SSDs are fast only at the start of a write, so the decision uses the actual speed during the acquisition, not a measurement before it starts.

### 2.5 Result and verification

| Verification result | Meaning |
|---|---|
| PASS | The hash of the data restored by re-reading matches the acquisition hash |
| FAIL | Mismatch, damage or read failure, or a finalized image file was replaced by another file or changed in size before or during verification |
| INCOMPLETE | Acquisition or verification did not complete (including missing files) |
| NOT_VERIFIED | Verification was not performed |
| SKIPPED | Verification was stopped |

"Verify Image" on the result tab switches to the "Verify Image" tab with the acquired image and its reference values from the acquisition log (MD5, SHA-1, SHA-256) filled in, so you can start the verification right away. When several images were made, it shows a list of them.

On the physical, logical, memory and rescue acquisition screens and in their logs, a verification result appears only when it is PASS or FAIL. When verification is turned off or stopped, the result tab and the logs show the acquisition result only.

If renaming a split image (E01 .E02 and later, etc.) to its final names fails part-way, the files already renamed are put back to `.partial` and the result is FAILED. Any file that could not be put back is listed in the log and on screen as a file "that remains under the final name (it is NOT a finished image)".

In the logical acquisition manifest.csv and the VSS information CSV, values starting with `=` `+` `-` `@` get a leading `'` so that Excel does not run them as formulas. manifest.json keeps the original values.

The "acquisition hash" is the hash of the data read from the source (read-error areas zero-filled); "Container SHA256" is the hash of the E01/AFF4 files themselves. They are different things.

When a rescue acquisition leaves unread ranges, the files with data in those ranges are looked up: the count appears on the result tab and in [Files in the ranges not read] of the log, and the list goes to `<name>.rescue.affected_files.csv` in the log folder. A BitLocker-encrypted partition is looked up in its decrypted contents when a key file in the destination folder (`.bitlocker.txt`, `.fvek`, `.BEK`) opens it (sectors BitLocker moved from the start of the volume are treated as the start of the volume; the BitLocker header and metadata areas are counted once as "BitLocker management area (header and metadata)", neither as file data nor as free space). When it cannot be opened, the result tab shows "Check unread files with a BitLocker key…". Give a key file, recovery password or BitLocker password found later, and the files are looked up again; the list goes to `<name>.rescue.affected_files_recheck.csv` (`_recheck_2` and so on from the second time). The rescue logs are not changed. When the log folder cannot be confirmed to be on a disk other than the source (including when the log is not found), no CSV is written and the files hit are shown on the result tab.

### 2.6 Completion sound

- When a physical, logical, memory or rescue acquisition ends, S-Imager announces it by sound (e.g. "Acquisition of CASE001.E01 is complete."). The first line of the result banner also shows "Acquisition of CASE001.E01 is complete".
- In a physical acquisition with verification, there are two announcements: right when the acquisition ends, "Acquisition of CASE001.E01 is complete. Verification is running.", and when the verification ends, "Verification of CASE001.E01 is complete. The image matches." (or "verification failed"). Nothing more is played when verification is stopped. When several images are made one after another (BitLocker methods A/B), the first announcement comes when the last image has been acquired.
- The announcement depends on the result: complete / complete with warnings (read errors, etc.) / verification failed / cancelled / did not complete. Nothing is played when the safety check stopped the acquisition before it started.
- Under "Completion sound" in the settings you can choose whether to play it, the language (English or Japanese, English by default), whether to read out the image name and its extension, and the voice. Changes are saved at once and used next time as well. "Play a test" plays a sample.
- The announcement is read out with a voice installed in Windows. On a PC without a Japanese voice the English sentence is read with an English voice. On a PC without any voice, or when the read-out does not start or does not end, the Windows notification sound is played instead. Nothing is heard without speakers or when muted; the screen is the same either way.

### 2.7 Viewing the contents of an acquired image

The files inside an E01, AFF4, RAW, VHD or VHDX image, and inside an AFF4-L container of a logical acquisition, can be listed without mounting it. The image is opened read-only and never changed.

- Physical acquisition: when the acquisition ends, "View contents" on the progress and result tabs becomes available (also during verification). When several images were made, it shows a list of them.
- Logical acquisition: once the AFF4-L container has been finalized, "View contents" on the progress and result tabs becomes available (also during verification). The files in the container are shown in folders that follow their source paths (folders that hold no file are not shown; modification times are those recorded from the source, shown in this PC's time zone).
- "Verify Image" tab: choose the image with "Browse..." or drag it onto the tab, then press "View contents" (AFF4-L too).
- The window can be maximized and resized freely (it opens at 85% of the screen).
- The left side lists folders and files (NTFS, FAT, exFAT, etc.; deleted entries in grey); every entry of a folder is listed. The right side shows the content of the selected file.
  - Text files: the first 1 MiB is shown, and more is loaded as you scroll down. "Load to the end" loads the rest at once.
  - Other files: shown in hex. You can scroll to the end of the file; only the part on screen is read. Enter a hex position in "Offset" and press "Go" to jump there. Right-click to copy the lines shown.
  - Images (JPEG, PNG, BMP, GIF): the whole file is read and shown, whatever its size.
  - Text and image files can also be switched to hex with "Show in hex".
- **BitLocker**: key files in the image's folder (`<name>.bitlocker.txt`, `.fvek` and `.BEK`, made by S-Imager during acquisition) are read automatically, and the partitions they open are shown decrypted. Volumes with protection off (clear key) open without a key. Otherwise use "Specify keys..." to give a recovery password, the BitLocker password or key files, or drag key files onto the window. The partition name shows what opened it, e.g. "(BitLocker, decrypted with recovery password)".
- Keys and passwords are used only in this window's memory and are never written to logs or files.
- Encryption methods: XTS-AES-128/256 and AES-128/256 (CBC).

## 3. BitLocker

| Acquisition method | What to select | Content |
|---|---|---|
| Physical disk acquisition in encrypted state | The physical disk | The encrypted sectors are acquired as they are. Nothing is unlocked, disabled or decrypted |
| Acquisition of the decrypted logical volume | An unlocked volume | The sectors of the volume as decrypted by Windows BitLocker. **This is not an acquisition of the whole physical disk** |

The basis of the BitLocker detection (the `-FVE-FS-` signature on the physical disk, WMI, Shell properties) is shown in the details.

### Reading recovery keys (read-only)

"Acquire BitLocker recovery keys" (on by default) in the settings of the Physical, Logical and Memory tabs reads the recovery password (48 digits) and external keys (BEK) of the volumes concerned. The volumes are: for physical acquisition, all volumes on the disk (when a volume is selected, that volume); for logical acquisition, the volumes that hold the sources; for memory acquisition, all BitLocker volumes of this PC (volumes on the destination disk are excluded). Administrator rights and unlocked volumes are required. Only read access to WMI (Win32_EncryptableVolume) is used; protection is never suspended, and nothing is converted or unlocked. If WMI cannot be used, PowerShell's Get-BitLockerVolume (read-only; external keys cannot be obtained) is used instead.

- `<name>.bitlocker.txt` (UTF-8 with BOM) and, if there are external keys, `<name>.<protector ID>.BEK` are newly created at the destination (existing files are never overwritten). The format of the recovery password (8 groups of 6 digits; each group a multiple of 11 and less than 720896) is checked; an invalid one is not saved and is recorded as a failure.
- The normal logs (TXT/JSON) contain neither recovery passwords nor key bytes. They record the state of each volume, the protector types and IDs, whether a recovery password was obtained, and the location and SHA-256 of the separate files.
- Timing: physical acquisition — after the memory acquisition (when enabled) and before the disk is opened; logical acquisition — before the acquisition starts; memory acquisition — after the memory image.

### Checking the volume encryption key (FVEK)

After the recovery keys, the volume encryption key (FVEK) of each unlocked BitLocker volume is obtained and checked. This keeps the image openable later even when "showing the recovery key with a command shows nothing, yet the acquired image is encrypted" (protection off or waiting for activation without a recovery password, protection by TPM only, etc.).

- Key sources, tried in this order: (1) the clear key (left unprotected on the disk while protection is off), (2) the recovery passwords obtained, (3) the external keys (BEK) obtained, (4) the memory (only for volumes not opened by 1-3: AES keys in the memory are searched for and the one that opens the volume is picked; a few minutes for several GB). In memory acquisition, and in physical acquisition with "Also capture memory before the disk" selected, the saved memory image is searched. In physical acquisition without that checkbox, the memory is read directly and no memory image is saved.
- Check: encrypted sectors read from the physical disk are decrypted with the key and compared with what Windows returns: the relocated boot sector (start of the volume) and 24 places spread over the volume. Unencrypted sectors (e.g. free space with used-space-only encryption) are left out of the comparison. Only when all of them match is the key "verified".
- Only verified keys are saved, as `<name>.<drive>.fvek` at the destination (the format dislocker's `-k` accepts: 2-byte encryption method followed by the 64-byte key; never overwritten). The normal logs contain no key; they record the result (verified / does not match / key not found), the key source, the number of sectors compared, and the file location and SHA-256.
- Encryption methods: XTS-AES-128/256 and AES-128/256 (CBC). AES with Diffuser (Windows 7 and earlier) is recorded as an unsupported encryption method.
- Read only: protection, conversion and lock state are not changed.
- In a physical acquisition, when an unlocked BitLocker volume has no recovery password (protected by TPM only, etc.), the key is searched for in the memory and saved as `.fvek` when found. To read the memory directly, the bundled WinPmem driver is loaded under S-Imager's own service name; afterwards it is unloaded, its service deleted and the extracted driver file removed. This is recorded in the acquisition log under [Key search in the memory (no memory image was saved)].
- When the key is not found in the memory either, the volume is taken decrypted by Windows and the result screen shows "Note: the key that opens the disk could not be confirmed, so some volumes were taken decrypted by Windows".

### Notices before acquisition

The safety-check table shows "notices" (orange) depending on the BitLocker state. A notice does not prevent the acquisition from starting. Notices are shown when a volume is locked, encryption (or decryption) is in progress, there is no recovery password, or the state cannot be checked (e.g. no administrator rights). When protection is off (suspended or waiting for activation) and there is no recovery password either, the notice says that showing the recovery key with a command shows nothing. Suspended protection with a recovery password is recorded only in the log.

### How BitLocker volumes are taken (physical disk acquisition only)

For each unlocked BitLocker volume, the acquisition first checks whether a key (such as the recovery password) opens it, then decides how the volume is taken. The "How the BitLocker volumes are taken" panel on the safety-check tab shows the volumes, the setting, the amount to take and the time estimate.

| Volume | How it is taken |
|---|---|
| A key is confirmed to open it | Kept encrypted in the disk image; the key is saved as `<name>.<drive letter>.fvek` |
| The key cannot be confirmed (no recovery password, encryption in progress, recovery keys set not to be captured, etc.) | **Whatever the setting**, taken first as decrypted by Windows, as `<name>_<number>_<drive letter>_decrypted` (the same running number as the rest of the disk below; when the whole disk is taken, there is no number: `<name>_<drive letter>_decrypted`). Whether its encrypted form is also taken is decided by "When the BitLocker key cannot be confirmed" in Initial settings (table below) |
| Not encrypted | Only included in the disk image |

| Initial setting "When the BitLocker key cannot be confirmed" | Encrypted form of the volume |
|---|---|
| Decrypted volume + the rest of the disk (recommended, default) | Not read. The rest of the disk without that volume is taken as it is, as `<name>_1_disk`, `<name>_3_disk`, ... The numbers run in the order of the disk: sorted by number together with the decrypted volume files, the files are in disk order (e.g. `20261220_1_disk.E01`, `20261220_2_D_decrypted.E01`, `20261220_3_disk.E01`; when the file name ends with `_`, no second `_` is added) (including the partition table, the other volumes and the start and end of the disk). The amount taken is one disk |
| Decrypted volume + the whole disk as encrypted | The whole disk is taken as `<name>`. The amount taken is the whole disk plus the volumes |
| By size | For a volume under the limit (default 1000 GB) the whole disk is also taken; for a volume at or over the limit the encrypted form is not read |

- A volume that could not be taken decrypted (locked during the acquisition, read errors, etc.), and a volume whose decrypted image did not pass verification (FAIL or interrupted), also has its encrypted form taken, whatever the setting.
- When the verification of a decrypted image is FAIL or interrupted, the saved image is read and verified once more. The log records both results. If a volume whose key could not be confirmed still does not pass, or its verification is stopped, the result screen and the log show "[IMPORTANT] ... Before turning the PC off, consider taking the decrypted volumes again" (turning the PC off locks the volume, and it can no longer be taken decrypted). On the result screen this line is the second line, in red.
- A volume that is not in the list of recovery keys, or whose encryption state (fully encrypted or converting) cannot be confirmed from Windows, is treated as a volume whose key cannot be confirmed (when the BitLocker signature on the disk shows it is BitLocker and it is not locked, it is taken decrypted).
- When the place of a volume on the disk is not a single range, or the ranges to take do not cover the disk exactly (a gap, an overlap, or past the end of the disk), the whole disk is taken.
- The way each volume was taken, the reason, and the ranges taken as they are (from which byte, how many bytes) are recorded in [How the BitLocker volumes are taken] in the log. Read error offsets in the image of a range are counted from the start of that range. After that, "File numbers and positions on the disk" lists, for each file number in disk order, the first and last sector (with the number of sectors and the sector size), the size, how it was taken, the files, results and verification results (volumes whose position is unknown are listed apart as "position unknown"). When encrypted parts were not read, [Image] gives their total and "There is no image that reproduces the original disk bit for bit".
- Two amounts (uncompressed) are shown: "normally" is the amount when everything goes as set; "at most" is the amount when taking volumes decrypted fails or does not pass verification and their encrypted form is taken too. The acquisition cannot start if the free space at the destination is less than the normal amount; if it is less than the maximum, it can start but a notice is shown (when memory is taken first, that amount is added too).
- The time estimate is calculated from typical speeds per media type (NVMe 1500, SATA SSD 450, HDD 150, USB HDD 120, USB SSD 350, NAS / unknown 100 MB/s) (the source is not read; verification time is not included).
- In one run, memory → recovery keys and key check → decrypted volumes → disk (whole, or the rest) are executed in sequence; a completed part remains valid even if a later part fails (the result is shown as "Partially complete").

### Hardware-accelerated BitLocker

On supported Windows 11 devices, a dedicated engine in the system on a chip handles storage encryption. Hardware wrapping reduces exposure of the underlying encryption keys to the CPU and memory. A key may therefore be unavailable in memory.

Run `manage-bde -status` in an elevated command prompt. Check the drive's **Encryption Method** field for **Hardware accelerated**. Record the drive, time and displayed method. Review the acquisition result for each volume. The S-Imager development notes report that testing on a compatible device is still pending.

[Microsoft, Announcing hardware-accelerated BitLocker](https://techcommunity.microsoft.com/blog/Windows-ITPro-blog/announcing-hardware-accelerated-bitlocker/4474609)

## 4. Logs

The log folder receives `<name>_<date-time>.log.txt` and `.log.json`; the destination receives `<name>.txt` (`<name>.INCOMPLETE.txt` if not completed). Recorded items: start / end time, source information, acquisition method, BitLocker, location of the executables, the result of each check, format, compression, parallelism, acquired size, time and speed, utilization per stage, read errors (time, device, offset, number of sectors, error code, retries, result), acquisition / verification hashes, verification result, library versions.

The TXT log and the messages are written in the display language in use at acquisition time (chapter 12).

#### Checking drive health at acquisition (SMART)

SMART is health information recorded by the drive itself. By default, S-Imager reads SMART data from supported drives when it starts acquiring a physical disk or volume. It also records SMART data during rescue acquisition of a physical disk.

1. Open `<name>_<date-time>.log.txt` in the log folder and search for `[SMART]`.
2. Check the target and the time of the reading. Match the drive to the source model and serial number. Check each drive separately if several are listed.
3. Read the assessment and individual values. If the assessment indicates signs of failure, prioritize acquiring the readable areas.

**HDD example.** A current pending sector count of 24 means the drive has 24 sectors with read problems awaiting possible remapping. This is an illustrative value. Available attributes vary by model and connection.

**Unavailable readings.** Virtual disks and some USB connections do not expose SMART data. Check the reason recorded in the log. An unavailable reading leaves the drive's health unknown.

**When returning a device.** Keep the acquisition log so you can explain which warning signs were present at the time of acquisition, even months later. SMART alone cannot establish when or why a drive failed.

### 4.1 Information about the acquired PC (available only while it is running)

In physical acquisition of the PC's own internal disk (or one of its volumes), information that is available only while the PC is running is recorded after the disk acquisition (right after the image is finalized, before verification); in the memory acquisition tab it is recorded after the memory acquisition. It goes at the end of the TXT log under "[Acquired PC (information available only while it is running)]" and as `pc_info` in the JSON. It is not recorded for media connected over USB and the like, because it would describe the PC they are connected to.

- Identifiers of the PC: system, BIOS, motherboard and chassis serial numbers, UUID, asset tag, manufacturer and model, CPU, amount of physical memory (values from the firmware, not stored on the disk)
- The current network: the MAC address of each adapter (physical or virtual, connected or not), IP addresses, DHCP server, gateway and DNS servers, connected network names (SSID for Wi-Fi), network drives / share connections, ARP (MAC of devices on the same network), DNS cache, TCP connections and listeners (with the owning process)
- What is connected and running now: connected disks and their serial numbers (including external USB), signed-in sessions, the process list (command line and start time), the last boot
- The PC clock at the time of recording (local and UTC). Check the offset from the actual time by comparing the recorded time with your own clock
- The computer name and OS version are included to match the record to the PC. Things available from the disk image, such as the OS installation date, are not included
- The values are read only from Windows Management Instrumentation (WMI) inside S-Imager; no other program such as PowerShell is started. Values are exactly as Windows returned them (models without values from the manufacturer show e.g. "Default string")
- Without administrator rights, command lines of other users' processes and the DNS cache can be empty. Items that could not be obtained are noted as such

### 4.2 Clock check (offset of the PC clock)

You can record how far the clock of the PC running the acquisition is from the correct time. Use it to convert timestamps in the image to the actual time. There are two methods; when both are used, both are kept in the log.

- **Time server**: when "If online, also query a time server (ntp.nict.jp etc.)" is on (on by default), ntp.nict.jp (NICT), time.windows.com and time.google.com are queried in that order after the disk acquisition, and the offset from the first server that answers is recorded to the millisecond (with the round-trip time). The query is made after the image has been finalized and the PC information (DNS cache, TCP connections and so on, 4.1) has been recorded, so neither the image nor that record contains a trace of it. The PC itself does keep traces of the query afterwards, for example in the DNS cache. Clear the check box to avoid that (for example when the network is disconnected to prevent remote wiping). When no server can be reached, the servers queried and the failure are written to the log
- **Compare with your own clock**: for PCs without a network connection. Compare the PC clock with the examiner's own clock as follows

- Physical acquisition: shown in "2. Acquisition settings" only when the source is an internal disk of this PC (or one of its volumes). It is not shown for removed disks, USB media or image files, because it would be the clock of the PC they are connected to. Record the clock of a PC before removing its disk by photographing the BIOS screen or the like
- Memory acquisition: always shown in the settings (the time server is queried after the memory acquisition)
- Logical acquisition: shown in "1. Source and settings" only when all sources are on internal disks of this PC; not shown when a USB medium or a network share is among them (as in physical acquisition). The time server is queried after the AFF4-L container has been finalized

1. In "Reference", enter the clock you compare with (radio clock, smartphone and so on).
2. "Reference time" holds an exact minute 1-2 minutes ahead (you can change it).
3. Press "Press the moment your clock shows this time" at the moment your clock shows that time.

The difference between the PC clock at that moment and the reference time is shown, for example "The PC clock is 84 s (about 1 min 24 s) ahead", and kept in the acquisition log under "[Clock check]" (after the case information) and as `spec.clock_check` in the JSON. Fractions of a second are recorded, but the accuracy is about 1 second because it includes the reaction time of the person pressing (roughly 0.2-0.5 s). A value recorded in one tab is also used in the other tabs. Without a recording, the section does not appear in the log. To measure again, press again (the last value is used).

## 5. Benchmark

The "Benchmark" tab actually acquires a specified amount from the beginning of the selected source as RAW / E01 (none, Deflate L1/L6) / AFF4 (none, Deflate, Snappy, LZ4) and measures speed, CPU and compression ratio.
While measuring, the current condition is shown (e.g. "Measuring 5 / 13: E01 / deflate L6 / workers 1"), with two progress bars (all measurements and the current one), an estimate of the elapsed and remaining time, and the current speed. The running row is shown in yellow. "Cancel" stops in the middle.
The results are saved automatically in the log folder as JSON and **CSV** (`benchmark_<date-time>.csv`, UTF-8 with BOM so that Excel opens it directly). "Save as CSV..." saves them anywhere else (not on the same physical disk as the source).
CSV columns: run number, format, compression, level, workers, queue depth, measured size, seconds, MB/s, CPU cores, output size, compression ratio, status, acquisition MD5, utilization per stage, source, bus type, destination, destination file system, cache condition, OS, CPU. The output is written to a temporary folder at the destination and deleted after the measurement. The result JSON is saved in the log folder.

## 6. Verification (standalone)

The "Verify Image" tab verifies a saved image again at any time (when it was not verified at acquisition, when verification was interrupted, for re-checks after storage and so on).

1. Choose the image with "Browse..." (E01: the `.E01`; distributed AFF4: any `_1.aff4`; RAW: `.dd` / `.001`). Segment files and distributed volumes are collected automatically. Choosing a file in the middle (`.E02`, `.002` and so on) still collects them from the first.
   - When the first file is missing, or a file in the middle is missing (such as `.001` `.002` `.004`), "... file ... of the split image was not found" is shown and the image is not verified (reading on would verify a shorter, shifted image). The same applies to image conversion, restoring, and "Existing RAW image" in physical acquisition.
   - When the split files are not all the same size (a file other than the last differs, or the last is larger than the others), a notice is shown and written to the verification log, as a file of another image may be mixed in.
   - Choosing another image clears the reference (acquisition log, hashes) entered for the previous one.
   - E01 segments are collected by their contents, not their names: the E01 signature, the segment number, the set identifier and the end mark (next / done). The image is not verified when the number in a file does not match its name, a file of another image is mixed in, the last file has no end mark, or a file of the same image follows the end. Segments after `.E99` (`.EAA` and later, `.EXD`, `.EXE` — an `.EXE` here is an E01 segment) are collected as well.
   - AFF4 volumes are collected by the image identifier recorded in each volume. AFF4 files of another image in the same folder are never mixed in. When volumes of a distributed image are in other folders and missing, "N volume(s) of this image are missing" is shown with an "Add volumes…" button; selecting the missing volumes reads the image again (the same in image conversion, restore and viewing the contents). Verify and view contents on the acquisition result, loading the acquisition log, and looking up the files hit by a rescue acquisition again use the volumes written by that acquisition, so nothing needs to be added. AFF4 volumes that contain more than one image are not supported.
   - AFF4 is read with pyaff4. Any part that cannot be read makes the read fail instead of being filled with zeros. The S-Imager built-in reader is used only when pyaff4 itself cannot be loaded.
2. Prepare the reference for the comparison (one of these or a combination):
   - "Select acquisition log (.log.json)...": fills in the acquisition hashes and the size automatically (if no image is selected yet, the output files recorded in the log are selected automatically). If the file name of the chosen image is not in that log, a notice is shown in red under the reference and written to the verification log.
   - Enter MD5 / SHA-1 / SHA-256 manually. When values filled in from an acquisition log are changed, the reference source is "Entered manually (changed from the values in the acquisition log)" and the verification log also keeps the original values of the log (the changed values are used for the comparison, and the size is not compared).
   - Hashes stored in E01 and AFF4 are compared automatically even without being specified. For E01 and AFF4, MD5, SHA-1 and SHA-256 are all computed, so every stored hash is compared. If a stored hash cannot be read, or a kind of hash that is not computed is stored, the verification log says so.
3. "Start verification". During verification the speed, elapsed time, remaining time and estimated completion time are shown; "Cancel" stops it.

| Result | Meaning |
|---|---|
| PASS | Matches all reference hashes (acquisition log, manual entry, values stored in the image) |
| FAIL | One of them does not match (including a size mismatch), the image changed during verification, or the image cannot be read |
| INCOMPLETE | Verification was interrupted, or it was not performed because another program had the image open for writing |
| NOT_VERIFIED | There is no reference hash at all (e.g. RAW without a log or manual entry) and no size mismatch. Only the computed hashes are shown |

While verifying, S-Imager keeps the image open so that no other program can write, rename or delete it. It also compares the file ID, size and modification time before and after; if any of them changed, the result is FAIL. Image conversion holds the input files the same way and does not complete the output if they changed.
The verification log is written to the log folder of the settings as `<image name>_verify_<date-time>.log.txt / .log.json` (if the name exists, `_2` etc. is appended; existing logs are never overwritten).
When the hashes of the image files (container hashes) cannot be computed, the result is shown in yellow even if the media data matches, with "Note: the container (per-file) hashes could not be computed" on screen and in the verification log (the verification result stays PASS). When "When verifying, also compute the hash of each image file" is off, they are neither computed nor shown.
In image conversion, when a hash recorded in the input image does not match the data read, the result is shown in yellow with a notice even after the conversion and its check finished. In restoring, the result is red, "Restored, input mismatch" (chapter 13).

### 6.1 Batch verification (a whole folder of acquisition logs)

"Batch verification" on the "Verify Image" tab verifies, one after another, every image recorded in the S-Imager acquisition logs (`.log.json`, subfolders included) in a folder.

1. Choose the folder with "Choose folder..." or drag it onto the tab. The logs are read and the images found are listed.
2. "Start batch verification". Each image is verified in turn and its result (PASS / FAIL) appears in the list (PASS green, FAIL red). "Cancel" stops at once.
3. When it ends, a sound tells you the outcome (all match / some need checking). Nothing is played when it is stopped.

- Covered: logs of physical, volume, rescue, memory and logical (AFF4-L) acquisitions. When one log holds several images (the whole disk or the rest of the disk and decrypted volumes for BitLocker, or a memory capture taken first), each is compared with its own acquisition hashes. Verification logs (`_verify_`), conversion and restore logs are not used.
- Image location: when an image is not where the log recorded it, a file with the same name is looked for in the log's folder, the folder above it, and the chosen folder (so a folder moved to another disk is still found). Images not found are shown as "Image not found".
- When the same image with the same hashes is recorded in several acquisition logs, it is verified once; when different hashes are recorded for the same image, it is verified against both (one of them will not match). Either way, a notice names the logs.
- Acquisition logs with no, empty or invalid acquisition hashes, with no file name of the image, or whose split image has a missing file are not skipped silently: their number and reasons are shown as "Logs not verified and notes" and written to the summary. With such notes, the run is not announced as "all match" even if every image matches.
- Records: each image's verification log goes where section 6 puts it. The summary of the whole run is written as `BatchVerify_<date time>.csv` and `.txt` to the log folder of the settings (to the chosen folder when "Save the log in the image destination folder" is on). When stopped, no verification log is written for the image being verified and the summary lists only the images finished before.

## 7. When verification is interrupted or S-Imager ends during verification

- When the acquisition is complete, the acquisition log (acquisition hashes, source information, safety check results and so on) and `<name>.txt` at the destination are **written first**. At that point the log has no verification section.
- When verification finishes, the verification result (PASS / FAIL) is added to the same log files (no duplicate logs are created).
- If "Stop verification (acquisition is complete)" is pressed during verification, the image keeps its final name and the log keeps the acquisition result only (in physical, logical, memory and rescue acquisition alike). It can be verified later in the "Verify Image" tab by specifying the acquisition log.
- If the application or the PC crashes during verification, the acquisition log remains with the acquisition result only.

## 8. Sleep prevention

- **While acquisition, verification or a benchmark is running, the PC is kept from sleeping regardless of the setting** (sleep during acquisition disconnects USB sources / destinations and interrupts the acquisition).
- With "Prevent the PC from sleeping while running" under "Power" in the settings (on by default), sleep is prevented the whole time the application is running.
- Only system sleep is prevented; the display still turns off as usual (processing continues with the display off).
- Closing a laptop lid, the power button and manual sleep from the Start menu are not prevented.
- Running `powercfg /requests` in an administrator command prompt shows, under SYSTEM, entries such as "S-Imager: acquiring and verifying an evidence image".

## 9. Organization defaults (org_settings.json)

Placing `org_settings.json` in the same folder as `S-Imager.exe` makes its values the defaults of the organization.
If an administrator places it once before distribution, it applies to everyone who uses that S-Imager folder.

### 9.1 Making it on the "Initial settings" tab

The rightmost top tab, "Initial settings", creates this file on screen.

1. Tick the items the organization decides and choose their values. Unticked items are not written to the file, so each user can change them freely.
   - Items: image format, compression method, compression level, segment size (with the buttons "50 GiB (standard)", "4095 MiB (FAT32 destination)" and "No split"), hashes (Physical, Memory and Logical), verification after acquisition, verification with the independent readers, destination folder, log location, examiner, display language, sleep prevention, completion sound, announcement language, the way for BitLocker volumes whose key cannot be confirmed and its size limit (chapter 3), whether the hash of each image file is computed when verifying, and a memo.
   - "Use the current acquisition settings" fills each field with the values of "Acquisition settings" on the Physical tab and the hashes on the Memory and Logical tabs (the ticks are not changed).
   - On the Memory and Logical tabs MD5 and SHA-256 are always taken. The organization decides only whether SHA-1 is added.
   - Deciding the compression method also decides the image format, because the methods available differ by format.
2. Check "Content to be saved", which shows what is written to the file.
3. Click "Save". It takes effect from the next start of S-Imager (the values on the screen now do not change).

- Items in the file that this screen does not show (such as `queue_depth`) and memo items starting with `_` are kept as they are.
- Invalid items (wrong name, type or range) are listed on the screen and removed when you save.
- "Stop using organization defaults (delete the file)" deletes the file. The values each user has used so far are kept.
- The file is written in UTF-8. You can also edit it directly in Notepad.

### 9.2 Writing the file

Example: a segment size below 4 GiB (for FAT32 destinations) and English display

```json
{
  "_note": "defaults of unit XX",
  "segment_mb": 4095,
  "language": "en"
}
```

- The item names are the same as the defaults of the settings. Main items: `segment_mb` (segment size in MiB, 0-1048576, 0 = no splitting), `format` (`"E01"` / `"RAW"` / `"AFF4"`), `compression`, `level`, `hashes` (one or more of `["md5", "sha1", "sha256"]`; on the Physical tab this set is used whichever format is chosen; all three by default), `memory_hashes` and `logical_hashes` (hashes for Memory and Logical acquisition; they must include `"md5"` and `"sha256"`, and `"sha1"` may be added; all three by default), `verify`, `examiner`, `language` (display language: `"auto"` / `"ja"` / `"en"`, chapter 12), `announce` (completion sound: `true` / `false`), `announce_language` (`"en"` / `"ja"`), `announce_name`, `announce_ext` (section 2.6), `bitlocker_unconfirmed` (how a BitLocker volume whose key cannot be confirmed is taken: `"auto"` (decrypted volume + the rest of the disk) / `"both"` (decrypted volume + the whole disk as encrypted) / `"size"` (by size)), `bitlocker_size_gb` (the size limit in GB for "by size", 1-1048576, default 1000).
- Items starting with `_` are ignored as notes.
- The encoding may be UTF-8 (with or without BOM) or Notepad's ANSI (Shift_JIS on Japanese Windows).
- When a user changes a value in the screen and acquires, that user's value is used next time as well. When the organization **changes** a value in `org_settings.json`, everyone's value switches to the new organization value at the next start.
- If the file format is wrong or contains items that cannot be used (wrong name, wrong type, out of range), a warning is shown at start and those items use the standard default (for the segment size, 50 GiB).

## 10. Memory acquisition

The "Memory" tab saves the physical memory of the **currently running PC** at the destination as `<name>.mem` (RAW; position in the file = physical address). Start S-Imager as administrator on the PC being acquired.

- Use a destination, work folder and log location on a disk other than the one Windows is installed on (e.g. an external disk). The free space needed is the installed memory + 2 GiB. FAT32 cannot be used.
- Only the driver is extracted from the bundled WinPmem (SHA-256 checked) and loaded under S-Imager's own service name `SImagerPmem`. WinPmem.exe is not executed and the Windows standard `pmem` service is not touched. After the acquisition (including cancellation and failure) the driver is unloaded and the service registration and the driver file are deleted.
- The driver file is normally placed in the work folder (such as a USB drive). Only when the work folder is on the network (such as a NAS) is it placed temporarily in `C:\Windows\Temp` on this PC and deleted right after loading (about 46 KB), because Windows cannot load a driver from the network (the NAS password cannot be used with the permissions of Windows itself). The location, time and SHA-256, and the time of deletion, are recorded in the acquisition log. The image and logs are still written to the NAS.
- The default read method is PTE remapping. On PCs where it cannot be used, the \Device\PhysicalMemory method is used instead, and the log records that this is "a method in which the driver fills unreadable pages with 0 without reporting an error".
- Pages that could not be read are filled with 0, and their positions and lengths are recorded in the "unreadable ranges" of the log. In this case the result is shown in yellow as "unreadable ranges".
- MD5 / SHA-1 / SHA-256 are computed while reading; after completion the file is re-read and compared (verification). MD5 and SHA-256 are always taken; SHA-1 is taken by default and can be turned off (the memory acquisition before a disk acquisition on the Physical tab uses the choice on the Memory tab).
- Memory keeps changing during the acquisition. Loading the driver and registering the service also change memory, the registry and the event logs. The log section "Actions performed for memory acquisition" records every action with a timestamp.
- If "Also acquire memory before the disk acquisition" is selected in the physical acquisition settings, the `.mem` is created at the same destination before the disk is opened (the disk acquisition continues even if the memory acquisition fails). When the system disk (the disk with Windows) or the Windows volume is chosen as the source, this checkbox is turned on automatically (choosing another source turns it off again). Once you change the checkbox yourself, your choice is kept.

## 11. USB Write Blocker

The "USB Write Blocker" tab at the top makes Windows refuse writes to the source. S-Imager must be running as administrator. It uses three Windows mechanisms, all as Windows' own settings (S-Imager never opens a disk with write access for this, and nothing is written to the disks).

| Mechanism | Covers | Where it is kept |
|---|---|---|
| USB storage write protection (`WriteProtect`) | USB flash drives etc. (USBSTOR). Not honoured by USB SSDs on UAS bridges | `HKLM\SYSTEM\CurrentControlSet\Control\StorageDevicePolicies` |
| New-disk policy `OfflineAll` (same as diskpart `san policy=offlineAll`) | Disks connected to this PC for the first time, on any bus (USB, SATA, ...), come up offline and read-only | Windows storage settings (`Set-StorageSetting`) |
| Per-disk offline + read-only (`Set-Disk`) | The disk selected in the list; for devices this PC has seen before | This PC's registry (`Device Parameters\Partmgr\Attributes` of that disk) |


1. Connect the destination disk first (a disk connected after enabling also comes up offline and gets no drive letter).
2. **Before connecting** the source, press "Enable the USB write blocker".
3. Connect the source. Check in the list that "Write" has become **not allowed** (green) and the state is "Offline, read-only" (refreshed every 4 seconds).
4. If it stays **Writable** (red) (for example a device this PC has seen before), select it in the list and press "Make the selected device read-only". The state then shows "(set by S-Imager)" and "Write" becomes "not allowed". This survives re-plugging.
5. When the acquisition is finished, press "Disable". The settings before enabling and the disks S-Imager made read-only are restored. If you try to exit S-Imager while it is still enabled, you are asked whether to disable it.

Notes:

- An offline disk has no mounted volume and no drive letter, but S-Imager can still acquire the whole disk read-only (measured 2026-10-23; BitLocker is shown by the signature at the start of each partition). Volume acquisition and BitLocker recovery-key capture are not possible because no volume is visible.
- A disk that is not connected when disabling stays read-only and is listed in a message and below the list. Connect it, select it and press "Release the selected device". The same button also brings a destination disk online that the new-disk policy took offline (you are asked to confirm that it is not evidence).
- The settings before enabling are recorded in `SImagerPreviousWriteProtect` and `SImagerPreviousSanPolicy` under the `StorageDevicePolicies` key; the disks S-Imager made read-only (instance ID, USB device instance ID, previous state) in `SImagerReadOnlyDisks`.
- If another tool had already enabled it, it is shown as "enabled", and "Disable" sets it to 0.
- A USB SSD on a UAS bridge (an NVMe SSD in a Realtek RTL9210 enclosure) stayed "Writable" with `WriteProtect`, but became "not allowed" with the per-disk offline + read-only state, which survived re-plugging (measured 2026-10-23). Connected as a never-seen disk (reproduced by removing this PC's record of it), it also came up offline and read-only through the new-disk policy alone.
- The state is recorded in "Write protection state" of the confirmation before starting the acquisition and in the acquisition log (TXT: [Source]; JSON: `spec.source.write_state.usb_write_blocker`). It is recorded by whether it actually takes effect on the source ("the source is write-protected", "the source is still writable", "does not apply: the source is not connected over USB"), and re-checked against the source when the acquisition starts. If it is enabled but the source is still writable, a "notice" row appears in the safety check (the source is opened read-only, so the start is not blocked). This applies to physical and rescue acquisition.
- This is write protection in software and not equivalent to a hardware write blocker.
- For a USB-connected source, the USB device instance ID (e.g. `USB\VID_0BDA&PID_9210\MSFT30012938051AA3`), VID / PID, USB serial (as recorded by Windows), the name reported by the device, the connection position (port, hub) and the driver are recorded in the source details and in the acquisition log (TXT: [Source]; JSON: `spec.source.usb`). A USB serial containing `&` was derived by Windows from the connection position because the device reports none; it is not unique to the device. Logical acquisition records the same items when a source path is on a USB-connected disk (TXT: [Source]; JSON: `media.sources[].usb_devices`).

### 11.1 Automount

"Automount" on the same tab switches whether Windows automatically mounts the volumes of newly connected devices (the same setting as `mountvol /N` / `mountvol /E` and diskpart `automount disable` / `automount enable`). It applies to new volumes on every connection type, not only USB. However, **removable media such as USB flash drives are not covered**: even when automount is disabled and the records are deleted, Windows mounts them and assigns drive letters (Microsoft's documentation says removable media are always mounted automatically, and a USB flash drive was confirmed to be mounted (2026-10-27)). USB-connected external HDDs and SSDs are normally not removable media, so they are covered. S-Imager must be running as administrator.

1. Connect the device you will use as the destination first.
2. Press "Disable automount" and check that the state shows "disabled" (green).
3. With the source still disconnected, press "Forget the drive letters of disconnected devices" (the same as `mountvol /R` and diskpart `automount scrub`). A source that has been connected to this PC before is then treated as a new device and gets no drive letter.
4. Connect the source. New volumes get no drive letter, which reduces the chances that Explorer, search indexing, antivirus software and so on open the source. Selecting the source (a physical disk, or a volume without a drive letter) works as usual.
5. When the acquisition is finished, press "Re-enable automount". If you try to exit S-Imager while it is still disabled by S-Imager, you are asked whether to re-enable it (not when it was already disabled before S-Imager started).

Notes:

- The setting remains after a restart (registry `NoAutoMount` in `HKLM\SYSTEM\CurrentControlSet\Services\mountmgr`).
- Devices that have been connected to this PC before get the same drive letters as before, because Windows remembers them in the registry `HKLM\SYSTEM\MountedDevices`. The button in step 3 deletes the records of devices that are not connected now from there. The records of connected devices are kept.
- After the records are deleted, external disks you use regularly may also get a different drive letter the next time they are connected. The drive letters forgotten are shown after pressing the button. Nothing is written to any disk.
- This is not write protection. It does not prevent the file system from opening the source, so to prevent writes use the USB write blocker or a hardware write blocker as well.
- The state is recorded in "Write protection state" of the confirmation before starting the acquisition and in the acquisition log (TXT: [Source]; JSON: `spec.source.write_state.automount`). The state recorded is the state at the time the source was selected. When it is disabled but the source is removable media, "disabled; however, the source is removable media (a USB flash drive, etc.), so Windows mounts it regardless of this setting" is recorded.
- When S-Imager is not running as administrator, the state is shown from the registry value (it cannot be switched).
- For checking the behaviour there is `tools\automount_admin_check.bat` (run as administrator). It creates a small test VHD, checks that it gets no drive letter while automount is disabled, that it does get one while disabled if its drive letter is still remembered, and that it gets none after the records are deleted, then restores the previous state and deletes the VHD (the deleted records of other devices are written back).

### 11.2 Read denial for USB flash drives

Removable media such as USB flash drives and SD cards are mounted even when automount is disabled. To prevent this, press "Turn on read denial for USB flash drives" in the same "Automount" group. It is the same setting as the group policy "Removable Disks: Deny read access" (registry `HKLM\SOFTWARE\Policies\Microsoft\Windows\RemovableStorageDevices\{53f5630d-b6bf-11d0-94f2-00a0c91efb8b}`, value `Deny_Read`). S-Imager must be running as administrator.

1. Make sure no USB flash drive is needed as the destination or to load recovery keys (they cannot be used while it is on).
2. Press "Turn on read denial for USB flash drives" and answer "Yes". Check that the state shows "On" (green).
3. Connect the source USB flash drive. If it is already connected, unplug it and plug it in again (devices already connected are not affected until then).
4. It gets no drive letter and cannot be opened in Explorer. Acquire it by selecting its PhysicalDrive in the physical disk list.
5. When the acquisition is finished, press "Undo read denial" and unplug and plug in the USB flash drive. If you try to exit S-Imager while S-Imager has it turned on, it asks whether to undo it (it does not ask if it was turned on by something other than S-Imager).

Notes:

- Checked on 2026-10-27 with Windows 11 Pro and a USB flash drive: nothing changed right after turning it on; after re-plugging, the drive got no drive letter, and the physical disk (`\\.\PhysicalDrive3`) could be read the way S-Imager reads (read-only handle). After undoing it and re-plugging, the drive letter came back.
- The setting remains after a restart. Undoing it restores the value from before S-Imager turned it on (if it was not configured, the value and the keys are removed). The previous value is kept in `SImagerPreviousDenyRead` under `HKLM\SYSTEM\CurrentControlSet\Control\StorageDevicePolicies`.
- This setting does not prevent writes. To prevent writes, use the USB write blocker or a hardware write blocker as well.
- If the organization's group policy sets the same item, a group policy refresh may overwrite it.
- The state is recorded in "Write protection state" of the confirmation before starting the acquisition and in the acquisition log (TXT: [Source]; JSON: `spec.source.write_state.removable_deny_read`).
- For checking it by hand there is `tools\removable_policy\removable_policy_check.bat` (see `使い方.txt` in the same folder).

### 11.3 Putting Windows settings back

"Put Windows settings back…" at the top right lists the Windows settings S-Imager changed and left changed, and puts back the checked ones.

| Setting | Listed when |
|---|---|
| USB write blocker | S-Imager turned it on and it is still on |
| USB disks made read-only | Disks made read-only on the Write protection tab are still read-only (while the write blocker is on, the disk names are shown on the write blocker row and put back with it) |
| How new disks are brought online (SAN policy) | Only the value the write blocker changed is left (for example, when turning it off did not finish) |
| Read denial for USB flash drives | S-Imager turned it on and it is still on |
| Windows read timeout | Changed on the rescue acquisition screen and not put back (putting it back takes effect after Windows restarts) |
| Automount | S-Imager turned it off and it is still off |
| Optimize Drives (trim) | An acquisition did not end normally and scheduled runs are still stopped |
| Memory acquisition driver | An acquisition did not end normally and the service is still registered |

- When a setting is left over because an acquisition did not end normally (how new disks are brought online, Optimize Drives, the memory acquisition driver), the list opens at start-up, with those settings checked.
- USB disks are made read-only only with the button on the Write protection tab, never by an acquisition. They may be evidence disks kept protected on purpose, so the list does not open for them at start-up and they are not checked.
- Settings switched on screen may have been left on purpose, so the list does not open for them at start-up; the button shows "N setting(s) not put back…" in orange instead, and they are not checked.
- Opening the list changes nothing. Putting settings back needs S-Imager to run as administrator. A setting that could not be put back is shown with the reason.
- The list is made from the "value before the change" each feature records (the `StorageDevicePolicies` key and others).

## 12. Display language (Japanese / English)

The language selector at the top right of the window offers "自動 / Auto", "日本語" (Japanese) and "English".

- "Auto" (default) shows Japanese when the Windows display language is Japanese, and English otherwise.
- The selected language takes effect at the next start (the display never changes during an acquisition). The setting is saved in `settings\settings.json` (`language`) in the work folder.
- To fix the language for an organization, write e.g. `"language": "en"` in `org_settings.json` (chapter 9).
- The acquisition log (TXT) and the messages during acquisition are written in **the display language in use at acquisition time**. The item names and status codes of the JSON log (`COMPLETE`, `PASS` and so on) are the same in every language, and the language used is recorded as `language` (`"ja"` / `"en"`).
- Logs of acquisitions in Japanese are the same as before the language switch was introduced.
- Click "© 2026 msuic" at the top right of the window to see the version, the copyright holder and the license.

## 13. Restore / Clone (image to disk, disk to disk)

The "Restore / Clone" tab writes an evidence image back to another physical disk, sector by sector (restore). When you choose a disk as the source, it copies directly from disk to disk (D2D). S-Imager must run as administrator. **This is the only feature in which S-Imager writes to a disk.**


1. Under "Source", choose an image file (E01 / Ex01 / AFF4 / RAW / VHD / VHDX; for split RAW, the first `.001`) or a disk. A source disk is opened read-only.
2. Choose the target in the "Target disk" list. The following disks are greyed out and cannot be selected; the "Status" column gives the reason:
   - the disk that contains Windows
   - the source disk
   - write-protected disks (including those blocked by the USB Write Blocker)
   - the disk that holds the image, logs or work folder
   - disks smaller than the source
   - disks with a different sector size from the source
3. If needed, select "Fill the area after the source with zeros". Otherwise, when the target is larger than the source, the previous data remains in the area after it (only the last 1 MiB is erased).
4. If needed, select "Read the whole source before writing to check it (takes longer)" (off by default). If any part cannot be read or the hash recorded in the image does not match, it stops without writing to the target.
5. Click "Start writing" and type the target disk number in the confirmation, which also shows the number of source files and the media size. If the number does not match, nothing is written.

Writing happens in this order:

1. Before the target is touched, the structure of the source (all segment files / AFF4 volumes present) is checked and its first and last blocks are read. If they cannot be read, nothing is written to the target. With the check in step 4, the whole source is read here.
2. At the start, S-Imager checks again, by serial number, size, partition layout and so on, that the disk is the one you selected. If not, nothing is written.
3. The volumes on the target are locked and dismounted. If one cannot be dismounted because files are open, nothing is written.
4. The first 4 MiB and the last 1 MiB of the target are set to zero.
5. Everything except the start is written, and the start (partition table) is written last. If writing is cancelled or fails, the start stays zero, so Windows sees an uninitialized disk and does not mount its contents.
6. After writing, the same disk is read back and MD5 / SHA-256 are compared ("Read back after writing and compare the hashes", on by default). The hashes stored in an E01 and similar images are compared as well.
7. Windows is asked to read the partition table again.

Result colour: green when the read-back matches and the source matches its record. When the source read while writing does not match the hash recorded in the image, the result is red, "Restored, input mismatch", even though the target was written (the log's "Input check" says FAIL and which hash differed).

Speed:

- Up to 8 write and read-back I/Os are issued at the same time.
- E01 / Ex01 are decompressed by 4 readers in parallel; RAW, VHD, VHDX and a source disk are read by 2 (or by as many as there are CPUs, if fewer).
- MD5 and SHA-256 are computed in separate threads.
- Write-through on every write is not used. Instead, the device cache is flushed three times to keep the order:
  - after the first zero writes
  - before writing the start
  - at the end
- The processing limit is about 700 MiB/s on the development PC (MD5 is the slowest part). Normally the speed is set by the target or source disk.

Logs: `restore_PhysicalDrive<number>_<date>.log.txt` / `.log.json` (D2D: `d2d_…`) are written to the log folder. They record:

- the identity of the source and the target
- the partitions before writing
- the locked volumes
- the written range
- the check result

If the log folder is on the target disk or on the source disk, nothing is written and no log is created.

Notes:

- After writing, Windows may write to the target volumes itself once it recognizes and mounts them (index, recycle bin, volume information, etc.). The check values are taken right after writing.
- In D2D, an unreadable sector on the source stops the copy. Make an image of a damaged medium with Rescue acquisition first, then restore that image.
- Bad ranges recorded in an image (zero-filled parts) are written as zeros.
- If the disk of the running Windows is the source, its contents change while it is copied, so the copy is not a single point in time (shown as a notice in the pre-checks).
- When a GPT disk is restored to a larger target, the GPT backup header is written at the end of the source, not at the end of the target disk. Windows uses the disk as it is, but some tools warn that the backup header is not at the end.

## 14. Enhanced read (pass-through) in Rescue acquisition

With "Enhanced read (pass-through)" in Rescue acquisition, READ commands (SCSI READ(16)) are sent to the drive directly instead of the Windows read (ReadFile). It shortens the time a damaged HDD stalls at one bad spot. It is off by default.

| Setting | What it does |
|---|---|
| Read through pass-through | A time limit per command (10 s by default). The error the drive returns (sense data, e.g. `SCSI 03/11/00` = unrecovered read error) is recorded in the log sections [Unreadable ranges] and [Enhanced read (pass-through)] |
| Set the HDD internal read-retry time limit (SCT ERC) | Limits how long the HDD keeps retrying internally (2.0 s by default). Only the volatile setting (reverts at power-off) is used, and the original value is restored each time reading ends. Nothing is changed on drives whose value cannot be read or that do not support it (most desktop HDDs) |

Behaviour:

- At the start, the capacity seen through pass-through and the first, middle and last sectors are compared with the normal read. On connections where they differ or the commands do not pass (card readers, some USB bridges, etc.) the normal read is used (the reason is logged).
- With automatic resume after a disconnection, the check is repeated and SCT ERC is set again after each reconnection (it reverts when power is lost).
- Which method was used is logged for each run. The result screen also shows whether enhanced read was used and whether SCT ERC was set and restored: yellow when it could not be used or was not set, red when SCT ERC could not be restored.

Notes:

- Windows accepts pass-through commands only on a handle with write access, so with this feature the source is opened with a **write-capable handle**. Only read (READ CAPACITY, READ), identification (INQUIRY, IDENTIFY) and SCT ERC "return current" / "set current (volatile)" are sent; any other command is stopped by the program before it is sent. Even so, "opened with a read-only handle" can no longer be relied on as write protection, so this is shown in the safety check, in the confirmation before starting, and in the log.
- A hardware write blocker or the write protection of the "USB Write Blocker" tab may prevent opening with a write-capable handle. The normal read is then used.
- A very short time limit per command can make Windows reset the device, and USB media may then disconnect.
- If SCT ERC cannot be restored (for example after a disconnection), this is logged. The original value returns at power-off.
- When a USB-attached HDD (not removable and not known to be an SSD) is selected, the source box shows a note that a direct SATA connection is less likely to disconnect when the drive hangs, records the drive's errors as they are, and lets the SCT ERC command reach the drive more easily. Acquisition also works over USB.
- S-Imager must run as administrator. The effect on real failing media has not been verified (see Known limitations).

## 15. Direct sector reading in logical acquisition and the record at the start

Logical acquisition reads the source volume's sectors directly (read only), parses the file system itself (The Sleuth Kit), and takes the folder listings and the file contents from there. Neither the content nor the listings are read through the Windows file functions, so **the access times on the source do not change**. Files in use by Windows (registry hives, pagefile.sys, an open PST and so on) can also be acquired.

Applies to NTFS, FAT and exFAT volumes (an unlocked BitLocker volume is read as decrypted by Windows). S-Imager must run as administrator. ReFS, network shares, and runs without administrator rights are read through Windows as before (the reason is logged).

### Flow

1. **Record at the start (NTFS)**: the volume's `$MFT` is first copied to a temporary file at the destination (`<name>.1.mft.tmp`, deleted at the end). `$MFT` (this copy), `$LogFile` and `$Extend\$UsnJrnl:$J` are then stored in the container. The leading sparse (empty) part of `$UsnJrnl:$J` is left out, and the number of bytes left out is written to the manifest.
2. **Acquisition**: listings and contents come directly from the sectors. Windows is asked only for attributes (times, owner, ACL, list of ADS and so on); measured: these queries do not change access times.
3. **Cross-check**: for each file, the times on disk at the start and the `$FILE_NAME` times are looked up in the copy from step 1. Files that change during acquisition are marked "changed during acquisition" as before.

### Files read through Windows

The data on disk of the following files is not their content as such, so they are read through Windows. The manifest's "Read path" column shows "Through Windows", and "Reason / note for the read path" gives the reason. The log counts them per reason.

- EFS-encrypted files (the content decrypted by Windows is read)
- WOF-compressed files (common for Windows system files; the content expanded by Windows is read). Windows hides the WOF mark (reparse point) from the attributes, so it is recognized from the `$REPARSE_POINT` on disk
- Deduplicated files (Windows Server)
- Files whose record on disk differs from what Windows shows (a change Windows has not yet written out, or a change after listing)

Reading through Windows may update the access time, depending on the PC's setting. The value before the update is recorded before reading. The log section [Direct sector reading and the record at the start] records this PC's setting (`NtfsDisableLastAccessUpdate`).

### New manifest columns

| Column | Content |
|---|---|
| Read path | Direct sector read / Through Windows |
| Reason / note for the read path | Why a file was read through Windows, the sparse part left out of `$UsnJrnl:$J`, and so on |
| MFT record | `record number-sequence number` |
| Created / Modified / Accessed / ChangeTime on disk at the start | NTFS: `$STANDARD_INFORMATION` in the saved `$MFT`. FAT and exFAT: the directory entry (converted to UTC by The Sleuth Kit) |
| `$FILE_NAME` created / modified / accessed / ChangeTime | `$FILE_NAME` (the Win32 name) in the saved `$MFT` |
| Note on the record at the start | Created or recreated after the start, the `$MFT` record was being written, and so on |

The existing "Created" to "ChangeTime" columns are the values Windows shows (from the attribute query).

### Notes

- Even with many files, the `$MFT` is copied once per volume and each file's times are looked up in that copy. The destination needs room for the `$MFT` (hundreds of MB to several GB) as a temporary file and in the container.
- Direct reading takes time once per volume for the `$MFT` copy and for loading the folder structure (The Sleuth Kit reads the whole `$MFT`). On the development PC's C: (`$MFT` 4.3 GB) this was 1 to 2 minutes even for a few files. Reading each file is fast: 1,500 small files not in the Windows cache took 0.6 s directly and 27 s through Windows.
- When a whole drive is the source, `System Volume Information` (including shadow copy difference data), `pagefile.sys`, `hiberfil.sys` and so on are acquired too (through Windows they could not be read because they are in use or access is denied).
- To check on the real C: drive, run `tools\logical_direct_admin_check.bat` as administrator. It acquires a test folder and the logged-on user's `NTUSER.DAT`, and deletes the test folder and the acquired container when it is done.

[FAQ](FAQ.en.md) · [Back to downloads](../README.en.md)
