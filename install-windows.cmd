@echo off
rem Double-click to install GPU Taxi Cloud on Windows
title GPU Taxi Cloud beta
if exist "%~dp0install.ps1" goto install
echo.
echo  Prima estrai il file ZIP: clic destro sul file, Estrai tutto. Poi apri la cartella estratta e riprova
echo.
echo  Extract the ZIP first: right-click the file, Extract All. Then open the extracted folder and try again
echo.
pause
exit /b 1
:install
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
if errorlevel 1 pause
