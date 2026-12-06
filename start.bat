@echo off
cd /d "%~dp0"
conda run --no-capture-output -n verbosity python app.py
pause
