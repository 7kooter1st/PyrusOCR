@echo off
setlocal
chcp 65001 >nul
set "LMS=%USERPROFILE%\.lmstudio\bin\lms.exe"

if not exist "%LMS%" (
    echo LM Studio CLI not found: "%LMS%"
    exit /b 1
)

"%LMS%" daemon up
if errorlevel 1 exit /b %errorlevel%

call :download "google/gemma-4-26b-a4b@q8_0" "Gemma 4 26B A4B Q8_0"
if errorlevel 1 exit /b %errorlevel%

call :download "qwen/qwen3.8-27b@q8_0" "Qwen3.8 27B Q8_0"
if errorlevel 1 exit /b %errorlevel%

echo All models are downloaded.
exit /b 0

:download
echo Downloading %~2...
:retry
"%LMS%" get %~1 --yes
if not errorlevel 1 exit /b 0
echo Download interrupted. Retrying in 10 seconds...
timeout /t 10 /nobreak >nul
goto retry
