param(
    [int]$Port = 6379
)

$ErrorActionPreference = "Stop"

function Find-RedisBinary {
    param([string]$Name)

    $command = Get-Command $Name -ErrorAction SilentlyContinue
    if ($command) {
        return $command.Source
    }

    $packagesRoot = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
    if (Test-Path $packagesRoot) {
        $match = Get-ChildItem -Path $packagesRoot -Recurse -Filter "$Name.exe" -ErrorAction SilentlyContinue |
            Select-Object -First 1 -ExpandProperty FullName
        if ($match) {
            return $match
        }
    }

    throw "$Name.exe was not found. Install Redis with: winget install --id taizod1024.redis-windows-fork -e"
}

$redisServer = Find-RedisBinary "redis-server"
$redisCli = Find-RedisBinary "redis-cli"
$projectRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$runtimeDir = Join-Path $projectRoot ".runtime\redis"
$logFile = Join-Path $runtimeDir "redis.log"

New-Item -ItemType Directory -Force -Path $runtimeDir | Out-Null

$listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if (-not $listener) {
    Start-Process `
        -FilePath $redisServer `
        -ArgumentList @("--port", "$Port", "--dir", $runtimeDir, "--dbfilename", "dump.rdb", "--logfile", $logFile) `
        -WorkingDirectory $runtimeDir `
        -WindowStyle Hidden
    Start-Sleep -Seconds 2
}

& $redisCli -p $Port ping
Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
    Select-Object LocalAddress, LocalPort, OwningProcess
