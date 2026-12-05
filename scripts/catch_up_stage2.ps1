param([int] $MaxInvocations = 40, [string] $ThroughHour = '2026112710')

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
for ($i = 1; $i -le $MaxInvocations; $i++) {
    $raw = & .\scripts\invoke_stage2_once.ps1 -ThroughHour $ThroughHour
    if ($LASTEXITCODE -ne 0 -or -not $raw) {
        throw 'One invocation failed or had an ambiguous result; stop without retry'
    }
    $result = $raw | ConvertFrom-Json
    if ($result.complete) {
        [pscustomobject]@{ complete = $true; cursor = $result.cursor; invocations = $i - 1 } |
            ConvertTo-Json -Compress
        exit 0
    }
    [pscustomobject]@{
        invocation = $i
        cursor = $result.cursor_after
        hours = $result.hours_processed
        max_hour_seconds = (@($result.hour_results | Measure-Object elapsed_seconds -Maximum)[0].Maximum)
        max_memory_mb = $result.max_memory_mb
        volume_bytes = $result.volume_bytes
    } | ConvertTo-Json -Compress
    if ($result.cursor_after -ge $ThroughHour) {
        [pscustomobject]@{ complete = $true; cursor = $result.cursor_after; invocations = $i } |
            ConvertTo-Json -Compress
        exit 0
    }
}
throw 'Invocation cap reached before the final source hour; stop for review'
