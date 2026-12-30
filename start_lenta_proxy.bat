@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

set "SCRIPT=%~dp0lenta_proxy.py"
if not exist "%SCRIPT%" (
  echo [ОШИБКА] Не найден lenta_proxy.py.
  echo BAT и lenta_proxy.py должны лежать в одной папке.
  echo Папка: %~dp0
  goto :finish_error
)

where python >nul 2>nul
if errorlevel 1 (
  echo [ОШИБКА] Команда python не найдена в PATH.
  echo В PowerShell проверь: python --version
  goto :finish_error
)

python -c "import sys; print('Python:', sys.version.split()[0]); raise SystemExit(0 if sys.version_info >= (3,8) else 1)"
if errorlevel 1 (
  echo [ОШИБКА] Требуется Python 3.8 или новее.
  goto :finish_error
)

echo.
echo Запуск планировщика через python...
echo Если браузер не открылся, перейди на http://127.0.0.1:8765/
echo Окно останется открытым. Для остановки нажми Ctrl+C.
echo.
python "%SCRIPT%"
set "APP_EXIT=%ERRORLEVEL%"
echo.
if "%APP_EXIT%"=="0" (
  echo Локальный сервер остановлен.
) else (
  echo [ОШИБКА] Python завершился с кодом %APP_EXIT%.
)
echo.
pause
exit /b %APP_EXIT%

:finish_error
echo.
pause
exit /b 1
