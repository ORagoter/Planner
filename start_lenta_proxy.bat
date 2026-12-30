@echo off
setlocal
cd /d "%~dp0"

if not exist "%~dp0lenta_proxy.py" (
  echo ERROR: lenta_proxy.py was not found in this folder.
  echo Keep index.html, lenta_proxy.py and this BAT file together.
  echo Folder: %~dp0
  echo.
  pause
  exit /b 1
)

python "%~dp0lenta_proxy.py"
set "APP_EXIT=%ERRORLEVEL%"
echo.
echo Planner process exited with code %APP_EXIT%.
echo The console will stay open so you can read any error above.
pause
exit /b %APP_EXIT%
