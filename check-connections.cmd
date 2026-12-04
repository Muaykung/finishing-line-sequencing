@echo off
cd /d "%~dp0"
if not exist "%~dp0.venv\Scripts\python.exe" (
 echo Run setup-advisor.cmd first to prepare application dependencies.
 pause
 exit /b 1
)
"%~dp0.venv\Scripts\python.exe" "%~dp0connection_setup.py" --check
set "trolley_check_result=%errorlevel%"
pause
exit /b %trolley_check_result%
