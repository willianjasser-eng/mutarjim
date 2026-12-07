@echo off
chcp 65001 >nul
title Mutarjim - Install (light)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows\install.ps1" -Light
echo.
pause
