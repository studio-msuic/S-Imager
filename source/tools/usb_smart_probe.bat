@echo off
rem Run as administrator (right click). Opens USB disks with read/write access and sends read-only NVMe commands. Do not use on evidence.
set "PY=%~dp0..\.venv\Scripts\python.exe"
"%PY%" "%~dp0usb_smart_probe.py" %*
pause
