@echo off
setlocal
cd /d "%~dp0.."
set "PYTHONUTF8=1"
if not exist ".tmp" mkdir ".tmp"
set "TEMP=%~dp0..\.tmp"
set "TMP=%~dp0..\.tmp"
if not defined AUTODOCOCR_CONFIG if exist "config.local.json" set "AUTODOCOCR_CONFIG=%~dp0..\config.local.json"
"%~dp0..\.venv\Scripts\python.exe" -m uvicorn autodococr.api:app --host 127.0.0.1 --port 8000 --workers 1
