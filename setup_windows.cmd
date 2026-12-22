@echo off
setlocal
pushd "%~dp0"
if exist ".venv\Scripts\python.exe" goto install
py -3.12 -m venv ".venv"
if errorlevel 1 goto failed
:install
".venv\Scripts\python.exe" -m pip install -r "requirements.txt"
if errorlevel 1 goto failed
echo Setup complete. Open this folder in PyCharm and select .venv\Scripts\python.exe.
popd
pause
exit /b 0
:failed
echo Setup failed. Check that Python 3.12 and the Windows Python launcher are installed.
popd
pause
exit /b 1
