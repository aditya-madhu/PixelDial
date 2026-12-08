@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if exist ".venv\Scripts\python.exe" goto dependencies
py -3.12 -c "import sys" >nul 2>&1
if not errorlevel 1 (
    py -3.12 -m venv .venv
    goto checkenv
)
py -3.11 -c "import sys" >nul 2>&1
if not errorlevel 1 (
    py -3.11 -m venv .venv
    goto checkenv
)
python -c "import sys; sys.exit(sys.version_info[:2] not in [(3,11),(3,12)])" >nul 2>&1
if errorlevel 1 goto missing
python -m venv .venv
:checkenv
if errorlevel 1 goto failed
:dependencies
".venv\Scripts\python.exe" -c "import flask, PIL, numpy" >nul 2>&1
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto failed
exit /b 0
:missing
echo Install 64-bit Python 3.11 or 3.12 with its launcher or add Python to PATH.
goto stop
:failed
echo PixelDial could not start. See the error above.
:stop
pause
exit /b 1
