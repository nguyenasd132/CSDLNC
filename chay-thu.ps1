# Chay thu bang container rieng (t19-*) va image co san tren may, khong dung du lieu cu.
param([string]$app = $PSScriptRoot)
$ErrorActionPreference = 'Stop'

if (docker ps -a --filter name=t19- --format '{{.Names}}') {
    docker start t19-pg-hq t19-pg-cn1 t19-pg-cn2 t19-mongo t19-minio | Out-Null
    Start-Sleep 6
} else {
    docker network create t19net | Out-Null
    $i = 0
    foreach ($n in 'pg-hq', 'pg-cn1', 'pg-cn2') {
        docker run -d --pull never --name "t19-$n" --network t19net --network-alias $n -p "127.0.0.1:$(56400 + $i):5432" -e POSTGRES_PASSWORD=techcore_pass -e POSTGRES_DB=techcore postgres:19-alpine -c wal_level=logical -c max_replication_slots=10 -c max_wal_senders=10 -c max_worker_processes=10 -c max_logical_replication_workers=6 | Out-Null
        $i++
    }
    docker run -d --pull never --name t19-mongo --network t19net -p 127.0.0.1:57017:57017 mongo:9.0 --replSet rs0 --bind_ip_all --port 57017 | Out-Null
    docker run -d --pull never --name t19-minio --network t19net -p 127.0.0.1:59000:9000 -p 127.0.0.1:59001:9001 -u 0 -e MINIO_ROOT_USER=techcore_minio -e MINIO_ROOT_PASSWORD=techcore_minio_pass cgr.dev/chainguard/minio:latest server /data --console-address :9001 | Out-Null
    Start-Sleep 10
    docker exec t19-mongo mongosh --port 57017 --quiet --eval "rs.initiate({_id:'rs0',members:[{_id:0,host:'127.0.0.1:57017'}]}).ok"
}

$env:PG_HOST_HQ = '127.0.0.1'; $env:PG_PORT_HQ = '56400'
$env:PG_PORT_CN1 = '56401'; $env:PG_PORT_CN2 = '56402'
$env:PG_FDW_HOST_CN1 = 'pg-cn1'; $env:PG_FDW_PORT_CN1 = '5432'
$env:PG_FDW_HOST_CN2 = 'pg-cn2'; $env:PG_FDW_PORT_CN2 = '5432'
$env:MONGO_RS_MEMBERS = '127.0.0.1:57017'
$env:MONGO_USER = 'none'   # container t19-mongo chay khong mat khau
$env:MINIO_ENDPOINT = '127.0.0.1:59000'
$env:PYTHONUTF8 = '1'
Set-Location $app
Write-Host 'Khach: http://127.0.0.1:58080/shop.html   Quan tri: http://127.0.0.1:58080/index.html   (Ctrl+C de dung)'
python -m uvicorn backend.main:app --host 127.0.0.1 --port 58080
