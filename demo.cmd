@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Run setup_windows.cmd first.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" -B run_demo.py
if errorlevel 1 pause
