param([switch] $SkipPublisher)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
$env:AWS_PROFILE = 'aklbus-login'
$env:AWS_REGION = 'us-east-2'
$env:AWS_DEFAULT_REGION = 'us-east-2'
$env:AWS_PAGER = ''
$env:AWS_MAX_ATTEMPTS = '1'

$record = Get-Content -Raw -LiteralPath (Join-Path $env:USERPROFILE 'Desktop\AWS-Project-B-Account-ID.txt')
$account = [regex]::Match($record, '(?<!\d)\d{12}(?!\d)').Value
if (-not $account) { throw 'Project B account reference unavailable' }
$roleReference = ('arn' + ':aws:iam::' + $account + ':role/akl-bus-reliability-deployer')
$session = aws sts assume-role --role-arn $roleReference `
    --role-session-name 'aklbus-fixed-report-publish' --duration-seconds 3600 `
    --query Credentials --output json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or -not $session.AccessKeyId) { throw 'Restricted role assumption failed' }
$env:AWS_ACCESS_KEY_ID = $session.AccessKeyId
$env:AWS_SECRET_ACCESS_KEY = $session.SecretAccessKey
$env:AWS_SESSION_TOKEN = $session.SessionToken
$env:AWS_PROFILE = $null

try {
    $stateJson = terraform -chdir=infra show -json
    if ($LASTEXITCODE -ne 0) { throw 'Project B state read failed' }
    $state = $stateJson | ConvertFrom-Json
    $resources = $state.values.root_module.resources
    $fn = ($resources | Where-Object address -eq 'aws_lambda_function.publisher').values.function_name
    $siteBucket = ($resources | Where-Object address -eq 'aws_s3_bucket.site').values.bucket
    $domain = ($resources | Where-Object address -eq 'aws_cloudfront_distribution.site').values.domain_name
    if (-not $fn -or -not $siteBucket -or -not $domain) { throw 'Project B publish resources absent' }

    if (-not $SkipPublisher) {
        $response = Join-Path $repo 'tmp\fixed-publish-response.json'
        $metaJson = aws lambda invoke --region us-east-2 --function-name $fn `
            --payload '{}' --cli-binary-format raw-in-base64-out --cli-read-timeout 360 `
            --cli-connect-timeout 10 --no-cli-pager $response --output json
        if ($LASTEXITCODE -ne 0) { throw 'Publisher invocation ambiguous; inspect published version read-only' }
        $meta = $metaJson | ConvertFrom-Json
        $body = Get-Content -Raw -LiteralPath $response | ConvertFrom-Json
        if ($meta.FunctionError -or $meta.StatusCode -ne 200 -or -not $body.gold_published) {
            throw 'Publisher did not confirm a new gold publication'
        }
        if ([int]$body.hours_processed -ne 0) { throw 'Unexpected source-hour processing during final publication' }
    }

    $null = aws s3api put-object --region us-east-2 --bucket $siteBucket --key index.html `
        --body (Join-Path $repo 'site\index.html') --content-type 'text/html; charset=utf-8' `
        --server-side-encryption AES256 --no-cli-pager --output json
    if ($LASTEXITCODE -ne 0) { throw 'Site provenance label upload failed' }

    for ($attempt = 0; $attempt -lt 8; $attempt++) {
        $page = Invoke-WebRequest -Uri ('https://' + $domain + '/') `
            -UseBasicParsing -TimeoutSec 30
        if ($page.Content -match 'local target from 169 verified hourly event files' -and
            $page.Content -match '20 November 2026 10:12 to 27 November 2026 10:12 UTC' -and
            $page.Content -notmatch "fetch\('/data/summary.json'\)") { break }
        if ($attempt -lt 7) { Start-Sleep -Seconds 30 }
    }
    $metrics = Invoke-WebRequest -Uri ('https://' + $domain + '/data/metrics.json') `
        -UseBasicParsing -TimeoutSec 60
    if ($page.StatusCode -ne 200 -or $metrics.StatusCode -ne 200) {
        throw 'Public site or metrics did not return HTTP 200'
    }
    if ($page.Content -notmatch 'local target from 169 verified hourly event files' -or
        $page.Content -notmatch '20 November 2026 10:12 to 27 November 2026 10:12 UTC' -or
        $page.Content -match "fetch\('/data/summary.json'\)") {
        throw 'Public page has not yet refreshed its current-data summary'
    }
    $rows = @($metrics.Content | ConvertFrom-Json)
    $masked = @($rows | Where-Object data_status -eq 'insufficient observed data')
    if ($rows.Count -ne 47728 -or @($masked | Where-Object {
        $null -ne $_.median_delay_seconds -or $null -ne $_.median_headway_seconds
    }).Count -gt 0) { throw 'Public group count or masking check failed' }
    [pscustomobject]@{ published = (-not $SkipPublisher); site_http = $page.StatusCode
        metrics_http = $metrics.StatusCode; gold_groups = $rows.Count
        masked_groups = $masked.Count; local_provenance_visible = $true } |
        ConvertTo-Json -Compress
}
finally {
    Remove-Item Env:AWS_ACCESS_KEY_ID -ErrorAction SilentlyContinue
    Remove-Item Env:AWS_SECRET_ACCESS_KEY -ErrorAction SilentlyContinue
    Remove-Item Env:AWS_SESSION_TOKEN -ErrorAction SilentlyContinue
}
