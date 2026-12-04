@echo off
chcp 65001 >nul
title Defilade Demo - 一键无损还原英文原版
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0src\bootstrap.ps1" -Action restore %*
