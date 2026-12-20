@echo off
rem Run as administrator (right click).
rem Re-registers Windows' own "pmem" service (Microsoft persistent memory disk driver) with the values of
rem C:\Windows\INF\pmem.inf, after an old WinPmem-based build deleted it.  Nothing is done if it already exists.
sc.exe query pmem >nul 2>&1
if %errorlevel%==0 (
  echo pmem service already exists. Nothing to do.
  sc.exe qc pmem
  pause
  exit /b 0
)
if not exist "%SystemRoot%\System32\drivers\pmem.sys" (
  echo %SystemRoot%\System32\drivers\pmem.sys not found. Stopped.
  pause
  exit /b 1
)
sc.exe create pmem type= kernel start= boot error= normal binPath= System32\drivers\pmem.sys DisplayName= "@pmem.inf,%%pmem.SvcDesc%%;Microsoft persistent memory disk driver"
if errorlevel 1 (
  echo sc create failed. Run as administrator.
  pause
  exit /b 1
)
reg.exe add "HKLM\SYSTEM\CurrentControlSet\Services\pmem" /v Owners /t REG_MULTI_SZ /d pmem.inf /f
echo.
reg.exe query "HKLM\SYSTEM\CurrentControlSet\Services\pmem"
echo Done.
pause
