@echo off
rem Run as administrator (right click). Pass-through read check on a NON-evidence, non-system disk.
set "PY=%~dp0..\.venv\Scripts\python.exe"
"%PY%" "%~dp0passthrough_admin_check.py" %*
pause
