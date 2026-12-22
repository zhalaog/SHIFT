@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -B main_shift_app.py
) else (
  echo Run setup_windows.cmd first.
  pause
  exit /b 1
)
if errorlevel 1 pause
