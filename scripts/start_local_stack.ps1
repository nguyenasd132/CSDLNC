param(
    [switch]$SkipUvicorn
)

$ErrorActionPreference = "Stop"
$base = "C:\Users\PC\techcore_local"
$projDir = Split-Path -Parent $PSScriptRoot
$pgBin = Join-Path $base "pgsql\pgsql\bin"
$initdb = Join-Path $pgBin "initdb.exe"
$pgCtl  = Join-Path $pgBin "pg_ctl.exe"
$psql   = Join-Path $pgBin "psql.exe"
$createdb = Join-Path $pgBin "createdb.exe"
$pgIsReady = Join-Path $pgBin "pg_isready.exe"

$mongod = Join-Path $base "mongodb\mongodb-win32-x86_64-windows-7.0.16\bin\mongod.exe"
$rustfs = Join-Path $base "s3\rustfs.exe"
$pythonExe = Join-Path $base "python311\python.exe"
$logsDir = Join-Path $base "logs"
New-Item -ItemType Directory -Force -Path $logsDir | Out-Null

function Test-LocalPort([int]$Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect("127.0.0.1", $Port, $null, $null)
        if ($iar.AsyncWaitHandle.WaitOne(250, $false)) {
            $client.EndConnect($iar)
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

# Password file for PostgreSQL initdb
$pwFile = Join-Path $base "pg_pw.txt"
[System.IO.File]::WriteAllText($pwFile, "techcore_pass", (New-Object System.Text.UTF8Encoding($false)))
$env:PGPASSWORD = "techcore_pass"

$pgNodes = @(
    @{ Name = "pg-hq";  Port = 55400 },
    @{ Name = "pg-cn1"; Port = 55401 },
    @{ Name = "pg-cn2"; Port = 55402 },
    @{ Name = "pg-cn3"; Port = 55403 },
    @{ Name = "pg-cn4"; Port = 55404 },
    @{ Name = "pg-cn5"; Port = 55405 }
)

foreach ($node in $pgNodes) {
    $name = $node.Name
    $port = $node.Port
    $dataDir = Join-Path $base "data\$name"
    $logFile = Join-Path $logsDir "$name.log"
    New-Item -ItemType Directory -Force -Path $dataDir | Out-Null

    if (-not (Test-Path (Join-Path $dataDir "PG_VERSION"))) {
        Write-Host "[Init] Initializing PostgreSQL cluster $name on port $port..."
        & $initdb -D $dataDir -U postgres --pwfile="$pwFile" -E UTF8 --locale=C -A scram-sha-256 | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "initdb failed for $name" }
    }

    $confPath = Join-Path $dataDir "postgresql.conf"
    $marker = "# TECHCORE_LOCAL_CONFIG"
    $confText = Get-Content $confPath -Raw
    if ($confText -notmatch [regex]::Escape($marker)) {
        $extra = @"

$marker
port = $port
listen_addresses = '127.0.0.1'
max_connections = 60
shared_buffers = 32MB
wal_level = logical
max_replication_slots = 10
max_wal_senders = 10
max_worker_processes = 10
max_logical_replication_workers = 6
"@
        Add-Content -Path $confPath -Value $extra -Encoding ASCII
    }

    $running = $false
    if (Test-Path (Join-Path $dataDir "postmaster.pid")) {
        & $pgIsReady -h 127.0.0.1 -p $port -U postgres -q
        if ($LASTEXITCODE -eq 0) { $running = $true }
    }
    if (-not $running) {
        Write-Host "[Start] Starting $name (127.0.0.1:$port)..."
        Start-Process -FilePath $pgCtl -ArgumentList "-D `"$dataDir`" -l `"$logFile`" start" -WindowStyle Hidden
        $ready = $false
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Milliseconds 300
            & $pgIsReady -h 127.0.0.1 -p $port -U postgres -q
            if ($LASTEXITCODE -eq 0) { $ready = $true; break }
        }
        if (-not $ready) { throw "pg_ctl start timed out for $name" }
    } else {
        Write-Host "[OK] $name already running on port $port"
    }

    $dbExists = & $psql -h 127.0.0.1 -p $port -U postgres -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='techcore'"
    if ($dbExists -ne "1") {
        Write-Host "[DB] Creating database 'techcore' on $name..."
        & $createdb -h 127.0.0.1 -p $port -U postgres -E UTF8 techcore
    }
}

# Start MongoDB 7
if (-not (Test-LocalPort 27017)) {
    $mongoData = Join-Path $base "data\mongo"
    $mongoLog  = Join-Path $logsDir "mongodb.log"
    New-Item -ItemType Directory -Force -Path $mongoData | Out-Null
    Write-Host "[Start] Starting MongoDB 7 on 127.0.0.1:27017..."
    Start-Process -FilePath $mongod -ArgumentList "--dbpath `"$mongoData`" --port 27017 --bind_ip 127.0.0.1 --logpath `"$mongoLog`"" -WindowStyle Hidden
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 300
        if (Test-LocalPort 27017) { break }
    }
} else {
    Write-Host "[OK] MongoDB 7 already listening on port 27017"
}

# Start RustFS S3 Object Storage (API :9000, Console :9001)
if (-not (Test-LocalPort 9000)) {
    $s3Data = Join-Path $base "data\s3"
    $s3Out  = Join-Path $logsDir "rustfs.out.log"
    $s3Err  = Join-Path $logsDir "rustfs.err.log"
    New-Item -ItemType Directory -Force -Path $s3Data | Out-Null
    $env:RUSTFS_ACCESS_KEY = "techcore_minio"
    $env:RUSTFS_SECRET_KEY = "techcore_minio_pass"
    Write-Host "[Start] Starting RustFS S3 on 127.0.0.1:9000 (Console :9001)..."
    Start-Process -FilePath $rustfs -ArgumentList "server --address 127.0.0.1:9000 --console-address 127.0.0.1:9001 --console-enable `"$s3Data`"" -RedirectStandardOutput $s3Out -RedirectStandardError $s3Err -WindowStyle Hidden
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 300
        if (Test-LocalPort 9000) { break }
    }
} else {
    Write-Host "[OK] S3 Object Storage already listening on port 9000"
}

if (-not $SkipUvicorn) {
    if (-not (Test-LocalPort 8080)) {
        $apiOut = Join-Path $logsDir "uvicorn.out.log"
        $apiErr = Join-Path $logsDir "uvicorn.err.log"
        Write-Host "[Start] Starting FastAPI Unified Backend on http://localhost:8080..."
        Start-Process -FilePath $pythonExe -WorkingDirectory $projDir -ArgumentList "-m uvicorn backend.main:app --host 127.0.0.1 --port 8080" -RedirectStandardOutput $apiOut -RedirectStandardError $apiErr -WindowStyle Hidden
    } else {
        Write-Host "[OK] FastAPI Backend already listening on port 8080"
    }
}

Write-Host "All 8 database engines launched!"
