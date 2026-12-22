# One-time setup for Windows. Run from the project root:
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

function Need($cmd, $hint) {
  if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { Write-Host "MISSING: $cmd  ->  $hint" -ForegroundColor Red; exit 1 }
}
Need "py" "winget install -e --id Python.Python.3.11   (then reopen PowerShell)"
Need "node" "winget install -e --id OpenJS.NodeJS.LTS"
Need "ffmpeg" "winget install -e --id Gyan.FFmpeg"
Need "docker" "winget install -e --id Docker.DockerDesktop"
py -3.11 --version | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Host "Python 3.11 is required: winget install -e --id Python.Python.3.11" -ForegroundColor Red; exit 1 }

Write-Host "`n[1/5] Creating virtual environment" -ForegroundColor Cyan
if (-not (Test-Path ".venv")) { py -3.11 -m venv .venv }
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install --upgrade pip

Write-Host "`n[2/5] Installing PyTorch" -ForegroundColor Cyan
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
  Write-Host "NVIDIA GPU detected -> CUDA build"
  & $py -m pip install torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cu121
} else {
  Write-Host "No NVIDIA GPU -> CPU build"
  & $py -m pip install torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cpu
}

Write-Host "`n[3/5] Installing Python packages (this takes a few minutes)" -ForegroundColor Cyan
& $py -m pip install -r requirements.txt

Write-Host "`n[4/5] Installing frontend packages" -ForegroundColor Cyan
Push-Location frontend; npm install; Pop-Location

Write-Host "`n[5/5] Creating .env" -ForegroundColor Cyan
if (-not (Test-Path ".env")) {
  $key = & $py -c "import secrets; print(secrets.token_hex(32))"
  (Get-Content ".env.example" -Raw) -replace "SECRET_KEY=change-me", "SECRET_KEY=$key" | Set-Content ".env" -Encoding utf8
  Write-Host ".env created with a random SECRET_KEY"
} else { Write-Host ".env already exists, left unchanged" }

Write-Host "`nSetup finished. Next: edit .env (add HF_TOKEN), then run scripts\download_models.py, then start_all.bat" -ForegroundColor Green
