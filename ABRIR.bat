@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe (
  python -m venv .venv
  if errorlevel 1 (
    echo Nao foi possivel criar o ambiente. Instale Python 3.11 ou mais novo e tente de novo.
    pause
    exit /b 1
  )
  .venv\Scripts\python.exe -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Nao foi possivel preparar o Prumo.
    pause
    exit /b 1
  )
)
set PYTHONPATH=%~dp0src
start "" "%~dp0.venv\Scripts\pythonw.exe" -m prumo
