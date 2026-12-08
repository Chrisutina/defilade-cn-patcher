@echo off
chcp 65001 >nul
title Defilade Demo - 简体中文一键安装工具
if exist "%~dp0Defilade-CN-Patcher.exe" goto :run_exe
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0src\bootstrap.ps1" -Action install %*
exit /b %ERRORLEVEL%

:run_exe
"%~dp0Defilade-CN-Patcher.exe" --action install %*
exit /b %ERRORLEVEL%
