# Starts or stops the whole site on this computer: API, website and analysis worker.
# Used by start-site.cmd and stop-site.cmd in the project folder.
param([ValidateSet('start', 'stop')][string]$Action = 'start')

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$logs = Join-Path $backend 'data\logs'
$siteUrl = 'http://localhost:3000/login'
$readyUrl = 'http://localhost:8000/api/v1/health/ready'

function Test-Ours($process) {
    $process -and $process.CommandLine -and
    $process.CommandLine.IndexOf($root + '\', [StringComparison]::OrdinalIgnoreCase) -ge 0
}

# The programs listening on a port, with their command lines.
function Get-PortProcess([int]$port) {
    $ids = @(Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty OwningProcess -Unique)
    foreach ($id in $ids) { Get-CimInstance Win32_Process -Filter "ProcessId=$id" }
}

function Get-Worker {
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
        Where-Object { (Test-Ours $_) -and $_.CommandLine -match 'app\.cli worker' }
}

# True when this project already runs on the port. Never touches another program.
function Test-Running([int]$port) {
    $found = @(Get-PortProcess $port)
    if ($found.Count -eq 0) { return $false }
    if (@($found | Where-Object { -not (Test-Ours $_) }).Count -gt 0) {
        throw "Port $port is used by another program ($($found[0].Name)). Close it and try again."
    }
    return $true
}

function Start-Part([string]$name, [string]$exe, [string]$arguments, [string]$folder) {
    Write-Host "Starting $name..."
    Start-Process -FilePath $exe -ArgumentList $arguments -WorkingDirectory $folder `
        -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs "$name.log") `
        -RedirectStandardError (Join-Path $logs "$name-errors.log")
}

function Wait-Url([string]$url, [string]$name) {
    $deadline = (Get-Date).AddSeconds(120)
    while ((Get-Date) -lt $deadline) {
        try {
            $null = Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 60
            return
        } catch { Start-Sleep -Seconds 1 }
    }
    throw "The $name did not start. See the files in $logs"
}

function Start-Site {
    $python = Join-Path $backend '.venv\Scripts\python.exe'
    $workerPython = Join-Path $backend '.venv-worker\Scripts\python.exe'
    $next = Join-Path $frontend 'node_modules\next\dist\bin\next'
    $node = Join-Path $env:ProgramFiles 'nodejs\node.exe'
    if (-not (Test-Path $node)) {
        $command = Get-Command node.exe -ErrorAction SilentlyContinue
        if (-not $command) { throw 'Node.js is not installed. See README.md.' }
        $node = $command.Source
    }
    foreach ($needed in $python, $next) {
        if (-not (Test-Path $needed)) { throw "Not installed yet: $needed. See README.md." }
    }
    $apiRunning = Test-Running 8000
    $webRunning = Test-Running 3000
    New-Item -ItemType Directory -Force $logs | Out-Null

    if (-not $apiRunning) { Start-Part 'api' $python '-m app.cli serve' $backend }
    if (-not $webRunning) { Start-Part 'website' $node "`"$next`" dev" $frontend }
    $hasWorker = Test-Path $workerPython
    if ($hasWorker -and -not (Get-Worker)) {
        $env:YOLO_OFFLINE = 'true'
        Start-Part 'worker' $workerPython '-m app.cli worker' $backend
    }

    Write-Host 'Waiting for the site (up to two minutes)...'
    Wait-Url $readyUrl 'API'
    Wait-Url $siteUrl 'website'

    $chrome = @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA) |
        Where-Object { $_ } |
        ForEach-Object { Join-Path $_ 'Google\Chrome\Application\chrome.exe' } |
        Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($chrome) { Start-Process $chrome $siteUrl } else { Start-Process $siteUrl }

    Write-Host ''
    Write-Host "The site is running: $siteUrl" -ForegroundColor Green
    if (-not $hasWorker) {
        Write-Host 'Photo analysis is NOT installed on this computer. See backend/README.md.' -ForegroundColor Yellow
    } elseif (-not (Get-Worker)) {
        Write-Host "Photo analysis stopped. See worker-errors.log in $logs" -ForegroundColor Yellow
    }
    Write-Host 'You can close this window. To stop the site, open stop-site.cmd.'
}

function Stop-Site {
    $ours = @(@(Get-PortProcess 3000) + @(Get-PortProcess 8000) + @(Get-Worker) | Where-Object { Test-Ours $_ })
    if ($ours.Count -eq 0) { Write-Host 'The site is not running.'; return }
    foreach ($process in $ours) {
        Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
    }
    for ($i = 0; $i -lt 20; $i++) {
        $left = @(@(Get-PortProcess 3000) + @(Get-PortProcess 8000) + @(Get-Worker) | Where-Object { Test-Ours $_ })
        if ($left.Count -eq 0) { Write-Host 'The site is stopped.' -ForegroundColor Green; return }
        Start-Sleep -Milliseconds 500
    }
    throw 'Some programs are still running. Try again.'
}

try {
    if ($Action -eq 'start') { Start-Site } else { Stop-Site }
} catch {
    Write-Host ''
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
