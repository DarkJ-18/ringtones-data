@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] No se encontro el entorno virtual en .venv
    echo Por favor, ejecuta primero: instalar.bat
    pause
    exit /b 1
)

".venv\Scripts\python.exe" Scripts\limpiar_local.py
echo.
pause
exit /b
