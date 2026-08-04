$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$cacheRoot = Join-Path $projectRoot ".cache"
$envFilePath = Join-Path $projectRoot ".env.aws.local"
$profile = "car-parking-deployer"
$region = "ap-southeast-1"
$databaseStack = "SmartParkingWorkshopDatabaseStack"

function Get-StackOutput {
    param([Parameter(Mandatory = $true)][string]$OutputKey)

    $value = & rtk proxy aws cloudformation describe-stacks `
        --stack-name $databaseStack `
        --region $region `
        --profile $profile `
        --query "Stacks[0].Outputs[?OutputKey=='$OutputKey'].OutputValue | [0]" `
        --output text
    if ($LASTEXITCODE -ne 0 -or -not $value -or $value -eq "None") {
        throw "Could not read $OutputKey from $databaseStack"
    }
    return $value.Trim()
}

function New-SecureAlphanumericPassword {
    param([int]$Length = 36)

    $alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
    $bytes = New-Object byte[] $Length
    [System.Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
    return -join ($bytes | ForEach-Object { $alphabet[$_ % $alphabet.Length] })
}

New-Item -ItemType Directory -Path $cacheRoot -Force | Out-Null

$databaseIdentifier = Get-StackOutput -OutputKey "DatabaseIdentifier"
$databaseEndpoint = Get-StackOutput -OutputKey "DatabaseEndpoint"
$databasePort = Get-StackOutput -OutputKey "DatabasePort"
$databaseName = Get-StackOutput -OutputKey "DatabaseName"
$databaseSecretArn = Get-StackOutput -OutputKey "DatabaseSecretArn"

$secretText = & rtk proxy aws secretsmanager get-secret-value `
    --secret-id $databaseSecretArn `
    --region $region `
    --profile $profile `
    --query "SecretString" `
    --output text
if ($LASTEXITCODE -ne 0 -or -not $secretText) {
    throw "Could not read the RDS secret"
}
$databaseSecret = $secretText | ConvertFrom-Json
$newPassword = New-SecureAlphanumericPassword
$databaseSecret.password = $newPassword

$modifyPath = Join-Path $cacheRoot "rds-password-modify.json"
$secretPath = Join-Path $cacheRoot "rds-secret-update.json"
try {
    $modifyPayload = @{
        DBInstanceIdentifier = $databaseIdentifier
        MasterUserPassword = $newPassword
        ApplyImmediately = $true
    } | ConvertTo-Json -Compress
    $secretPayload = $databaseSecret | ConvertTo-Json -Compress

    $utf8WithoutBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($modifyPath, $modifyPayload, $utf8WithoutBom)
    [System.IO.File]::WriteAllText($secretPath, $secretPayload, $utf8WithoutBom)

    & rtk proxy aws rds modify-db-instance `
        --cli-input-json "file://$modifyPath" `
        --region $region `
        --profile $profile `
        --query "DBInstance.DBInstanceStatus" `
        --output text | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "Changing the RDS master password failed"
    }

    & rtk proxy aws rds wait db-instance-available `
        --db-instance-identifier $databaseIdentifier `
        --region $region `
        --profile $profile
    if ($LASTEXITCODE -ne 0) {
        throw "RDS did not become available after password rotation"
    }

    & rtk proxy aws secretsmanager put-secret-value `
        --secret-id $databaseSecretArn `
        --secret-string "file://$secretPath" `
        --region $region `
        --profile $profile `
        --query "VersionId" `
        --output text | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "Updating the RDS password in Secrets Manager failed"
    }

    $encodedUsername = [System.Uri]::EscapeDataString($databaseSecret.username)
    $encodedPassword = [System.Uri]::EscapeDataString($newPassword)
    $databaseUrl = (
        "postgresql://${encodedUsername}:${encodedPassword}" +
        "@${databaseEndpoint}:${databasePort}/${databaseName}?sslmode=require"
    )
    $environmentLines = [System.IO.File]::ReadAllLines($envFilePath)
    $updatedLines = $environmentLines | ForEach-Object {
        if ($_.StartsWith("RDS_DATABASE_URL=")) {
            "RDS_DATABASE_URL=$databaseUrl"
        }
        else {
            $_
        }
    }
    [System.IO.File]::WriteAllLines($envFilePath, $updatedLines, $utf8WithoutBom)
}
finally {
    Remove-Item -LiteralPath $modifyPath -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $secretPath -Force -ErrorAction SilentlyContinue
    $newPassword = $null
}

Write-Output "RDS password rotated and local runtime configuration refreshed."
