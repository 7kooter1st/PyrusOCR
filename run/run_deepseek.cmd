@echo off
call "%~dp0..\deepseek_env\Scripts\activate.bat"
python "%~dp0..\test_model\test_deepseek.py" %*
