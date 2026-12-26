<#
.SYNOPSIS
  Lance l'environnement de développement d'EDT-Optim.

.DESCRIPTION
  1. Vérifie que Docker Desktop tourne, puis lance PostgreSQL, Redis et le worker d'export
     (docker compose up -d --wait).
  2. Ouvre trois fenêtres PowerShell, chacune avec son titre : l'API (migrations puis
     uvicorn), le worker de calcul (Celery, pool solo) et le frontend (npm run dev).
  Les fenêtres ouvertes sont notées dans .dev\pids.json : .\dev-stop.ps1 les ferme.

.PARAMETER DryRun
  Affiche ce qui serait lancé, sans rien vérifier ni lancer.

.EXAMPLE
  .\dev.ps1
  powershell -ExecutionPolicy Bypass -File .\dev.ps1   # si les scripts sont bloqués
#>
[CmdletBinding()]
param(
    [switch]$DryRun,
    [string]$PidFile = ''  # .dev\pids.json (tests give another)
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
if (-not $PidFile) { $PidFile = Join-Path $PSScriptRoot '.dev\pids.json' }
$Root = $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$Python = Join-Path $Backend '.venv\Scripts\python.exe'
$Py = "'" + $Python.Replace("'", "''") + "'"  # quoted for the window's command line

# PowerShell 5.1 turns a native command's stderr into an error under 'Stop': run them with
# 'Continue' and read the exit code instead.
function Invoke-Native([scriptblock]$Command) {
    $saved = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & $Command; return $LASTEXITCODE } finally { $ErrorActionPreference = $saved }
}

function Stop-WithMessage([string]$Message) {
    Write-Host "dev.ps1 : $Message" -ForegroundColor Red
    exit 1
}

$Windows = @(
    @{
        Title   = 'EDT-Optim - API (8000)'
        Dir     = $Backend
        Command = "& $Py -m alembic upgrade head; if (`$?) { & $Py -m uvicorn app.main:app --reload }"
    },
    @{
        Title   = 'EDT-Optim - Worker de calcul'
        Dir     = $Backend
        Command = "& $Py -m celery -A worker.celery_app worker -Q celery,nlp --pool=solo --loglevel=info"
    },
    @{
        Title   = 'EDT-Optim - Frontend (3000)'
        Dir     = $Frontend
        Command = 'npm run dev'
    }
)

if ($DryRun) {
    Write-Host 'docker compose up -d --wait'
    foreach ($window in $Windows) {
        Write-Host "[$($window.Title)] $($window.Dir) > $($window.Command)"
    }
    exit 0
}

# --- prerequisites -------------------------------------------------------------------------

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Stop-WithMessage 'Docker est introuvable. Installez Docker Desktop, puis relancez .\dev.ps1.'
}
if ((Invoke-Native { docker info --format '{{.ServerVersion}}' *> $null }) -ne 0) {
    Stop-WithMessage ("Docker Desktop n'est pas lancé. Démarrez-le, attendez qu'il " +
        "indique « Engine running », puis relancez .\dev.ps1.")
}
if (-not (Test-Path (Join-Path $Root '.env'))) {
    Stop-WithMessage 'Fichier .env absent : copy .env.example .env (à la racine du dépôt).'
}
if (-not (Test-Path $Python)) {
    Stop-WithMessage ('Environnement Python absent : cd backend ; python -m venv .venv ; ' +
        '.venv\Scripts\pip install -e ".[dev]"')
}
if (-not (Test-Path (Join-Path $Frontend 'node_modules'))) {
    Stop-WithMessage 'Dépendances du frontend absentes : cd frontend ; npm ci'
}
if (Test-Path $PidFile) {
    $alive = @(Get-Content $PidFile -Raw | ConvertFrom-Json) |
        Where-Object { Get-Process -Id $_.pid -ErrorAction SilentlyContinue }
    if ($alive) {
        Stop-WithMessage 'Déjà lancé (fenêtres ouvertes par dev.ps1) : .\dev-stop.ps1 d''abord.'
    }
}
foreach ($port in 8000, 3000) {
    $listener = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($listener) {
        $owner = (Get-Process -Id $listener.OwningProcess -ErrorAction SilentlyContinue).ProcessName
        Stop-WithMessage ("Le port $port est déjà utilisé (processus $owner, PID " +
            "$($listener.OwningProcess)). Fermez-le, puis relancez .\dev.ps1.")
    }
}

# --- services --------------------------------------------------------------------------------

Write-Host 'Docker : PostgreSQL, Redis et le worker d''export…' -ForegroundColor Cyan
Push-Location $Root
try {
    if ((Invoke-Native { docker compose up -d --wait 2>&1 | Out-Host }) -ne 0) {
        Stop-WithMessage 'docker compose up a échoué (voir ci-dessus).'
    }
} finally {
    Pop-Location
}

$started = foreach ($window in $Windows) {
    $script = "`$Host.UI.RawUI.WindowTitle = '$($window.Title)'; $($window.Command)"
    $process = Start-Process powershell.exe -PassThru -WorkingDirectory $window.Dir `
        -ArgumentList '-NoExit', '-NoProfile', '-Command', $script
    Write-Host "Ouvert : $($window.Title) (PID $($process.Id))" -ForegroundColor Green
    [pscustomobject]@{ title = $window.Title; pid = $process.Id }
}
New-Item -ItemType Directory -Force (Split-Path $PidFile) | Out-Null
ConvertTo-Json @($started) | Set-Content -Path $PidFile -Encoding UTF8

Write-Host ''
Write-Host 'Interface : http://localhost:3000   API : http://localhost:8000/docs'
Write-Host 'Tout arrêter : .\dev-stop.ps1'
