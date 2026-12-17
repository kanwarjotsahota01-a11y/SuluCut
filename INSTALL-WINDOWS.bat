@echo off
rem SuluCut setup for Windows. Double-click it, or run "INSTALL-WINDOWS.bat /auto" to answer yes to everything
rem (SuluCut-Setup.exe does that).
title SuluCut setup
cd /d "%~dp0"
set "AUTO="
if /i "%~1"=="/auto" set "AUTO=1"

call :findpy
if defined PY goto run

echo.
echo  SuluCut needs Python 3.10 to 3.13, and it was not found on this computer.
if defined AUTO goto getpy
choice /c YN /m " Install Python 3.12 now with winget, Microsoft's app installer"
if errorlevel 2 goto manual
:getpy
where winget >nul 2>nul
if errorlevel 1 goto manual
echo  Installing Python 3.12 (a minute or two)...
winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
call :findpy
if defined PY goto run
echo.
echo  Python is installed. Close this window and double-click INSTALL-WINDOWS.bat once more.
if not defined AUTO pause
exit /b 1

:manual
echo  Get Python 3.12 from https://www.python.org/downloads/ (tick "Add python.exe to PATH"), then run this again.
if not defined AUTO pause
exit /b 1

:run
if defined AUTO (
  %PY% tools\setup_sulucut.py --yes
) else (
  %PY% tools\setup_sulucut.py
)
set "RESULT=%errorlevel%"
if not defined AUTO pause
exit /b %RESULT%

:findpy
set "PY="
for %%V in (3.12 3.13 3.11 3.10) do if not defined PY py -%%V -c "import sys" >nul 2>nul && set "PY=py -%%V"
if not defined PY python -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>nul && set "PY=python"
rem a Python winget has just put in place is not on this window's PATH yet: look where it goes
for %%V in (312 313 311 310) do if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" set "PY="%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe""
exit /b 0
