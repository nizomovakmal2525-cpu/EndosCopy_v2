# Windows Local Dependencies

## Redis

Install the portable Redis build:

```powershell
winget install --id taizod1024.redis-windows-fork -e --accept-package-agreements --accept-source-agreements
```

Start Redis for local development:

```powershell
.\scripts\start_redis_windows.ps1
```

The script starts Redis on `localhost:6379` and stores runtime files in
`.runtime\redis`.

## Docker Desktop

Docker Desktop is installed per user on Windows because the all-users installer
can fail with `-5` on this machine. Use the helper script:

```powershell
.\scripts\install_docker_desktop_admin.ps1
```

After installation, open a new terminal if `docker --version` is not available
immediately.

Production deployment still uses:

```powershell
docker compose --env-file .env.production up -d --build
```
