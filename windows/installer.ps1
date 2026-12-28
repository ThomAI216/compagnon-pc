# Installe Compagnon pour la personne connectée. Pas besoin des droits d'administrateur.
#   powershell -ExecutionPolicy Bypass -File windows\installer.ps1
param([switch]$SansDemarrer)
$ErrorActionPreference = 'Stop'
$projet = Split-Path -Parent $PSScriptRoot
$menu = [Environment]::GetFolderPath('Startup')
$bureau = [Environment]::GetFolderPath('Desktop')

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Installation de uv (Python)..."
    winget install --id astral-sh.uv --exact --source winget --accept-package-agreements --accept-source-agreements
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + $env:Path
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "uv est installé. Fermez cette fenêtre, ouvrez-en une autre et relancez."
    }
}

Push-Location $projet
try {
    uv sync --frozen --no-dev
    if ($LASTEXITCODE) { throw "L'installation de Python a échoué." }
    $python = Join-Path $projet '.venv\Scripts\python.exe'
    $sansFenetre = Join-Path $projet '.venv\Scripts\pythonw.exe'
    & $python -m compagnon modele
    if ($LASTEXITCODE) { throw "Le téléchargement du modèle a échoué." }
} finally { Pop-Location }

# Opensky utilise ce port au lieu de son propre moteur de voix.
[Environment]::SetEnvironmentVariable('OPENSKY_WHISPER_PORT', '8178', 'User')

$shell = New-Object -ComObject WScript.Shell
foreach ($service in 'voix', 'dossiers') {
    $lien = $shell.CreateShortcut((Join-Path $menu "Compagnon $service.lnk"))
    $lien.TargetPath = $sansFenetre
    $lien.Arguments = "-m compagnon $service"
    $lien.WorkingDirectory = $projet
    $lien.Save()
    if (-not $SansDemarrer) { Start-Process $sansFenetre "-m compagnon $service" -WorkingDirectory $projet }
}
$page = $shell.CreateShortcut((Join-Path $bureau 'Mes dossiers.url'))
$page.TargetPath = 'http://127.0.0.1:8179/'
$page.Save()

Write-Host ""
Write-Host "C'est installé. Quittez Opensky puis rouvrez-le pour qu'il utilise la nouvelle voix."
Write-Host "Choisissez aussi votre code : .venv\Scripts\compagnon code"
