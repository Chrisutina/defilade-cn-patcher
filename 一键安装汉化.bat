@echo off
chcp 65001 >nul
title Defilade Demo - 简体中文一键安装工具
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0src\bootstrap.ps1" -Action install %*
