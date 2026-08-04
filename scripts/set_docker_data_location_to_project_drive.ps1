$ErrorActionPreference = "Stop"

$settingsPath = "C:\Users\tgrde\AppData\Roaming\Docker\settings-store.json"
$targetRoot = "D:\Car-Parking\.docker-desktop-data"
$backupRoot = "D:\Car-Parking\.cache\backups"
$backupPath = Join-Path $backupRoot "docker-settings-store.before-data-move.json"

$resolvedTarget = [System.IO.Path]::GetFullPath($targetRoot).TrimEnd("\")
$projectRoot = [System.IO.Path]::GetFullPath("D:\Car-Parking").TrimEnd("\")
if (-not $resolvedTarget.StartsWith("$projectRoot\", [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Docker target is outside the project directory: $resolvedTarget"
}

if (-not (Test-Path -LiteralPath $settingsPath)) {
    throw "Docker Desktop settings file does not exist: $settingsPath"
}

New-Item -ItemType Directory -Path $targetRoot -Force | Out-Null
New-Item -ItemType Directory -Path $backupRoot -Force | Out-Null

Copy-Item -LiteralPath $settingsPath -Destination $backupPath -Force

$settingsText = [System.IO.File]::ReadAllText($settingsPath)
$settings = $settingsText | ConvertFrom-Json
$settings | Add-Member -NotePropertyName "CustomWslDistroDir" -NotePropertyValue $resolvedTarget -Force

$updatedJson = $settings | ConvertTo-Json -Depth 20
$utf8WithoutBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($settingsPath, $updatedJson, $utf8WithoutBom)

$verified = [System.IO.File]::ReadAllText($settingsPath) | ConvertFrom-Json
if ($verified.CustomWslDistroDir -ne $resolvedTarget) {
    throw "Docker data location setting was not saved correctly."
}

Write-Output "Docker data target set to: $resolvedTarget"
Write-Output "Settings backup saved to: $backupPath"
