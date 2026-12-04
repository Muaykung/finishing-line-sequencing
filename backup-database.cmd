@echo off
powershell.exe -NoProfile -File "%~dp0backup-database.ps1"
set "trolleyBackupExit=%ERRORLEVEL%"
pause
exit /b %trolleyBackupExit%
