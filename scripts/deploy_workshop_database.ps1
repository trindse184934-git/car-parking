param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("synth", "deploy", "diff")]
    [string]$Action,

    [Parameter(Mandatory = $true)]
    [string]$AllowedClientCidr
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$infraRoot = Join-Path $projectRoot "infra"
$cacheRoot = Join-Path $projectRoot ".cache"

$env:AWS_PROFILE = "car-parking-deployer"
$env:AWS_REGION = "ap-southeast-1"
$env:AWS_DEFAULT_REGION = "ap-southeast-1"
$env:CDK_DEFAULT_ACCOUNT = "039293892409"
$env:CDK_DEFAULT_REGION = "ap-southeast-1"
$env:TEMP = Join-Path $cacheRoot "tmp"
$env:TMP = $env:TEMP

New-Item -ItemType Directory -Path $env:TEMP -Force | Out-Null

$arguments = @(
    "npx",
    "cdk",
    $Action,
    "SmartParkingWorkshopDatabaseStack",
    "--profile",
    "car-parking-deployer",
    "--context",
    "deploymentMode=database-only",
    "--context",
    "awsAccount=039293892409",
    "--context",
    "awsRegion=ap-southeast-1",
    "--context",
    "allowedClientCidr=$AllowedClientCidr"
)
if ($Action -eq "deploy") {
    $arguments += "--require-approval"
    $arguments += "never"
}

Push-Location $infraRoot
try {
    & rtk @arguments
    if ($LASTEXITCODE -ne 0) {
        throw "CDK $Action failed with exit code $LASTEXITCODE"
    }
}
finally {
    Pop-Location
}
