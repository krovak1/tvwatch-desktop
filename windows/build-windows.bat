@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File build-windows.ps1
pause
