@echo off
rem Run as administrator (right click). Times each step of the direct logical read on C: (test folder only).
set "PY=%~dp0..\.venv\Scripts\python.exe"
"%PY%" "%~dp0logical_direct_profile.py" %*
