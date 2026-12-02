<#
.SYNOPSIS
    Chay tron goi Giai doan D, E, F (PostgreSQL + pgvector) va xuat pg_dump.
    Chay lenh nay SAU KHI da mo Docker Desktop (Engine running).

.EXAMPLE
    cd "d:\A Learning Materials\Multimedia Database System\btl-csdl-dpt"
    .\run_db_pipeline.ps1
#>
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$Py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

Write-Host "=== 1. Kiem tra Docker Engine ===" -ForegroundColor Cyan
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Error "Docker Engine chua chay! Hay mo Docker Desktop cho den khi bieu tuong bao Engine running roi chay lai."
    exit 1
}

Write-Host "=== 2. Khoi chay container PostgreSQL + pgvector (csdl-dpt) ===" -ForegroundColor Cyan
$existing = docker ps -a --filter "name=^csdl-dpt$" --format "{{.Names}}"
if ($existing -eq "csdl-dpt") {
    docker start csdl-dpt | Out-Null
    Write-Host "Da start container csdl-dpt co san."
} else {
    docker run -d --name csdl-dpt -e POSTGRES_PASSWORD=dpt -p 5432:5432 pgvector/pgvector:pg17 | Out-Null
    Write-Host "Da tao va khoi chay container csdl-dpt (pgvector/pgvector:pg17)."
}

Write-Host "Dang cho PostgreSQL san sang..."
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    docker exec csdl-dpt pg_isready -U postgres *> $null
    if ($LASTEXITCODE -eq 0) {
        $ready = $true
        break
    }
    Start-Sleep -Seconds 1
}
if (-not $ready) {
    Write-Error "PostgreSQL khong phan hoi sau 30 giay."
    exit 1
}
Write-Host "PostgreSQL da san sang!" -ForegroundColor Green

Write-Host "=== 3. Quet lai Tap B (queries/ngoai/) vao queries.csv ===" -ForegroundColor Cyan
& $Py split_dataset.py --scan-external

Write-Host "=== 4. Nap CSDL (load_db.py --reset) ===" -ForegroundColor Cyan
& $Py load_db.py --reset

Write-Host "=== 5. Chuan hoa, tinh thang s, tao f_all, dung HNSW & 6 kiem tra (build_index.py) ===" -ForegroundColor Cyan
& $Py build_index.py

Write-Host "=== 6. Chay danh gia day du ONLINE tren PostgreSQL (evaluate.py: E1..E5 + E7) ===" -ForegroundColor Cyan
& $Py evaluate.py

Write-Host "=== 7. Xuat ban sao luu CSDL (csdl_dpt_dump.sql) ===" -ForegroundColor Cyan
cmd /c "docker exec csdl-dpt pg_dump -U postgres csdl_dpt > csdl_dpt_dump.sql"
$dumpSizeMB = [math]::Round((Get-Item "csdl_dpt_dump.sql").Length / 1MB, 2)
Write-Host "Da xuat csdl_dpt_dump.sql ($dumpSizeMB MB)." -ForegroundColor Green

Write-Host "`nHOAN TAT TOAN BO PIPELINE CSDL & DANH GIA!" -ForegroundColor Green
Write-Host "De mo Demo Web, chay: .\.venv\Scripts\python.exe web_app.py" -ForegroundColor Yellow
