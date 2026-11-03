@echo off
set "PYTHONUTF8=1"
call "%~dp0..\paddle_env\Scripts\activate.bat"
python "%~dp0..\test_model\test_paddle.py" %*
