@echo off
rem Run as administrator (right click). Makes the connected USB SSD offline and read-only for a while, then restores it. Not for evidence.
set "PY=%~dp0..\.venv\Scripts\python.exe"
"%PY%" "%~dp0disk_readonly_check.py" %*
pause
