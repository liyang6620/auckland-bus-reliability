param(
  [Parameter(Mandatory = $true)] [string] $RawRoot,
  [Parameter(Mandatory = $true)] [string] $Metadata,
  [Parameter(Mandatory = $true)] [string] $Output,
  [string] $StartHour = '2026112118',
  [int] $Hours = 12
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$python = Join-Path $repo '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Project virtual environment is missing' }
$out = [IO.Path]::GetFullPath($Output)
if (-not $out.StartsWith('D:\', [StringComparison]::OrdinalIgnoreCase)) {
  throw 'Profile output must stay on the D drive'
}
New-Item -ItemType Directory -Path $out -Force | Out-Null
$start = [datetime]::ParseExact($StartHour, 'yyyyMMddHH', $null)
$results = @()
for ($i = 0; $i -lt $Hours; $i++) {
  $hour = $start.AddHours($i).ToString('yyyyMMddHH')
  $event = Join-Path $out "$hour.jsonl.gz"
  $state = Join-Path $out "$hour.state.json.gz"
  $stdout = Join-Path $out "$hour.stdout.json"
  $stderr = Join-Path $out "$hour.stderr.txt"
  $args = @('scripts/profile_hourly_events.py', '--raw-root', $RawRoot,
            '--metadata', $Metadata, '--hour', $hour, '--output', $event,
            '--state-output', $state)
  if ($i -gt 0) {
    $prior = $start.AddHours($i - 1).ToString('yyyyMMddHH')
    $args += @('--prior-state', (Join-Path $out "$prior.state.json.gz"))
  }
  $process = Start-Process -FilePath $python -ArgumentList $args -WorkingDirectory $repo `
    -PassThru -WindowStyle Hidden -RedirectStandardOutput $stdout -RedirectStandardError $stderr
  $peak = 0L
  while (-not $process.HasExited) {
    $samples = Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
      Where-Object { $_.CommandLine -like '*profile_hourly_events.py*' -and
                     $_.CommandLine -like "*--hour $hour*" }
    foreach ($sample in $samples) {
      try {
        $runtime = Get-Process -Id $sample.ProcessId -ErrorAction Stop
        $peak = [math]::Max($peak, [int64]$runtime.PeakWorkingSet64)
      } catch { }
    }
    Start-Sleep -Milliseconds 250
    $process.Refresh()
  }
  if ($process.ExitCode -ne 0) { throw "Local event profile failed for UTC hour $hour" }
  $profile = Get-Content -Raw -LiteralPath $stdout | ConvertFrom-Json
  $results += [pscustomobject]@{
    hour = $hour
    elapsed_seconds = $profile.elapsed_seconds
    peak_working_set_bytes = $peak
    event_bytes = $profile.event_bytes
    state_bytes = $profile.state_bytes
    raw_rows = $profile.update_count
    event_rows = $profile.observed_count + $profile.eligible_count
  }
  Write-Output "PROFILED $hour seconds=$($profile.elapsed_seconds) peak_mib=$([math]::Round($peak/1MB,1))"
}
$results | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $out 'memory-summary.json')
