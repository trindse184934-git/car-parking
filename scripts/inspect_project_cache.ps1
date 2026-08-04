$ErrorActionPreference = "Stop"

function Get-DirectorySize {
    param([Parameter(Mandatory = $true)][string]$Path)

    if (-not (Test-Path -LiteralPath $Path)) {
        return 0
    }
    $sum = (
        Get-ChildItem -LiteralPath $Path -File -Recurse -Force -ErrorAction SilentlyContinue |
            Measure-Object -Property Length -Sum
    ).Sum
    if ($null -eq $sum) {
        return 0
    }
    return [int64]$sum
}

$paths = @(
    "C:\Users\tgrde\AppData\Local\AWS\jsii",
    "C:\Users\tgrde\AppData\Local\pip\Cache",
    "C:\Users\tgrde\AppData\Local\npm-cache",
    "C:\Users\tgrde\AppData\Local\Docker"
)

Write-Output "TARGETED_CACHE_PATHS"
foreach ($path in $paths) {
    [pscustomobject]@{
        Path = $path
        SizeGB = [math]::Round((Get-DirectorySize -Path $path) / 1GB, 3)
    }
}

Write-Output "RECENT_PROJECT_TEMP_CANDIDATES"
$cutoff = Get-Date "2026-07-27 20:30:00"
Get-ChildItem -LiteralPath "C:\Users\tgrde\AppData\Local\Temp" -Directory -Force -ErrorAction SilentlyContinue |
    Where-Object {
        $_.LastWriteTime -ge $cutoff -and
        ($_.Name -like "pip-*" -or $_.Name -like "tmp*" -or $_.Name -like "docker*")
    } |
    ForEach-Object {
        [pscustomobject]@{
            FullName = $_.FullName
            LastWriteTime = $_.LastWriteTime
            SizeMB = [math]::Round((Get-DirectorySize -Path $_.FullName) / 1MB, 2)
        }
    } |
    Sort-Object SizeMB -Descending

Write-Output "DISK_FREE"
Get-PSDrive -Name C, D |
    Select-Object Name, Used, Free

Write-Output "DOCKER_SETTINGS"
$settingsPaths = @(
    "C:\Users\tgrde\AppData\Roaming\Docker\settings-store.json",
    "C:\Users\tgrde\AppData\Roaming\Docker\settings.json"
)
foreach ($settingsPath in $settingsPaths) {
    if (Test-Path -LiteralPath $settingsPath) {
        Write-Output $settingsPath
        Get-Content -Raw -LiteralPath $settingsPath
    }
}
