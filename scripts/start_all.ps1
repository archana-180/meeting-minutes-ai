# Starts PostgreSQL + Redis (Docker), the API, the Celery worker and the frontend, each in its own window.
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not (Test-Path ".env")) { Write-Host "No .env file. Run scripts\setup.ps1 first." -ForegroundColor Red; exit 1 }

docker compose up -d
Write-Host "Waiting for PostgreSQL..."
for ($i = 0; $i -lt 30; $i++) {
  $s = docker inspect -f "{{.State.Health.Status}}" mm_postgres 2>$null
  if ($s -eq "healthy") { break }
  Start-Sleep -Seconds 2
}

$activate = ". '$root\.venv\Scripts\Activate.ps1'"
Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$root'; $activate; `$host.UI.RawUI.WindowTitle='MM API'; uvicorn backend.main:app --host 127.0.0.1 --port 8000"
Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$root'; $activate; `$host.UI.RawUI.WindowTitle='MM Worker'; celery -A workers.celery_app worker --pool=solo --loglevel=info"
Start-Process powershell -ArgumentList "-NoExit","-Command","cd '$root\frontend'; `$host.UI.RawUI.WindowTitle='MM Frontend'; npm run dev"

Start-Sleep -Seconds 6
Start-Process "http://localhost:5173"
Write-Host "Frontend: http://localhost:5173   API docs: http://localhost:8000/docs" -ForegroundColor Green
