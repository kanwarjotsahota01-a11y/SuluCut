@echo off
title SuluCut
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo  SuluCut is not set up yet. Double-click INSTALL-WINDOWS.bat first.
  pause
  exit /b
)
echo  Opening SuluCut... the first start can take a minute.
echo  To close SuluCut later: Settings, App, Quit.
".venv\Scripts\python.exe" -m studio.launch
if errorlevel 1 pause
