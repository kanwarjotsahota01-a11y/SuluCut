@echo off
title SuluCut setup
cd /d "%~dp0"
set "PY="
for %%V in (3.12 3.13 3.11 3.10) do if not defined PY py -%%V -c "import sys" >nul 2>nul && set "PY=py -%%V"
if not defined PY python -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>nul && set "PY=python"
if defined PY goto run
echo.
echo  SuluCut needs Python 3.10 to 3.13, and it was not found on this computer.
choice /c YN /m " Install Python 3.12 now with winget, Microsoft's app installer"
if errorlevel 2 goto manual
winget install -e --id Python.Python.3.12 --scope user
echo.
echo  Python is installed. Close this window and double-click INSTALL-WINDOWS.bat once more.
pause
exit /b
:manual
echo  Get it from https://www.python.org/downloads/ (tick "Add python.exe to PATH"), then run this again.
pause
exit /b
:run
%PY% tools\setup_sulucut.py
pause
