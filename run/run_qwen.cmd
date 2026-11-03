@echo off
call "%~dp0..\qwen_env\Scripts\activate.bat"
python "%~dp0..\test_model\test_qwen.py" %*
