#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""将编译好的 Defilade-CN-Patcher.exe 与一键批处理、词库、引导脚本打包为标准 UTF-8 文件名 ZIP 发行包。"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import sys
import zipfile


def default_tag(root: Path) -> str:
    patcher_py = root / "src" / "patcher.py"
    if patcher_py.is_file():
        m = re.search(r'^PATCH_VERSION\s*=\s*"([^"]+)"', patcher_py.read_text(encoding="utf-8"), re.M)
        if m:
            return f"v{m.group(1)}"
    return "v1.0.1"


def package_release(root: Path, exe_path: Path, tag: str, out_dir: Path) -> tuple[Path, str]:
    if not exe_path.is_file():
        raise FileNotFoundError(f"未找到编译产物: {exe_path}")

    tag = tag.strip()
    if not tag.startswith("v"):
        tag = default_tag(root)

    out_dir.mkdir(parents=True, exist_ok=True)
    zip_name = f"Defilade-CN-Patcher-{tag}-win64.zip"
    zip_path = out_dir / zip_name

    prefix = f"Defilade-CN-Patcher-{tag}"
    items = [
        (exe_path, f"{prefix}/Defilade-CN-Patcher.exe"),
        (root / "一键安装汉化.bat", f"{prefix}/一键安装汉化.bat"),
        (root / "一键还原原版.bat", f"{prefix}/一键还原原版.bat"),
        (root / "src" / "bootstrap.ps1", f"{prefix}/src/bootstrap.ps1"),
        (root / "README.md", f"{prefix}/README.md"),
        (root / "CHANGELOG.md", f"{prefix}/CHANGELOG.md"),
        (root / "LICENSE", f"{prefix}/LICENSE"),
        (root / "data" / "zh_strings.json", f"{prefix}/data/zh_strings.json"),
        (root / "data" / "zh_ui_atr.json", f"{prefix}/data/zh_ui_atr.json"),
        (root / "data" / "tutorial_zh.json", f"{prefix}/data/tutorial_zh.json"),
        (root / "data" / "patch_notes_zh.json", f"{prefix}/data/patch_notes_zh.json"),
    ]

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for src, arcname in items:
            if not src.is_file():
                raise FileNotFoundError(f"缺少打包文件: {src}")
            zf.write(src, arcname=arcname)

    sha256 = hashlib.sha256(zip_path.read_bytes()).hexdigest().upper()
    sums_path = out_dir / "SHA256SUMS.txt"
    sums_path.write_text(f"{sha256}  {zip_name}\n", encoding="utf-8")
    return zip_path, sha256


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    root = Path(__file__).resolve().parent.parent
    dist_exe = root / "dist" / "Defilade-CN-Patcher.exe"
    if not dist_exe.is_file():
        dist_exe = root / "Defilade-CN-Patcher.exe"
    if not dist_exe.is_file():
        raise FileNotFoundError("未找到编译产物 Defilade-CN-Patcher.exe，请先执行 PyInstaller 编译。")

    tag = os.environ.get("RELEASE_TAG", "").strip() or default_tag(root)
    zip_path, sha256 = package_release(root, dist_exe, tag, root / "release")
    print(f"[打包完成] {zip_path} ({zip_path.stat().st_size / (1024 * 1024):.2f} MB)")
    print(f"[SHA-256 ] {sha256}")


if __name__ == "__main__":
    main()
