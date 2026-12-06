@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [HATA] .venv bulunamadi. Once Python 3.12 ile sanal ortam kurun.
    pause
    exit /b 1
)

if /I "%~1"=="demo" (
    ".venv\Scripts\python.exe" demo.py
) else if /I "%~1"=="test" (
    ".venv\Scripts\python.exe" -c "import lexagent_core, lexagent_mevzuat, lexagent_agents, lexagent_aym, kapsam, llm_saglayici, emsal_ajanlari, emsal_akis, dava_rehberi, emsal_app; [m.selftest() for m in (lexagent_core, lexagent_mevzuat, lexagent_agents, lexagent_aym, kapsam, llm_saglayici, emsal_ajanlari, emsal_akis, dava_rehberi, emsal_app)]; print('TUM TESTLER GECTI')"
) else if /I "%~1"=="gomme" (
    ".venv\Scripts\python.exe" gommeler_uret_v1.py veri mevzuat
) else (
    ".venv\Scripts\python.exe" emsal_app.py
)
