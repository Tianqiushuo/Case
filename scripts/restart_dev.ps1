# Restart MySQL + DW case assistant API + Vite
# Usage: powershell -ExecutionPolicy Bypass -File D:\Codes\xr_base_api\dw_api\scripts\restart_dev.ps1

$ErrorActionPreference = "Continue"

$ApiDir = "D:\Codes\xr_base_api\dw_api"
$WebDir = "D:\Codes\xr_base_web\dw_web"
$ApiPorts = @(8001, 8002)
$WebPort = 5173
$MysqlService = "MySQL83"
$ViteConfig = "D:\Codes\xr_base_web\dw_web\vite.config.ts"
$WebUrl = "http://127.0.0.1:$WebPort/case/"
$ApiPort = 8002

function Write-Step([string]$Message) {
    Write-Host "[$(Get-Date -Format 'HH:mm:ss')] $Message" -ForegroundColor Cyan
}

function Get-PortPids([int]$Port) {
    $pids = @()
    try {
        $pids = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty OwningProcess -Unique
    } catch {
        $lines = netstat -ano | Select-String ":$Port\s+.*LISTENING"
        foreach ($line in $lines) {
            if ($line -match '\s+(\d+)\s*$') { $pids += [int]$Matches[1] }
        }
    }
    return $pids | Where-Object { $_ -gt 0 } | Select-Object -Unique
}

function Test-PortListening([int]$Port) {
    return [bool](Get-PortPids -Port $Port)
}

function Test-PortHealthy([int]$Port) {
    try {
        $resp = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/api/health" -UseBasicParsing -TimeoutSec 2
        return $resp.StatusCode -eq 200
    } catch { return $false }
}

function Stop-ProcessesByCommandLine([string]$Pattern, [string]$Label) {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -and $_.CommandLine -match $Pattern } |
        ForEach-Object {
            Write-Step "Kill $Label PID=$($_.ProcessId)"
            taskkill /F /PID $_.ProcessId /T 2>$null | Out-Null
        }
}

function Stop-PortListeners([int]$Port, [string]$Label) {
    foreach ($targetPid in @(Get-PortPids -Port $Port)) {
        Write-Step "Kill $Label on port ${Port}, PID=$targetPid"
        taskkill /F /PID $targetPid /T 2>$null | Out-Null
    }
}

function Wait-PortFree([int]$Port, [int]$TimeoutSec = 15) {
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        if (-not (Test-PortListening -Port $Port)) { return $true }
        Start-Sleep -Milliseconds 400
    }
    return -not (Test-PortListening -Port $Port)
}

function Start-MySqlService {
    $svc = Get-Service -Name $MysqlService -ErrorAction SilentlyContinue
    if (-not $svc) {
        Write-Host "WARN: service $MysqlService not found" -ForegroundColor Yellow
        return $false
    }
    if ($svc.Status -eq "Running") {
        Write-Step "MySQL already running"
        return $true
    }

    Write-Step "Start MySQL service $MysqlService ..."
    try {
        Start-Service -Name $MysqlService -ErrorAction Stop
    } catch {
        Write-Host "Need admin to start MySQL. Elevating..." -ForegroundColor Yellow
        Start-Process powershell -Verb RunAs -ArgumentList "-Command", "net start $MysqlService" -Wait
    }

    Start-Sleep -Seconds 3
    $svc.Refresh()
    if ($svc.Status -eq "Running") {
        Write-Host "MySQL ready on 3306" -ForegroundColor Green
        return $true
    }
    Write-Host "ERROR: MySQL not running. Run as Administrator: net start $MysqlService" -ForegroundColor Red
    return $false
}

function Set-ViteProxyPort([int]$Port) {
    if (-not (Test-Path $ViteConfig)) { return }
    $text = Get-Content $ViteConfig -Raw
    $text = $text -replace "target: 'http://127\.0\.0\.1:\d+'", "target: 'http://127.0.0.1:$Port'"
    Set-Content -Path $ViteConfig -Value $text -NoNewline
}

function Wait-ApiDbHealthy([int]$Port, [int]$TimeoutSec = 30) {
    $url = "http://127.0.0.1:$Port/api/health/db"
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        try {
            $resp = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 3
            if ($resp.StatusCode -eq 200) { return $true }
        } catch {
            Start-Sleep -Milliseconds 800
        }
    }
    return $false
}

function Wait-WebReady([int]$TimeoutSec = 45) {
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        try {
            $resp = Invoke-WebRequest -Uri $WebUrl -UseBasicParsing -TimeoutSec 3
            if ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 500) { return $true }
        } catch {
            Start-Sleep -Milliseconds 1000
        }
    }
    return $false
}

function Pick-ApiPort {
    foreach ($port in $ApiPorts) {
        if (-not (Test-PortListening -Port $port)) { return $port }
        if (Test-PortHealthy -Port $port) { return $port }
    }
    return $ApiPorts[-1]
}

Write-Step "=== 1/4 MySQL ==="
if (-not (Start-MySqlService)) { exit 1 }

Write-Step "=== 2/4 Stop old API / Web ==="
Stop-ProcessesByCommandLine "uvicorn.*app\.main:app" "API"
Stop-ProcessesByCommandLine "vite" "Vite"
foreach ($port in $ApiPorts) { Stop-PortListeners -Port $port -Label "API" }
Stop-PortListeners -Port $WebPort -Label "Vite"
Start-Sleep -Seconds 2

$ApiPort = Pick-ApiPort
if (Test-PortListening -Port $ApiPort) {
    if (-not (Test-PortHealthy -Port $ApiPort)) {
        Stop-PortListeners -Port $ApiPort -Label "API"
        Start-Sleep -Seconds 1
        $ApiPort = Pick-ApiPort
    }
}
if (Test-PortListening -Port $ApiPort -and -not (Test-PortHealthy -Port $ApiPort)) {
    Write-Host "WARN: port $ApiPort occupied but unhealthy, use $($ApiPorts[-1])" -ForegroundColor Yellow
    $ApiPort = $ApiPorts[-1]
}

Set-ViteProxyPort -Port $ApiPort

Write-Step "=== 3/4 Start API on port $ApiPort (APP_ENV=development) ==="
if (-not (Test-PortListening -Port $ApiPort)) {
    $apiCmd = "Set-Location '$ApiDir'; `$env:APP_ENV='development'; Write-Host 'DW Case API -> http://127.0.0.1:$ApiPort (APP_ENV=development)' -ForegroundColor Green; python -m uvicorn app.main:app --host 127.0.0.1 --port $ApiPort"
    Start-Process powershell -ArgumentList "-NoExit", "-Command", $apiCmd
}

Write-Step "Wait API + DB..."
if (Wait-ApiDbHealthy -Port $ApiPort) {
    Write-Host "API+DB ready: http://127.0.0.1:$ApiPort/api/health/db" -ForegroundColor Green
} else {
    Write-Host "ERROR: API or DB not ready. Check MySQL and API window." -ForegroundColor Red
    exit 1
}

Write-Step "=== 4/4 Start Web on port $WebPort ==="
if (-not (Test-PortListening -Port $WebPort)) {
    $webCmd = "Set-Location '$WebDir'; Write-Host 'DW Case Web -> $WebUrl' -ForegroundColor Green; npm run dev"
    Start-Process powershell -ArgumentList "-NoExit", "-Command", $webCmd
}

if (Wait-WebReady) {
    Write-Host "Web ready: $WebUrl" -ForegroundColor Green
} else {
    Write-Host "Web starting... open $WebUrl shortly" -ForegroundColor Yellow
}

Write-Step "=== Done ==="
Write-Host "App:  $WebUrl"
Write-Host "API:  http://127.0.0.1:$ApiPort/docs"
