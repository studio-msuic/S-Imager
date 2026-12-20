@echo off
rem Run as administrator (right click). Use a USB memory that is not evidence.
set "PY=%~dp0..\.venv\Scripts\python.exe"
"%PY%" "%~dp0usb_writeblock_admin_check.py" %*
pause
