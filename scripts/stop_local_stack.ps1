$ErrorActionPreference = "SilentlyContinue"
$base = "C:\Users\PC\techcore_local"
$pgBin = Join-Path $base "pgsql\pgsql\bin"
$pgCtl = Join-Path $pgBin "pg_ctl.exe"

Write-Host "Stopping TechCore Local Stack..."
Get-CimInstance Win32_Process | Where-Object {
    ($_.Name -match "python|uvicorn" -and $_.CommandLine -match "backend\.main:app") -or
    ($_.Name -match "rustfs|mongod")
} | ForEach-Object {
    Write-Host "Stopping PID $($_.ProcessId) ($($_.Name))"
    Stop-Process -Id $_.ProcessId -Force
}

$nodes = @("pg-hq", "pg-cn1", "pg-cn2", "pg-cn3", "pg-cn4", "pg-cn5")
foreach ($n in $nodes) {
    $dataDir = Join-Path $base "data\$n"
    if ((Test-Path $pgCtl) -and (Test-Path (Join-Path $dataDir "postmaster.pid"))) {
        Write-Host "Stopping PostgreSQL node $n..."
        & $pgCtl -D $dataDir stop -m fast | Out-Null
    }
}
Write-Host "All local TechCore services stopped."
