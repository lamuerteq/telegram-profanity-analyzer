@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
    set "PY=py -3"
) else (
    set "PY=python"
)

echo [1/3] Проверяю тесты...
%PY% -m unittest discover -s tests
if errorlevel 1 goto :fail

echo [2/3] Устанавливаю PyInstaller...
%PY% -m pip install --upgrade pyinstaller
if errorlevel 1 goto :fail

echo [3/3] Собираю TelegramProfanityAnalyzer.exe...
%PY% -m PyInstaller --noconfirm --clean --onefile --console --name TelegramProfanityAnalyzer main.py
if errorlevel 1 goto :fail

echo.
echo Готово: dist\TelegramProfanityAnalyzer.exe
exit /b 0

:fail
echo.
echo Ошибка сборки. Проверь сообщения выше.
pause
exit /b 1
