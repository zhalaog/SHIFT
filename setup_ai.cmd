@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Run setup_windows.cmd first.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" -B setup_ai.py
if errorlevel 1 (
 echo Could not install the optional model. Check internet and free space.
 pause
 exit /b 1
)
pause
