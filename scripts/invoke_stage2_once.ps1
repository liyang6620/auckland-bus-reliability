param([string] $ThroughHour = '2026112710')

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
    --role-session-name 'aklbus-stage2-catchup' --duration-seconds 3600 --query Credentials --output json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or -not $session.AccessKeyId) { throw 'Restricted role assumption failed' }
$env:AWS_ACCESS_KEY_ID = $session.AccessKeyId
$env:AWS_SECRET_ACCESS_KEY = $session.SecretAccessKey
$env:AWS_SESSION_TOKEN = $session.SessionToken
$env:AWS_PROFILE = $null

try {
    $stateJson = terraform -chdir=infra show -json
    if ($LASTEXITCODE -ne 0) { throw 'Project B state read failed' }
    $state = $stateJson | ConvertFrom-Json
    $fn = ($state.values.root_module.resources | Where-Object address -eq 'aws_lambda_function.publisher').values.function_name
    $cursorName = ($state.values.root_module.resources | Where-Object address -eq 'aws_ssm_parameter.event_cursor').values.name
    if (-not $fn -or -not $cursorName) { throw 'Project B publisher or cursor absent' }
    $before = aws ssm get-parameter --region us-east-2 --name $cursorName --query Parameter.Value --output text
    if ($LASTEXITCODE -ne 0 -or $before -notmatch '^\d{10}$') { throw 'Cursor read or cutover state invalid' }
    if ($before -ge $ThroughHour) {
        [pscustomobject]@{ complete = $true; cursor = $before } | ConvertTo-Json -Compress
        exit 0
    }

    $response = Join-Path $repo 'tmp\stage2-publisher-response.json'
    $metaJson = aws lambda invoke --region us-east-2 --function-name $fn --log-type Tail `
        --payload '{}' --cli-binary-format raw-in-base64-out --cli-read-timeout 360 `
        --cli-connect-timeout 10 --no-cli-pager $response --output json
    if ($LASTEXITCODE -ne 0) { throw 'Publisher invocation outcome ambiguous; inspect cursor and files read-only' }
    $meta = $metaJson | ConvertFrom-Json
    $body = Get-Content -Raw -LiteralPath $response | ConvertFrom-Json
    if ($meta.FunctionError -or $meta.StatusCode -ne 200) { throw 'Publisher function error; inspect cursor and files read-only' }
    $tail = if ($meta.LogResult) { [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($meta.LogResult)) } else { '' }
    $memoryMatch = [regex]::Match($tail, 'Max Memory Used:\s*(\d+)\s*MB')
    if (-not $memoryMatch.Success) { throw 'Publisher memory report missing; stop for read-only diagnosis' }
    $memory = [int]$memoryMatch.Groups[1].Value
    $hours = @($body.hour_results)
    if ($body.deferred -or $hours.Count -eq 0 -or [int]$body.hours_processed -ne $hours.Count) {
        throw 'Publisher did not clearly complete and advance source hours'
    }
    if ($memory -ge 700) { throw 'Publisher memory reached stop threshold' }
    foreach ($hour in $hours) {
        if ([double]$hour.elapsed_seconds -ge 120) { throw 'One source hour reached duration stop threshold' }
    }
    $after = aws ssm get-parameter --region us-east-2 --name $cursorName --query Parameter.Value --output text
    if ($LASTEXITCODE -ne 0 -or $after -ne $hours[-1].source_hour -or $after -le $before) {
        throw 'Cursor did not advance to the final returned source hour'
    }
    $python = Join-Path $repo '.venv\Scripts\python.exe'
    $verification = & $python scripts/verify_stage2_events.py @($hours | ForEach-Object source_hour)
    if ($LASTEXITCODE -ne 0) { throw 'Cloud/local hash or Volume stop threshold failed' }
    $verified = $verification | ConvertFrom-Json
    $entry = [pscustomobject]@{
        cursor_before = $before
        cursor_after = $after
        max_memory_mb = $memory
        volume_bytes = $verified.volume_bytes
        hours_processed = $hours.Count
        hour_results = @($hours | ForEach-Object {
            [pscustomobject]@{ hour = $_.source_hour; elapsed_seconds = $_.elapsed_seconds
                snapshots = $_.snapshot_count; event_bytes = $_.event_bytes; uploaded = $_.uploaded }
        })
    }
    $entry | ConvertTo-Json -Depth 6 -Compress | Add-Content -LiteralPath (Join-Path $repo 'data\stage2-catchup-log.jsonl')
    $entry | ConvertTo-Json -Depth 6 -Compress
}
finally {
    Remove-Item Env:AWS_ACCESS_KEY_ID -ErrorAction SilentlyContinue
    Remove-Item Env:AWS_SECRET_ACCESS_KEY -ErrorAction SilentlyContinue
    Remove-Item Env:AWS_SESSION_TOKEN -ErrorAction SilentlyContinue
}
