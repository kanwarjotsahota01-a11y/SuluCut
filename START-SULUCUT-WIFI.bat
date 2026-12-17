@echo off
rem Run SuluCut so phones, tablets and other computers on the same Wi-Fi can open it in their browser.
rem Sign-in is off, so anyone on this Wi-Fi can use it (and your AI key). Use it on your home Wi-Fi only.
title SuluCut on your Wi-Fi
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo  SuluCut is not set up yet. Double-click INSTALL-WINDOWS.bat first.
  pause
  exit /b
)
if not defined SULUCUT_PORT set "SULUCUT_PORT=8765"
for /f "delims=" %%I in ('".venv\Scripts\python.exe" -c "import socket; s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(('10.255.255.255', 1)); print(s.getsockname()[0])"') do set "IP=%%I"
echo.
echo  On your phone or tablet (same Wi-Fi), open:   http://%IP%:%SULUCUT_PORT%
echo  On this computer:                             http://127.0.0.1:%SULUCUT_PORT%
echo  Windows may ask whether to allow Python on private networks: choose Allow.
echo  Anyone on this Wi-Fi can use it. Close this window to stop SuluCut.
echo.
set "SULUCUT_HOST=0.0.0.0"
set "PYTHONWARNINGS=ignore::DeprecationWarning"
".venv\Scripts\python.exe" -m studio.server
pause
