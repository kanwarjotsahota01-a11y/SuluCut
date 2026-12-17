@echo off
title SuluCut online
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo  SuluCut is not set up yet. Double-click INSTALL-WINDOWS.bat first.
  pause
  exit /b
)
".venv\Scripts\python.exe" -m studio.online
if errorlevel 1 pause
