@echo off
call "%~dp0qwen_env\Scripts\activate.bat"
python "%~dp0test_qwen.py" %*
