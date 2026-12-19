<#
.SYNOPSIS
  Arrête l'environnement lancé par .\dev.ps1.

.DESCRIPTION
  Ferme les fenêtres notées dans .dev\pids.json avec leurs processus (uvicorn, worker,
  Next.js), puis arrête les conteneurs (docker compose stop : les données restent).
  Rien d'autre n'est arrêté : un uvicorn lancé à la main reste ouvert.

.PARAMETER KeepDocker
  Laisse tourner PostgreSQL, Redis et le worker d'export.

.PARAMETER DryRun
  Affiche ce qui serait arrêté, sans rien arrêter.
#>
[CmdletBinding()]
param(
    [switch]$KeepDocker,
    [switch]$DryRun,
    [string]$PidFile = ''  # .dev\pids.json (tests give another)
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
if (-not $PidFile) { $PidFile = Join-Path $PSScriptRoot '.dev\pids.json' }

# PowerShell 5.1 turns a native command's stderr into an error under 'Stop': run them with
# 'Continue' and read the exit code instead.
function Invoke-Native([scriptblock]$Command) {
    $saved = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & $Command; return $LASTEXITCODE } finally { $ErrorActionPreference = $saved }
}

$windows = if (Test-Path $PidFile) { @(Get-Content $PidFile -Raw | ConvertFrom-Json) } else { @() }
if ($windows.Count -eq 0) {
    Write-Host 'Aucune fenêtre ouverte par dev.ps1.'
}
foreach ($window in $windows) {
    if ($DryRun) {
        Write-Host "Fermerait : $($window.title) (PID $($window.pid))"
        continue
    }
    if (Get-Process -Id $window.pid -ErrorAction SilentlyContinue) {
        # /T : the window's children too (uvicorn and its reloader, Celery, Node).
        Invoke-Native { taskkill.exe /PID $window.pid /T /F *> $null } | Out-Null
        Write-Host "Fermé : $($window.title)" -ForegroundColor Green
    } else {
        Write-Host "Déjà fermé : $($window.title)"
    }
}
if (-not $DryRun -and (Test-Path $PidFile)) { Remove-Item $PidFile }

if ($KeepDocker) { exit 0 }
if ($DryRun) {
    Write-Host 'docker compose stop'
    exit 0
}
if (Get-Command docker -ErrorAction SilentlyContinue) {
    Push-Location $PSScriptRoot
    try { Invoke-Native { docker compose stop 2>&1 | Out-Host } | Out-Null } finally { Pop-Location }
}
