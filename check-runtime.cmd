@echo off
powershell.exe -NoProfile -File "%~dp0check-runtime.ps1" -Report %*
pause
