$ErrorActionPreference = "Stop"

$source = "C:\Users\tgrde\AppData\Local\Docker\wsl\disk\docker_data.vhdx"
$destination = "D:\Car-Parking\.docker-desktop-data\disk\docker_data.vhdx"
$emptyDiskBackup = "D:\Car-Parking\.cache\backups\docker_data.new-empty.vhdx"

$resolvedDestination = [System.IO.Path]::GetFullPath($destination)
$allowedRoot = [System.IO.Path]::GetFullPath("D:\Car-Parking\.docker-desktop-data").TrimEnd("\")
if (-not $resolvedDestination.StartsWith("$allowedRoot\", [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Destination is outside the Docker project data root: $resolvedDestination"
}

if (-not (Test-Path -LiteralPath $source)) {
    throw "Original Docker data disk does not exist: $source"
}
if (-not (Test-Path -LiteralPath $destination)) {
    throw "New Docker data disk does not exist: $destination"
}
if (Test-Path -LiteralPath $emptyDiskBackup) {
    throw "Backup path already exists; refusing to overwrite: $emptyDiskBackup"
}

$sourceItem = Get-Item -LiteralPath $source
$destinationItem = Get-Item -LiteralPath $destination

if ($sourceItem.Length -lt 1GB) {
    throw "Original Docker disk is unexpectedly small: $($sourceItem.Length) bytes"
}
if ($destinationItem.Length -gt 2GB) {
    throw "New Docker disk is not empty enough to replace safely: $($destinationItem.Length) bytes"
}

Move-Item -LiteralPath $destination -Destination $emptyDiskBackup
try {
    Move-Item -LiteralPath $source -Destination $destination
}
catch {
    Move-Item -LiteralPath $emptyDiskBackup -Destination $destination
    throw
}

Write-Output "Moved original Car-Parking Docker disk to: $destination"
Write-Output "Preserved the new empty disk at: $emptyDiskBackup"
