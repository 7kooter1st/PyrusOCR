@echo off
set "LMS_MODEL_KEY=qwen/qwen3.8-27b"
set "LMS_MODEL_ID=qwen38-ocr"
set "LMS_PYTHON_EXE=%~dp0qwen38_env\Scripts\python.exe"
set "LMS_MODEL_SCRIPT=%~dp0test_qwen38.py"
call "%~dp0run_lmstudio_model.cmd" %*
