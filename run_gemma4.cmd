@echo off
set "LMS_MODEL_KEY=google/gemma-4-26b-a4b"
set "LMS_MODEL_ID=gemma4-ocr"
set "LMS_PYTHON_EXE=%~dp0gemma4_env\Scripts\python.exe"
set "LMS_MODEL_SCRIPT=%~dp0test_gemma4.py"
call "%~dp0run_lmstudio_model.cmd" %*
