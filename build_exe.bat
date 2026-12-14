@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ========================================================
echo Сборка автономного приложения EventPlanner.exe
echo ========================================================
echo.
echo Шаг 1/2: Установка зависимостей (matplotlib, pyinstaller)...
python -m pip install --upgrade matplotlib pyinstaller
if errorlevel 1 (
    echo.
    echo Ошибка установки пакетов. Проверьте подключение к интернету и наличие Python.
    pause
    exit /b 1
)

echo.
echo Шаг 2/2: Компиляция EventPlanner.exe (это займёт 1-2 минуты)...
python -m PyInstaller --noconfirm --onefile --windowed --name "EventPlanner" ^
  --add-data "schema.sql;." ^
  --add-data "seed_data.sql;." ^
  --hidden-import "matplotlib.backends.backend_tkagg" ^
  main.py

if errorlevel 1 (
    echo.
    echo Ошибка сборки EXE.
    pause
    exit /b 1
)

copy /Y "dist\EventPlanner.exe" "EventPlanner.exe" >nul
echo.
echo ========================================================
echo Готово! Файл EventPlanner.exe создан в папке проекта.
echo Его можно запускать двойным кликом на любом ПК с Windows
echo даже без установленного Python.
echo ========================================================
pause
