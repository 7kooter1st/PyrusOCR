@echo off
call "%~dp0deepseek_env\Scripts\activate.bat"
python "%~dp0test_deepseek.py" %*
