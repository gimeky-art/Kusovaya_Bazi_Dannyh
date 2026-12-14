@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo Проверка библиотек для EventPlanner...
python -c "import matplotlib" 2>nul
if errorlevel 1 (
    echo Устанавливаю matplotlib...
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo Ошибка установки! Убедитесь, что Python установлен и добавлен в PATH.
        pause
        exit /b 1
    )
)

echo Запуск EventPlanner...
where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw "%~dp0EventPlanner.pyw"
) else (
    start "" pyw "%~dp0EventPlanner.pyw"
)
exit /b 0
