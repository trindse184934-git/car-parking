$ErrorActionPreference = "Stop"

function Get-PathSize {
    param([Parameter(Mandatory = $true)][string]$LiteralPath)

    $item = Get-Item -LiteralPath $LiteralPath -Force
    if (-not $item.PSIsContainer) {
        return [int64]$item.Length
    }

    $sum = (
        Get-ChildItem -LiteralPath $LiteralPath -Recurse -File -Force -ErrorAction SilentlyContinue |
            Measure-Object -Property Length -Sum
    ).Sum
    if ($null -eq $sum) {
        return [int64]0
    }
    return [int64]$sum
}

$tempRoot = "C:\Users\tgrde\AppData\Local\Temp"

Get-ChildItem -LiteralPath $tempRoot -Force -ErrorAction SilentlyContinue |
    ForEach-Object {
        [pscustomobject]@{
            FullName = $_.FullName
            SizeMB = [math]::Round((Get-PathSize -LiteralPath $_.FullName) / 1MB, 2)
            LastWriteTime = $_.LastWriteTime
        }
    } |
    Sort-Object SizeMB -Descending |
    Select-Object -First 40
