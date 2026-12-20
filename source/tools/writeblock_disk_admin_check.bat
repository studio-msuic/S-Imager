@echo off
rem Run as administrator (right click). Tests the reworked USB write blocker on the connected USB disk, then restores everything. Not for evidence.
set "PY=%~dp0..\.venv\Scripts\python.exe"
"%PY%" "%~dp0writeblock_disk_admin_check.py" %*
pause
