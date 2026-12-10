@echo off
setlocal
cd /d "%~dp0"
title Kimiaran LIMS - Reset admin password

if exist ".venv\Scripts\python.exe" (
  set "PY=.venv\Scripts\python.exe"
) else (
  set "PY=python"
)

"%PY%" deploy\reset_admin.py %*
echo.
pause
