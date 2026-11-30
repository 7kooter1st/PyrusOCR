@echo off
setlocal
cd /d "%~dp0.."
set "OLLAMA_MODELS=%CD%\models\ollama"
set "OLLAMA_HOST=127.0.0.1:11434"
set "OLLAMA_MAX_LOADED_MODELS=1"
set "OLLAMA_NUM_PARALLEL=1"
set "OLLAMA_NO_CLOUD=1"
"%CD%\runtime\ollama\ollama.exe" serve
