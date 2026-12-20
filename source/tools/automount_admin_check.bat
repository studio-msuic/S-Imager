@echo off
rem Run as administrator (right click). Creates and deletes a small test VHD.
set "PY=%~dp0..\.venv\Scripts\python.exe"
"%PY%" "%~dp0automount_admin_check.py" %*
pause
