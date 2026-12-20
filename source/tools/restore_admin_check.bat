@echo off
rem Run as administrator (right click). Writes only to two temporary VHDX files and deletes them.
set "PY=%~dp0..\.venv\Scripts\python.exe"
"%PY%" "%~dp0restore_admin_check.py" %*
pause
