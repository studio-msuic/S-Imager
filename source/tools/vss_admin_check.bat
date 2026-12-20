@echo off
rem Run as administrator (right click). Reads only; asks before creating a temporary shadow copy.
set "PY=%~dp0..\.venv\Scripts\python.exe"
"%PY%" "%~dp0vss_admin_check.py" %*
pause
