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

rem خواندن پورت از فایل .env ؛ اگر نبود 8000
set "APP_PORT="
for /f "usebackq tokens=1,* delims==" %%A in (`findstr /b /i "PORT=" ".env" 2^>nul`) do set "APP_PORT=%%B"
if not defined APP_PORT set "APP_PORT=8000"
set "APP_PORT=%APP_PORT: =%"

echo.
echo ============================================================
echo   Kimiaran LIMS is starting at:  http://127.0.0.1:%APP_PORT%
echo   Login: admin / admin  - change the password on first login
echo   To stop the server: press Ctrl+C in this window.
echo ============================================================
echo.
if not "%NO_BROWSER%"=="1" start "" "http://127.0.0.1:%APP_PORT%"
".venv\Scripts\python.exe" server.py
echo.
echo Server stopped.
pause
