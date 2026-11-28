# Visual ESMS — Script de inicio 1-clic para PowerShell con validación automática de librerías
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
Set-Location $ScriptDir

Write-Host "==============================================================================" -ForegroundColor Cyan
Write-Host "         INICIANDO VISUAL ESMS EN ENTORNO LOCAL (ARRANQUE 1-CLIC)             " -ForegroundColor Cyan
Write-Host "==============================================================================" -ForegroundColor Cyan
Write-Host " [i] Este asistente comprueba Python, instala las librerias que falten y" -ForegroundColor Yellow
Write-Host "     abre automaticamente Visual ESMS en tu navegador." -ForegroundColor Yellow
Write-Host "==============================================================================" -ForegroundColor Cyan
Write-Host ""

# ============================================================================
# PASO 1: Detectar o crear entorno virtual (.venv) y validar Python 3.10+
# ============================================================================
Write-Host "[1/3] Comprobando Python y entorno virtual..." -ForegroundColor White

$PythonExe = $null
$PythonPrefixArgs = @()

if (Test-Path "$ScriptDir\.venv\Scripts\python.exe") {
    Write-Host "  [OK] Entorno virtual detectado: .venv" -ForegroundColor Green
    $PythonExe = "$ScriptDir\.venv\Scripts\python.exe"
} elseif (Test-Path "$ScriptDir\venv\Scripts\python.exe") {
    Write-Host "  [OK] Entorno virtual detectado: venv" -ForegroundColor Green
    $PythonExe = "$ScriptDir\venv\Scripts\python.exe"
} else {
    $SysExe = $null
    $SysArgs = @()

    if (Get-Command python -ErrorAction SilentlyContinue) {
        & python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) {
            $SysExe = "python"
        }
    }
    if (-not $SysExe -and (Get-Command py -ErrorAction SilentlyContinue)) {
        & py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) {
            $SysExe = "py"
            $SysArgs = @("-3")
        }
    }

    if (-not $SysExe) {
        Write-Host ""
        Write-Host "  [X] No se encontro Python 3.10 o superior instalado en este equipo." -ForegroundColor Red
        Write-Host "  [i] Descargalo gratis en: https://www.python.org/downloads/" -ForegroundColor Yellow
        Write-Host "  [i] IMPORTANTE: Durante la instalacion marca la casilla 'Add Python to PATH'." -ForegroundColor Yellow
        exit 1
    }

    Write-Host "  [>] Primera ejecucion: creando entorno virtual aislado en .venv..." -ForegroundColor Yellow
    & $SysExe @SysArgs -m venv "$ScriptDir\.venv"
    if (Test-Path "$ScriptDir\.venv\Scripts\python.exe") {
        Write-Host "  [OK] Entorno virtual .venv creado correctamente." -ForegroundColor Green
        $PythonExe = "$ScriptDir\.venv\Scripts\python.exe"
    } else {
        Write-Host "  [!] No se pudo crear .venv; continuando con Python del sistema." -ForegroundColor Yellow
        $PythonExe = $SysExe
        $PythonPrefixArgs = $SysArgs
    }
}

# ============================================================================
# PASO 2: Validar e instalar automaticamente todas las librerias necesarias
# ============================================================================
Write-Host ""
Write-Host "[2/3] Validando librerias necesarias (requirements.txt)..." -ForegroundColor White
& $PythonExe @PythonPrefixArgs "$ScriptDir\run_local.py" --check-deps
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "  [X] No se pudieron validar o instalar las librerias necesarias." -ForegroundColor Red
    Write-Host "  [i] Comprueba tu conexion a internet o ejecuta manualmente: pip install -r requirements.txt" -ForegroundColor Yellow
    exit 1
}

# ============================================================================
# PASO 3: Lanzar el servidor web local
# ============================================================================
Write-Host ""
Write-Host "[3/3] Iniciando Visual ESMS..." -ForegroundColor White
& $PythonExe @PythonPrefixArgs "$ScriptDir\run_local.py" @args
