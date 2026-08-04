param(
    [string]$Profile = "car-parking-deployer",
    [string]$Region = "ap-southeast-1",
    [string]$StackName = "SmartParkingWorkshopStack"
)

$outputs = aws cloudformation describe-stacks --stack-name $StackName --profile $Profile --region $Region --query "Stacks[0].Outputs" --output json | ConvertFrom-Json
$bucket = ($outputs | Where-Object OutputKey -eq "WebsiteBucketName").OutputValue
$distributionId = ($outputs | Where-Object OutputKey -eq "WebsiteDistributionId").OutputValue

if (-not $bucket -or -not $distributionId) {
    throw "Website outputs are missing. Deploy the CDK stack first."
}

$repoRoot = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $repoRoot "frontend")
try {
    $env:NEXT_PUBLIC_API_BASE_URL = "/api"
    npm.cmd run build
    aws s3 sync out "s3://$bucket" --delete --profile $Profile --region $Region
    aws cloudfront create-invalidation --distribution-id $distributionId --paths "/*" --profile $Profile --region $Region
}
finally {
    Pop-Location
}
