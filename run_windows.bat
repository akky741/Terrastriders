@echo off
setlocal
cd /d "%~dp0"
title TerraStriders - Automatic Setup

echo ========================================
echo       TerraStriders automatic setup
echo ========================================
echo.

if not exist ".env" (
    if not exist ".env.example" (
        echo ERROR: .env.example is missing.
        echo Please extract the complete project ZIP and run this file again.
        pause
        exit /b 1
    )
    copy /Y ".env.example" ".env" >nul
    if errorlevel 1 (
        echo ERROR: Could not create .env.
        pause
        exit /b 1
    )
    echo Created .env automatically from .env.example.
) else (
    echo Existing .env found. Keeping your current settings.
)

echo.
where py >nul 2>nul
if errorlevel 1 (
    echo ERROR: Python launcher 'py' was not found.
    echo Install Python 3.11 or newer and select "Add Python to PATH".
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating Python virtual environment...
    py -3 -m venv .venv
    if errorlevel 1 goto :failed
)

echo Installing or updating required packages...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :failed

echo.
echo Starting TerraStriders...
echo Open http://127.0.0.1:5000 in your browser.
echo Press Ctrl+C to stop the server.
echo.
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto :failed
exit /b 0

:failed
echo.
echo SETUP ERROR: A step failed. Read the message above, then try again.
pause
exit /b 1
