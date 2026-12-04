@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup-advisor.ps1" %*
set "trolley_setup_result=%errorlevel%"
pause
exit /b %trolley_setup_result%
