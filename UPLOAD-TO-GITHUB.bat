@echo off
title Upload SuluCut to GitHub
cd /d "%~dp0"
where git >nul 2>nul
if errorlevel 1 (
  echo  This needs Git, the free tool that sends files to GitHub.
  choice /c YN /m " Install Git now with winget, Microsoft's app installer"
  if errorlevel 2 exit /b
  winget install -e --id Git.Git
  echo  Git is installed. Close this window and double-click UPLOAD-TO-GITHUB.bat once more.
  pause
  exit /b
)
set "PY="
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY py -3 -c "import sys" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys" >nul 2>nul && set "PY=python"
if not defined PY (
  echo  Python was not found. Double-click INSTALL-WINDOWS.bat first.
  pause
  exit /b
)
%PY% tools\upload_to_github.py
pause
