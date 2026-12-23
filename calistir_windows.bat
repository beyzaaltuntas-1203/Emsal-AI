@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [HATA] .venv bulunamadi. Once Python 3.12 ile sanal ortam kurun.
    pause
    exit /b 1
)

if /I "%~1"=="demo" (
    ".venv\Scripts\python.exe" main.py --demo
) else if /I "%~1"=="test" (
    ".venv\Scripts\python.exe" main.py --test
) else if /I "%~1"=="gomme" (
    ".venv\Scripts\python.exe" main.py --gomme veri mevzuat
) else if /I "%~1"=="indir" (
    ".venv\Scripts\python.exe" main.py --indir
) else (
    ".venv\Scripts\python.exe" main.py
)
