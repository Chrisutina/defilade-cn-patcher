@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

echo [构建] 正在使用 PyInstaller 打包免依赖单文件 Defilade-CN-Patcher.exe ...
python -m pip install --quiet zstandard pyinstaller
python -m PyInstaller --noconfirm --onefile --console --name Defilade-CN-Patcher --add-data "data;data" src\patcher.py

if exist "dist\Defilade-CN-Patcher.exe" (
    copy /Y "dist\Defilade-CN-Patcher.exe" "Defilade-CN-Patcher.exe" >nul
    python tools\package_release.py
    echo [完成] 已生成 Defilade-CN-Patcher.exe 与 release\ 整合压缩包！
) else (
    echo [失败] 未生成可执行文件，请检查上方输出。
)
pause
