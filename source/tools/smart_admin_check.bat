@echo off
rem Run as administrator (right click). Reads only: SMART / NVMe health / TRIM of every physical disk.
set "PY=%~dp0..\.venv\Scripts\python.exe"
"%PY%" "%~dp0smart_admin_check.py" %*
pause
