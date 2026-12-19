@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
    python tools\edgelab_nq.py --pick
) else (
    py -3 tools\edgelab_nq.py --pick
)
pause
