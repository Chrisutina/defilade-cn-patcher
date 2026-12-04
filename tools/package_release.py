#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""将编译好的 Defilade-CN-Patcher.exe 与一键批处理、词库打包为标准 UTF-8 文件名 ZIP 发行包。"""

import hashlib
import os
from pathlib import Path
import sys
import zipfile

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
DIST_EXE = ROOT / "dist" / "Defilade-CN-Patcher.exe"
if not DIST_EXE.is_file():
    DIST_EXE = ROOT / "Defilade-CN-Patcher.exe"
if not DIST_EXE.is_file():
    raise FileNotFoundError("未找到编译产物 Defilade-CN-Patcher.exe，请先执行 PyInstaller 编译。")

tag = os.environ.get("RELEASE_TAG", "v1.0.0").strip() or "v1.0.0"
if not tag.startswith("v"):
    tag = "v1.0.0"

rel_dir = ROOT / "release"
rel_dir.mkdir(parents=True, exist_ok=True)
zip_name = f"Defilade-CN-Patcher-{tag}-win64.zip"
zip_path = rel_dir / zip_name

prefix = f"Defilade-CN-Patcher-{tag}"
items = [
    (DIST_EXE, f"{prefix}/Defilade-CN-Patcher.exe"),
    (ROOT / "一键安装汉化.bat", f"{prefix}/一键安装汉化.bat"),
    (ROOT / "一键还原原版.bat", f"{prefix}/一键还原原版.bat"),
    (ROOT / "README.md", f"{prefix}/README.md"),
    (ROOT / "LICENSE", f"{prefix}/LICENSE"),
    (ROOT / "data" / "zh_strings.json", f"{prefix}/data/zh_strings.json"),
    (ROOT / "data" / "zh_ui_atr.json", f"{prefix}/data/zh_ui_atr.json"),
    (ROOT / "data" / "tutorial_zh.json", f"{prefix}/data/tutorial_zh.json"),
]

with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
    for src, arcname in items:
        if not src.is_file():
            raise FileNotFoundError(f"缺少打包文件: {src}")
        zf.write(src, arcname=arcname)

sha256 = hashlib.sha256(zip_path.read_bytes()).hexdigest().upper()
sums_path = rel_dir / "SHA256SUMS.txt"
sums_path.write_text(f"{sha256}  {zip_name}\n", encoding="utf-8")

print(f"[打包完成] {zip_path} ({zip_path.stat().st_size / (1024*1024):.2f} MB)")
print(f"[SHA-256 ] {sha256}")
