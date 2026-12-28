# Windows Setup Script for My AI Ecosystem & MiniCheese 9:16 Studio
# Run in PowerShell inside: D:\Antigravity\Ecosystem of AI Agents
$ErrorActionPreference = "Stop"

Write-Host "=== My AI Ecosystem (Windows Local Setup) ===" -ForegroundColor Cyan

# 1. Check Node.js
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Write-Warning "Node.js not found. Please install Node.js LTS (https://nodejs.org) or run: winget install OpenJS.NodeJS.LTS"
} else {
    Write-Host "[OK] Node.js: $(node -v)" -ForegroundColor Green
}

# 2. Check / Install FFmpeg
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Host "FFmpeg not found. Attempting install via winget..." -ForegroundColor Yellow
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
    } else {
        Write-Warning "Please install FFmpeg manually and add it to PATH."
    }
} else {
    Write-Host "[OK] FFmpeg ready" -ForegroundColor Green
}

# 3. Check Python & Create .venv
$pyCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pyCmd) { $pyCmd = Get-Command py -ErrorAction SilentlyContinue }
if (-not $pyCmd) {
    throw "Python 3.10-3.12 is required. Install from https://www.python.org/downloads/ and re-run setup.ps1."
}

if (-not (Test-Path ".\.venv")) {
    Write-Host "Creating Python virtual environment (.venv)..." -ForegroundColor Cyan
    & $pyCmd.Source -m venv .venv
}

$venvPy = ".\.venv\Scripts\python.exe"
$venvPip = ".\.venv\Scripts\pip.exe"

Write-Host "Installing CPU PyTorch + earshot[listen] + Studio dependencies..." -ForegroundColor Cyan
& $venvPy -m pip install --upgrade pip
& $venvPip install torch --index-url https://download.pytorch.org/whl/cpu
& $venvPip install "earshot[listen] @ git+https://github.com/Leonxlnx/earshot"
& $venvPip install -r requirements.txt

Write-Host "Installing Playwright Chromium browser..." -ForegroundColor Cyan
& $venvPy -m playwright install chromium

Write-Host "Fetching earshot listening models (once)..." -ForegroundColor Cyan
& .\.venv\Scripts\earshot.exe doctor --fetch

Write-Host "`n=== Setup Complete! ===" -ForegroundColor Green
Write-Host "1) Start Dashboard:  node server.mjs  (then open http://localhost:4321)"
Write-Host "2) Render with Fola: .\.venv\Scripts\python.exe studio\render_episode.py studio\episodes\ep01-ai-marketing-trap.json --audio your_fola.wav"
