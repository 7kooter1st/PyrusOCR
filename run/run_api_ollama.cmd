@echo off
setlocal
set "AUTODOCOCR_CONFIG=%~dp0..\config.ollama.example.json"
call "%~dp0run_api.cmd"
