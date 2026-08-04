$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$backupPath = Join-Path $projectRoot ".cache\backups\smart_parking_before_rds.dump"
$envFilePath = Join-Path $projectRoot ".env.aws.local"
$profile = "car-parking-deployer"
$region = "ap-southeast-1"
$databaseStack = "SmartParkingWorkshopDatabaseStack"
$servicesStack = "SmartParkingWorkshopServicesStack"

if (-not (Test-Path -LiteralPath $backupPath)) {
    throw "PostgreSQL backup does not exist: $backupPath"
}

function Get-StackOutput {
    param(
        [Parameter(Mandatory = $true)][string]$StackName,
        [Parameter(Mandatory = $true)][string]$OutputKey
    )

    $value = & rtk proxy aws cloudformation describe-stacks `
        --stack-name $StackName `
        --region $region `
        --profile $profile `
        --query "Stacks[0].Outputs[?OutputKey=='$OutputKey'].OutputValue | [0]" `
        --output text
    if ($LASTEXITCODE -ne 0 -or -not $value -or $value -eq "None") {
        throw "Could not read $OutputKey from $StackName"
    }
    return $value.Trim()
}

$databaseEndpoint = Get-StackOutput -StackName $databaseStack -OutputKey "DatabaseEndpoint"
$databasePort = Get-StackOutput -StackName $databaseStack -OutputKey "DatabasePort"
$databaseName = Get-StackOutput -StackName $databaseStack -OutputKey "DatabaseName"
$databaseSecretArn = Get-StackOutput -StackName $databaseStack -OutputKey "DatabaseSecretArn"

$secretText = & rtk proxy aws secretsmanager get-secret-value `
    --secret-id $databaseSecretArn `
    --region $region `
    --profile $profile `
    --query "SecretString" `
    --output text
if ($LASTEXITCODE -ne 0 -or -not $secretText) {
    throw "Could not read the RDS secret from AWS Secrets Manager"
}
$databaseSecret = $secretText | ConvertFrom-Json

$env:PGPASSWORD = $databaseSecret.password
try {
    $backupMount = "type=bind,source=$backupPath,target=/backup/smart_parking.dump,readonly"
    & rtk docker run --rm `
        --mount $backupMount `
        --env PGPASSWORD `
        postgres:16 `
        pg_restore `
        --host $databaseEndpoint `
        --port $databasePort `
        --username $databaseSecret.username `
        --dbname $databaseName `
        --clean `
        --if-exists `
        --no-owner `
        --no-privileges `
        /backup/smart_parking.dump
    if ($LASTEXITCODE -ne 0) {
        throw "Restoring the local PostgreSQL backup to RDS failed"
    }

    $verificationQuery = (
        "SELECT 'users='||count(*) FROM users " +
        "UNION ALL SELECT 'parking_lots='||count(*) FROM parking_lots " +
        "UNION ALL SELECT 'parking_slots='||count(*) FROM parking_slots " +
        "UNION ALL SELECT 'bookings='||count(*) FROM bookings " +
        "ORDER BY 1;"
    )
    & rtk docker run --rm `
        --env PGPASSWORD `
        postgres:16 `
        psql `
        --host $databaseEndpoint `
        --port $databasePort `
        --username $databaseSecret.username `
        --dbname $databaseName `
        --tuples-only `
        --no-align `
        --command $verificationQuery
    if ($LASTEXITCODE -ne 0) {
        throw "RDS data verification failed"
    }
}
finally {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
}

$s3Bucket = Get-StackOutput -StackName $servicesStack -OutputKey "ImageBucketName"
$cognitoPool = Get-StackOutput -StackName $servicesStack -OutputKey "CognitoUserPoolId"
$cognitoClient = Get-StackOutput -StackName $servicesStack -OutputKey "CognitoWebClientId"
$aiFunction = Get-StackOutput -StackName $servicesStack -OutputKey "SlotOccupancyFunctionName"

$encodedUsername = [System.Uri]::EscapeDataString($databaseSecret.username)
$encodedPassword = [System.Uri]::EscapeDataString($databaseSecret.password)
$databaseUrl = (
    "postgresql://${encodedUsername}:${encodedPassword}" +
    "@${databaseEndpoint}:${databasePort}/${databaseName}?sslmode=require"
)
$environmentContent = @(
    "RDS_DATABASE_URL=$databaseUrl",
    "AWS_REGION=$region",
    "S3_BUCKET=$s3Bucket",
    "COGNITO_USER_POOL_ID=$cognitoPool",
    "COGNITO_APP_CLIENT_ID=$cognitoClient",
    "AI_FUNCTION_NAME=$aiFunction"
) -join [Environment]::NewLine

$utf8WithoutBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText(
    $envFilePath,
    $environmentContent + [Environment]::NewLine,
    $utf8WithoutBom
)

Write-Output "RDS restore and verification completed."
Write-Output "Local AWS runtime configuration saved to: $envFilePath"
