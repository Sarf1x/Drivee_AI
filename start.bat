@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv
  if errorlevel 1 python -m venv .venv
  if errorlevel 1 goto python_error
)

".venv\Scripts\python.exe" -c "import fastapi, uvicorn, pandas, numpy, dotenv, openai" >nul 2>nul
if errorlevel 1 (
  echo Устанавливаю зависимости проекта...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  if errorlevel 1 goto install_error
  ".venv\Scripts\python.exe" -m pip install -r backend\requirements.txt
  if errorlevel 1 goto install_error
)

if not defined DRIVEE_DATA_DIR (
  if exist "C:\Users\archi\Desktop\DriveeAI_data" (
    set "DRIVEE_DATA_DIR=C:\Users\archi\Desktop\DriveeAI_data"
  ) else (
    set "DRIVEE_DATA_DIR=%~dp0data"
  )
)

echo.
echo Каталог данных: %DRIVEE_DATA_DIR%
echo Drivee AI будет доступен по адресу http://127.0.0.1:8000
echo Проверка CSV: http://127.0.0.1:8000/api/simulator/diagnostics
echo Для остановки нажмите Ctrl+C.
echo.
".venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
pause
exit /b 0

:python_error
echo Не удалось создать виртуальное окружение. Установите Python 3.11 или новее.
pause
exit /b 1

:install_error
echo Не удалось установить зависимости. Проверьте интернет и установку Python.
pause
exit /b 1
