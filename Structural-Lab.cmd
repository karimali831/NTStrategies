@echo off
setlocal
python -B "%~dp0tools\structural_lab.py" %*
if errorlevel 1 pause
