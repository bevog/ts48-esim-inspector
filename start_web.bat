@echo off
REM Compatibility wrapper — same as start.bat (one-app browser GUI)
cd /d "%~dp0"
call "%~dp0start.bat" %*
