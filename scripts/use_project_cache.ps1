$projectRoot = Split-Path -Parent $PSScriptRoot
$cacheRoot = Join-Path $projectRoot ".cache"

$env:TEMP = Join-Path $cacheRoot "tmp"
$env:TMP = $env:TEMP
$env:PIP_CACHE_DIR = Join-Path $cacheRoot "pip"
$env:npm_config_cache = Join-Path $cacheRoot "npm"

@(
    $env:TEMP,
    $env:PIP_CACHE_DIR,
    $env:npm_config_cache
) | ForEach-Object {
    New-Item -ItemType Directory -Path $_ -Force | Out-Null
}

Write-Output "Car-Parking caches now use: $cacheRoot"
Write-Output "This configuration applies to the current PowerShell session."
