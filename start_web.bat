@echo off
REM TS.48 eSIM Profile Inspector - browser GUI on http://127.0.0.1:48148/
cd /d "%~dp0"

python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python 3.9 or later is not installed or not in PATH.
    pause
    exit /b 1
)

python -c "import openpyxl, docx, pptx, serial" >nul 2>&1
if errorlevel 1 (
    echo Installing dependencies...
    python -m pip install -r requirements.txt
)

python -m src.cli serve %*
pause
