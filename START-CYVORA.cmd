@echo off
setlocal
cd /d "%~dp0"
title CYVORA Part 6 - Local Development
echo.
echo ======================================================
echo   CYVORA - PART 6 - Final Integrated Release
echo ======================================================
echo.

if not exist "requirements.txt" goto wrongfolder
if not exist "app\main.py" goto wrongfolder

if exist ".venv\Scripts\python.exe" goto checkversion
echo [1/4] Creating Python 3.12 virtual environment...
py -3.12 -c "import sys; print(sys.version)" >nul 2>&1
if not errorlevel 1 (
    py -3.12 -m venv ".venv"
    if errorlevel 1 goto fail
    goto checkversion
)
python -c "import sys; sys.exit(0 if sys.version_info[:2] == (3,12) else 1)" >nul 2>&1
if errorlevel 1 goto missingpython
python -m venv ".venv"
if errorlevel 1 goto fail

:checkversion
".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info[:2] == (3,12) else 1)"
if errorlevel 1 goto wrongversion

echo [2/4] Installing all project and test requirements...
if not exist "wheelhouse\SHA256SUMS.txt" goto online
".venv\Scripts\python.exe" -c "import sys, platform, struct; sys.exit(0 if sys.platform == 'win32' and platform.machine().lower() in ('amd64','x86_64') and struct.calcsize('P') == 8 else 1)"
if errorlevel 1 goto online
echo Using the bundled Windows x64 Python 3.12 packages without internet.
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --no-index --find-links="wheelhouse" -r "requirements.txt"
if not errorlevel 1 goto configure
echo The offline installation did not finish. Trying the normal package index...

:online
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r "requirements.txt"
if errorlevel 1 goto fail

:configure
echo [3/4] Preparing local configuration...
if not exist ".env" copy ".env.example" ".env" >nul
if not exist ".env" goto fail
echo Existing configuration and database are preserved.
echo.
echo [4/4] Starting CYVORA on http://127.0.0.1:8000
echo Open the address in Chrome or Edge. Press Ctrl+C to stop.
echo.
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
if errorlevel 1 goto fail
endlocal
exit /b 0

:wrongfolder
echo The archive was not fully extracted. Open the extracted folder containing requirements.txt and app\main.py.
goto fail

:missingpython
echo Python 3.12 was not found. Install the Windows 64-bit Python 3.12 interpreter from python.org.
goto fail

:wrongversion
echo This .venv does not use Python 3.12. Use a new extracted folder with the Python 3.12 interpreter.
goto fail

:fail
echo.
echo CYVORA could not finish setup or start. Read the error above.
echo If port 8000 is already in use, stop the former server or run the manual port 8001 command from README.md.
pause
endlocal
exit /b 1
