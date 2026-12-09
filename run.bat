@echo off
setlocal
cd /d "%~dp0"
title Kimiaran LIMS - Local Test

where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo [ERROR] Python 3 was not found on this computer.
  echo Install Python 3 from https://www.python.org/downloads/
  echo During installation, enable "Add python.exe to PATH", then run this file again.
  echo.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating local virtual environment...
  python -m venv .venv
  if errorlevel 1 (
    echo [ERROR] Could not create the virtual environment.
    pause
    exit /b 1
  )
)

if not exist ".venv\.deps-installed" (
  echo Installing required packages - first run only, needs internet...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo.
    echo [ERROR] Installing packages failed. Check the internet connection and try again.
    pause
    exit /b 1
  )
  echo ok> ".venv\.deps-installed"
)

if not exist ".env" (
  copy ".env.example" ".env" >nul
)

echo.
echo ============================================================
echo   Kimiaran LIMS is starting at:  http://127.0.0.1:8000
echo   Login: admin / admin  (change the password on first login)
echo   To stop the server: press Ctrl+C in this window.
echo ============================================================
echo.
start "" "http://127.0.0.1:8000"
".venv\Scripts\python.exe" server.py
echo.
echo Server stopped.
pause
