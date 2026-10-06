@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
set "LMS=%USERPROFILE%\.lmstudio\bin\lms.exe"

if not defined LMS_MODEL_KEY (
    echo LMS_MODEL_KEY is not configured.
    exit /b 2
)
if not defined LMS_MODEL_ID exit /b 2
if not defined LMS_PYTHON_EXE exit /b 2
if not defined LMS_MODEL_SCRIPT exit /b 2

if not exist "%LMS%" (
    echo LM Studio CLI not found: "%LMS%"
    exit /b 1
)

if not exist "%LMS_PYTHON_EXE%" (
    echo Python environment not found: "%LMS_PYTHON_EXE%"
    exit /b 1
)

echo Starting LM Studio...
"%LMS%" daemon up
if errorlevel 1 exit /b %errorlevel%

echo Switching to %LMS_MODEL_KEY%...
"%LMS%" unload --all >nul 2>&1
"%LMS%" load "%LMS_MODEL_KEY%" --identifier "%LMS_MODEL_ID%" --context-length 8192 --parallel 1 --yes
if errorlevel 1 exit /b %errorlevel%

"%LMS%" server start --port 1234 --bind 127.0.0.1
if errorlevel 1 exit /b %errorlevel%

"%LMS_PYTHON_EXE%" "%LMS_MODEL_SCRIPT%" %*
exit /b %errorlevel%
