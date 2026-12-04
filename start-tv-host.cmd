@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -File "%~dp0start-tv-host.ps1" %*
if errorlevel 1 pause
