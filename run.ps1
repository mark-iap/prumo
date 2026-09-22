$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path .venv\Scripts\python.exe)) {
    python -m venv .venv
    .\.venv\Scripts\python -m pip install -r requirements.txt
}
$env:PYTHONPATH = "src"
& .\.venv\Scripts\python -m prumo @args
