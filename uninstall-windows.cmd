@echo off
rem Double-click to remove GPU Taxi Cloud from Windows
title GPU Taxi Cloud beta
if exist "%~dp0uninstall.ps1" goto uninstall
echo.
echo  Apri questo file dalla cartella di GPU Taxi Cloud, non da dentro il file ZIP
echo.
echo  Open this file from the GPU Taxi Cloud folder, not from inside the ZIP file
echo.
pause
exit /b 1
:uninstall
set "TAXI_HOME=%~dp0"
cd /d "%SystemRoot%"
rem One line, and no way back to this file: it is deleted while it runs
powershell -NoProfile -ExecutionPolicy Bypass -File "%TAXI_HOME%uninstall.ps1" & (goto) 2>nul
