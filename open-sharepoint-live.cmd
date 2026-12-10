@echo off
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0open-sharepoint-live.ps1" -KeepAlive
pause
