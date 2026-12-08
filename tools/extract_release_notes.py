#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 CHANGELOG.md 提取指定 Release Tag 的中文更新说明，供 GitHub Actions Release 正文使用。"""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys


SECTION_RE = re.compile(r"^## \[([^\]]+)\].*$", re.M)


def extract_notes(changelog_text: str, tag: str) -> str:
    matches = list(SECTION_RE.finditer(changelog_text))
    if not matches:
        raise ValueError("CHANGELOG.md 中未找到任何 '## [vX.Y.Z]' 版本段落。")

    norm_tag = tag.strip()
    if norm_tag.startswith("refs/tags/"):
        norm_tag = norm_tag[len("refs/tags/") :]

    target_idx = None
    for idx, m in enumerate(matches):
        ver = m.group(1).strip()
        if ver == norm_tag or ver.lstrip("v") == norm_tag.lstrip("v"):
            target_idx = idx
            break

    # 若通过 workflow_dispatch 在分支名（如 main）触发，回退取最新版本段落
    if target_idx is None:
        if not norm_tag.startswith("v"):
            target_idx = 0
        else:
            raise ValueError(f"CHANGELOG.md 中未找到版本 {norm_tag} 的更新说明。")

    start = matches[target_idx].start()
    end = matches[target_idx + 1].start() if target_idx + 1 < len(matches) else len(changelog_text)
    body = changelog_text[start:end].strip()
    body = re.sub(r"(?:\r?\n)+---+\s*$", "", body).strip()
    return body + "\n"


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="提取 CHANGELOG.md 指定版本的发布说明")
    parser.add_argument("--tag", required=True, help="目标标签，例如 v1.0.1")
    parser.add_argument("--changelog", default="CHANGELOG.md", help="CHANGELOG.md 路径")
    parser.add_argument("--output", required=True, help="输出 Markdown 文件路径")
    args = parser.parse_args()

    text = Path(args.changelog).read_text(encoding="utf-8")
    notes = extract_notes(text, args.tag)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(notes, encoding="utf-8")
    print(f"[发布说明] 已提取 {args.tag} 更新日志 -> {out_path} ({len(notes)} 字符)")


if __name__ == "__main__":
    main()
