@echo off
rem Run as administrator (right click). Direct (sector-level) logical acquisition check on C: (test folder only).
set "PY=%~dp0..\.venv\Scripts\python.exe"
"%PY%" "%~dp0logical_direct_admin_check.py" %*
