@echo off
setlocal
cd /d "%~dp0"
if exist ".env" (
  echo .env already exists. Existing settings were not changed.
) else if exist ".env.example" (
  copy /Y ".env.example" ".env" >nul
  if errorlevel 1 (echo ERROR: Could not create .env.) else (echo SUCCESS: .env created.)
) else (
  echo ERROR: .env.example not found. Extract the complete ZIP first.
)
echo.
echo In VS Code, press Ctrl+Shift+P and choose Developer: Reload Window if the file is not visible.
pause
