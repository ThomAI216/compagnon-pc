# Opensky reprend sa propre voix. Les fichiers rangés et leur historique ne bougent pas.
$ErrorActionPreference = 'Stop'
[Environment]::SetEnvironmentVariable('OPENSKY_WHISPER_PORT', $null, 'User')
$liens = @(
    (Join-Path ([Environment]::GetFolderPath('Startup')) 'Compagnon voix.lnk'),
    (Join-Path ([Environment]::GetFolderPath('Startup')) 'Compagnon dossiers.lnk'),
    (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Mes dossiers.url')
)
foreach ($lien in $liens) { if (Test-Path -LiteralPath $lien) { Remove-Item -LiteralPath $lien } }
Write-Host "C'est fait. Redémarrez le PC, puis vous pourrez supprimer ce dossier."
