@echo off
REM TS.48 eSIM Profile Inspector - desktop GUI (optional; same app as the browser GUI)
cd /d "%~dp0"

python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python 3.9 or later is not installed or not in PATH.
    echo Install it from https://www.python.org/ and tick "Add python.exe to PATH".
    pause
    exit /b 1
)

python -c "import openpyxl, docx, pptx, serial, click" >nul 2>&1
if errorlevel 1 (
    echo Installing dependencies...
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo ERROR: Failed to install dependencies. Run: pip install -r requirements.txt
        pause
        exit /b 1
    )
)

python -m src.gui
if errorlevel 1 (
    echo.
    echo The application exited with error code %ERRORLEVEL%
    pause
)
