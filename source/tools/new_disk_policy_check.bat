@echo off
rem Run as administrator (right click). Removes the USB disk record from this PC, re-detects it with the new-disk policy OfflineAll, then restores everything. Not for evidence.
set "PY=%~dp0..\.venv\Scripts\python.exe"
"%PY%" "%~dp0new_disk_policy_check.py" %*
pause
