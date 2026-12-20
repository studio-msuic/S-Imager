@echo off
rem Run removable_policy_check.ps1 (asks for administrator rights).
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0removable_policy_check.ps1"
