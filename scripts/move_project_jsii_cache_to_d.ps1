$ErrorActionPreference = "Stop"

$source = "C:\Users\tgrde\AppData\Local\AWS\jsii"
$cacheRoot = "D:\Car-Parking\.cache"
$destination = Join-Path $cacheRoot "aws-jsii"

$resolvedCacheRoot = [System.IO.Path]::GetFullPath($cacheRoot).TrimEnd("\")
$resolvedDestination = [System.IO.Path]::GetFullPath($destination).TrimEnd("\")

if (-not $resolvedDestination.StartsWith("$resolvedCacheRoot\", [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Destination is outside the project cache root: $resolvedDestination"
}

if (-not (Test-Path -LiteralPath $source)) {
    throw "Source cache does not exist: $source"
}

$sourceItem = Get-Item -LiteralPath $source -Force
if ($sourceItem.LinkType -eq "Junction") {
    Write-Output "Already moved: $source -> $($sourceItem.Target)"
    exit 0
}

if (Test-Path -LiteralPath $destination) {
    throw "Destination already exists; refusing to overwrite: $destination"
}

New-Item -ItemType Directory -Path $cacheRoot -Force | Out-Null
Move-Item -LiteralPath $source -Destination $destination

try {
    New-Item -ItemType Junction -Path $source -Target $destination | Out-Null
}
catch {
    Move-Item -LiteralPath $destination -Destination $source
    throw
}

$junction = Get-Item -LiteralPath $source -Force
Write-Output "Moved project AWS CDK/jsii cache to: $destination"
Write-Output "Created junction: $source -> $($junction.Target)"
