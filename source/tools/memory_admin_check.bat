@echo off
rem Run as administrator (right click). Loads the memory driver briefly; writes no memory image.
set "PY=%~dp0..\.venv\Scripts\python.exe"
"%PY%" "%~dp0memory_admin_check.py" %*
pause
