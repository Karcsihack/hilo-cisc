# Iniciar servicio CISC — Comunicación Inteligente Semántica y Cifrada
# Se puede ejecutar desde cualquier ubicación; la ruta se resuelve automáticamente.

$rutaServicio = $PSScriptRoot

Write-Host "[CISC] Verificando entorno Python..." -ForegroundColor Cyan

# Comprobar Python
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "[CISC] ERROR: Python no encontrado. Instala Python 3.10+." -ForegroundColor Red
    exit 1
}

# Instalar dependencias si es necesario
$bandera = Join-Path $rutaServicio ".deps_ok"
if (-not (Test-Path $bandera)) {
    Write-Host "[CISC] Instalando dependencias (primera vez)..." -ForegroundColor Yellow
    pip install -r "$rutaServicio\requisitos.txt" --quiet
    if ($LASTEXITCODE -eq 0) {
        New-Item -Path $bandera -ItemType File -Force | Out-Null
        Write-Host "[CISC] Dependencias instaladas correctamente." -ForegroundColor Green
    }
    else {
        Write-Host "[CISC] ERROR al instalar dependencias." -ForegroundColor Red
        exit 1
    }
}

Write-Host "[CISC] Iniciando servidor API en http://127.0.0.1:5050 ..." -ForegroundColor Green
Set-Location $rutaServicio
python servidor_api.py
