@echo off
chcp 65001 >nul
title Defilade Demo - 一键无损还原英文原版
if exist "%~dp0Defilade-CN-Patcher.exe" goto :run_exe
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0src\bootstrap.ps1" -Action restore %*
exit /b %ERRORLEVEL%

:run_exe
"%~dp0Defilade-CN-Patcher.exe" --action restore %*
exit /b %ERRORLEVEL%
