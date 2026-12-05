param(
    [string]$DataRoot = "D:\akl-bus-reliability"
)

$resolvedDrive = [System.IO.Path]::GetPathRoot([System.IO.Path]::GetFullPath($DataRoot))
if ($resolvedDrive -ne "D:\") {
    throw "AKLBUS data and caches must be on D:, got $resolvedDrive"
}
$cDrive = Get-Volume -DriveLetter C
if ($cDrive.SizeRemaining -lt 20GB) {
    throw "C: free space is below the 20 GB hard floor"
}
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    throw "Docker Desktop Linux engine is not running"
}
@("raw", "delta", "checkpoints", "cache\ivy", "cache\pip", "config", "site-data", "tmp") |
    ForEach-Object { New-Item -ItemType Directory -Force -Path (Join-Path $DataRoot $_) | Out-Null }
Write-Output "preflight_ok data_root=$DataRoot c_free_gib=$([math]::Round($cDrive.SizeRemaining / 1GB, 2))"

