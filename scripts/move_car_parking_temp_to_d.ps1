$ErrorActionPreference = "Stop"

$cacheRoot = [System.IO.Path]::GetFullPath("D:\Car-Parking\.cache").TrimEnd("\")
$moves = @(
    @{
        Source = "C:\Users\tgrde\AppData\Local\Temp\wsl-crashes"
        Destination = "D:\Car-Parking\.cache\wsl-crashes-2026-07-27"
    },
    @{
        Source = "C:\tmp\carparking-testdeps"
        Destination = "D:\Car-Parking\.cache\legacy-testdeps"
    },
    @{
        Source = "C:\tmp\parking-proposal-render"
        Destination = "D:\Car-Parking\.cache\parking-proposal-render"
    }
)

New-Item -ItemType Directory -Path $cacheRoot -Force | Out-Null

foreach ($move in $moves) {
    $source = [System.IO.Path]::GetFullPath($move.Source)
    $destination = [System.IO.Path]::GetFullPath($move.Destination)

    if (-not $destination.StartsWith("$cacheRoot\", [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Destination is outside the project cache root: $destination"
    }

    if (-not (Test-Path -LiteralPath $source)) {
        Write-Output "Skipped missing source: $source"
        continue
    }

    if (Test-Path -LiteralPath $destination) {
        throw "Destination already exists; refusing to overwrite: $destination"
    }

    Move-Item -LiteralPath $source -Destination $destination
    Write-Output "Moved: $source -> $destination"
}
