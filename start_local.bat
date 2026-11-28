@echo off
setlocal
chcp 65001 >nul 2>&1
title Visual ESMS - Servidor Local (Instalacion y Arranque Automatico)

cd /d "%~dp0"

echo ==============================================================================
echo        INICIANDO VISUAL ESMS EN ENTORNO LOCAL (ARRANQUE 1-CLIC)
echo ==============================================================================
echo  [i] Este asistente comprueba Python, instala las librerias que falten y
echo      abre automaticamente Visual ESMS en tu navegador.
echo ==============================================================================
echo.

:: ============================================================================
:: PASO 1: Detectar o crear entorno virtual (.venv) y validar Python 3.10+
:: ============================================================================
echo [1/3] Comprobando Python y entorno virtual...
set "PYTHON_EXE="

if exist ".venv\Scripts\python.exe" (
    echo   [OK] Entorno virtual detectado en .venv
    set "PYTHON_EXE=.venv\Scripts\python.exe"
    goto :check_deps
)
if exist "venv\Scripts\python.exe" (
    echo   [OK] Entorno virtual detectado en venv
    set "PYTHON_EXE=venv\Scripts\python.exe"
    goto :check_deps
)

:: Buscar Python instalado en el sistema (python o py -3)
set "SYS_PYTHON="
where python >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
    if %ERRORLEVEL% EQU 0 set "SYS_PYTHON=python"
)

if "%SYS_PYTHON%"=="" (
    where py >nul 2>&1
    if %ERRORLEVEL% EQU 0 (
        py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
        if %ERRORLEVEL% EQU 0 set "SYS_PYTHON=py -3"
    )
)

if "%SYS_PYTHON%"=="" (
    echo.
    echo   [X] No se encontro Python 3.10 o superior instalado en este equipo.
    echo   [i] Descargalo gratis en: https://www.python.org/downloads/
    echo   [i] IMPORTANTE: Durante la instalacion marca la casilla "Add Python to PATH".
    echo.
    pause
    exit /b 1
)

echo   [>] Primera ejecucion: creando entorno virtual aislado en .venv...
%SYS_PYTHON% -m venv .venv
if exist ".venv\Scripts\python.exe" (
    echo   [OK] Entorno virtual .venv creado correctamente.
    set "PYTHON_EXE=.venv\Scripts\python.exe"
) else (
    echo   [!] No se pudo crear .venv; continuando con Python del sistema.
    set "PYTHON_EXE=%SYS_PYTHON%"
)

:: ============================================================================
:: PASO 2: Validar e instalar automaticamente todas las librerias necesarias
:: ============================================================================
:check_deps
echo.
echo [2/3] Validando librerias necesarias (requirements.txt)...
if "%PYTHON_EXE%"=="py -3" (
    py -3 run_local.py --check-deps
) else (
    "%PYTHON_EXE%" run_local.py --check-deps
)

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo   [X] No se pudieron validar o instalar las librerias necesarias.
    echo   [i] Revisa tu conexion a internet o ejecuta manualmente:
    echo       pip install -r requirements.txt
    echo.
    pause
    exit /b 1
)

:: ============================================================================
:: PASO 3: Lanzar el servidor web local
:: ============================================================================
echo.
echo [3/3] Iniciando Visual ESMS...
if "%PYTHON_EXE%"=="py -3" (
    py -3 run_local.py %*
) else (
    "%PYTHON_EXE%" run_local.py %*
)

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [!] Hubo un error al ejecutar la aplicacion.
    pause
)

endlocal
