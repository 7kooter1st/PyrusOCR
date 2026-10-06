@echo off
set "PYTHONUTF8=1"
call "%~dp0paddle_env\Scripts\activate.bat"
python "%~dp0test_paddle.py" %*
