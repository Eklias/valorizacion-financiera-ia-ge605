@echo off
setlocal
cd /d "%~dp0"

echo ====================================================================
echo   CSCO ^& IA Valuation Suite (GE605 FIIS-UNI)
echo ====================================================================
echo.

if exist ".venv\Scripts\python.exe" goto :run_app

echo [1/3] Entorno virtual no encontrado. Buscando Python 3...
set "PY_CMD="

where py >nul 2>&1
if not errorlevel 1 (
    py -3 --version >nul 2>&1
    if not errorlevel 1 set "PY_CMD=py -3"
)

if not defined PY_CMD (
    where python >nul 2>&1
    if not errorlevel 1 set "PY_CMD=python"
)

if not defined PY_CMD (
    echo.
    echo ERROR: No se encontro Python 3 en esta PC.
    echo Instala Python 3.10 o superior desde https://www.python.org/downloads/
    echo y marca la casilla "Add Python to PATH" durante la instalacion.
    echo.
    pause
    exit /b 1
)

echo [2/3] Creando entorno virtual .venv con %PY_CMD% (solo la primera vez)...
%PY_CMD% -m venv .venv
if errorlevel 1 (
    echo ERROR: No se pudo crear el entorno virtual .venv.
    pause
    exit /b 1
)

echo [3/3] Instalando dependencias desde requirements.txt...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: Fallo la instalacion de dependencias. Verifica tu conexion a Internet.
    pause
    exit /b 1
)
echo.

:run_app
echo Iniciando servidor en http://127.0.0.1:8000 ...
echo (NO cierres esta ventana mientras uses la app)
echo.
".venv\Scripts\python.exe" run_server.py
pause
