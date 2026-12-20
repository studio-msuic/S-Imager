@echo off
rem Run as administrator (right click). Turns the USB write blocker on and off; re-plug the USB SSD twice. Not for evidence.
set "PY=%~dp0..\.venv\Scripts\python.exe"
"%PY%" "%~dp0usb_smart_writeblock_check.py" %*
pause
