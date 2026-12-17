@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-factory-autostart.ps1" -Uninstall
pause
