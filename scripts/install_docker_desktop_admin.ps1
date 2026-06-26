$ErrorActionPreference = "Stop"

$docker = Get-Command docker -ErrorAction SilentlyContinue
if ($docker) {
    docker --version
    Write-Host "Docker Desktop is already available."
    exit 0
}

$installer = Get-ChildItem -Path (Join-Path $env:LOCALAPPDATA "Temp\WinGet") `
    -Recurse `
    -Filter "Docker%20Desktop%20Installer.exe" `
    -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1 -ExpandProperty FullName

if (-not $installer) {
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if (-not $winget) {
        throw "winget was not found. Install App Installer from Microsoft Store, then rerun this script."
    }

    $downloadDir = Join-Path $env:TEMP "DockerDesktopInstaller"
    New-Item -ItemType Directory -Force -Path $downloadDir | Out-Null
    winget download --id Docker.DockerDesktop -e --download-directory $downloadDir --accept-package-agreements --accept-source-agreements

    $installer = Get-ChildItem -Path $downloadDir -Recurse -Filter "Docker*Installer*.exe" |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1 -ExpandProperty FullName
}

if (-not $installer) {
    throw "Docker Desktop installer was not found after download."
}

& $installer install --user --quiet --accept-license --backend=wsl-2 --no-windows-containers
if ($LASTEXITCODE -ne 0) {
    throw "Docker Desktop installer failed with exit code $LASTEXITCODE."
}

$dockerDesktop = Join-Path $env:LOCALAPPDATA "Programs\DockerDesktop\Docker Desktop.exe"
if (Test-Path $dockerDesktop) {
    Start-Process -FilePath $dockerDesktop
}

$dockerBin = Join-Path $env:LOCALAPPDATA "Programs\DockerDesktop\resources\bin\docker.exe"
if (Test-Path $dockerBin) {
    & $dockerBin --version
    Write-Host "Docker Desktop installed. New terminals should pick up docker from PATH automatically."
} else {
    Write-Host "Docker Desktop installed, but docker.exe was not found in the expected per-user path."
}
