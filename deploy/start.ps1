# Creates the secrets on first run, then builds and starts JOB HUNT. Run start.bat to use it.
Set-Location (Split-Path $PSScriptRoot)

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "Docker Desktop is needed. Install it from https://www.docker.com/products/docker-desktop/ and run start.bat again."
    exit 1
}
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker Desktop is not running. Open it, wait until it says it is running, and run start.bat again."
    exit 1
}

if (-not (Test-Path .env)) {
    docker volume inspect job-hunt_db *> $null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "A JOB HUNT database already exists, but its .env file is missing. Restore .env and run start.bat again."
        exit 1
    }
    function RandomBytes($n) {
        $b = New-Object byte[] $n
        $r = [System.Security.Cryptography.RandomNumberGenerator]::Create()
        $r.GetBytes($b); $r.Dispose()
        return ,$b
    }
    function Hex { return -join ((RandomBytes 24) | ForEach-Object { $_.ToString("x2") }) }
    $key = [Convert]::ToBase64String((RandomBytes 32)).Replace("+", "-").Replace("/", "_")
    $lines = Get-Content .env.example | ForEach-Object {
        if ($_ -match "^(POSTGRES_PASSWORD|OWNER_PASSWORD|APP_PASSWORD)=") { "$($Matches[1])=$(Hex)" }
        elseif ($_ -match "^ENCRYPTION_KEY=") { "ENCRYPTION_KEY=$key" }
        else { $_ }
    }
    [System.IO.File]::WriteAllLines((Join-Path (Get-Location) ".env"), [string[]]$lines)
    Write-Host "Created .env with new secrets. Keep a private copy of that file."
}

Write-Host "Starting JOB HUNT. The first start downloads and builds everything, which can take several minutes."
docker compose up -d --build --wait api worker
if ($LASTEXITCODE -ne 0) {
    Write-Host "It did not start. See what went wrong with: docker compose logs"
    exit 1
}
$url = ((Get-Content .env) -match "^APP_URL=")[0].Substring(8)
Write-Host "JOB HUNT is running at $url"
Start-Process $url
