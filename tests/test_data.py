#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Data validation and coverage tests for Chinese localization JSON dictionaries."""

from __future__ import annotations

import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
sys.path.insert(0, str(ROOT / "src"))

import patcher  # noqa: E402

BBCODE_OPEN_COLOR_RE = re.compile(r"\[color=[^\]]+\]")


class TestLocalizationData(unittest.TestCase):
    def test_patch_notes_zh_exists_and_covers_demo_versions(self):
        path = DATA_DIR / "patch_notes_zh.json"
        self.assertTrue(path.is_file(), "data/patch_notes_zh.json must exist")
        notes = json.loads(path.read_text(encoding="utf-8"))
        self.assertIsInstance(notes, dict)

        expected = {
            "0.1.212": "2026-12-04",
            "0.1.211": "2026-12-03",
            "0.1.210": "2026-12-03",
        }
        for ver, date_str in expected.items():
            self.assertIn(ver, notes)
            text = notes[ver]
            lines = text.splitlines()
            self.assertGreaterEqual(len(lines), 5)
            self.assertEqual(lines[0], f"v{ver}")
            self.assertEqual(lines[1], date_str)
            self.assertTrue(any("\u4e00" <= ch <= "\u9fff" for ch in text))

        for ver in ("0.1.211", "0.1.210"):
            self.assertTrue(
                any(line.startswith("已知问题") for line in notes[ver].splitlines()),
                f"v{ver} must keep a heading starting with '已知问题' for known-issue styling",
            )

    def test_v01212_missing_strings_are_covered(self):
        zh = json.loads((DATA_DIR / "zh_strings.json").read_text(encoding="utf-8"))
        required_keys = [
            "Fill screen",
            "the battle, not the menus",
            "pauses the match for everyone",
            "pauses; you can still give orders",
            "[color=#9aa]SPACE[/color]     pause\n",
            "[color=#666]press on a trench's edge or open ground · drag to aim it[/color]\n",
            "[color=#9aa]5 6 7 8[/color]   trench / wire / mines / camo net\n",
            "[color=#9aa]SPACE[/color] pause   [color=#9aa]ESC[/color] menu",
            "[color=#9aa]B[/color] build   [color=#9aa]5-8[/color] trench/wire/mine/net\n",
            "[color=#9aa]TAB[/color] debug   [color=#9aa]SPACE[/color] pause   ",
            "[color=#666]LMB place · RMB or double-tap cancel · right-drag erase · B menu[/color]\n",
            "[color=#666]B build menu · LMB select · RMB order[/color]\n",
        ]
        for k in required_keys:
            self.assertIn(k, zh, f"Missing translation for: {k!r}")
            self.assertNotEqual(zh[k], k)

    def test_bbcode_and_format_specifiers_in_zh_strings(self):
        zh = json.loads((DATA_DIR / "zh_strings.json").read_text(encoding="utf-8"))
        bbcode_errors = []
        spec_errors = []
        for k, v in zh.items():
            if not isinstance(v, str):
                spec_errors.append((k, "non-string value"))
                continue
            if "[color=" in k or "[b]" in k:
                if patcher.get_specs(k) != patcher.get_specs(v):
                    spec_errors.append((k, f"specs {patcher.get_specs(k)} != {patcher.get_specs(v)}"))
                if patcher.BRACE_RE.findall(k) != patcher.BRACE_RE.findall(v):
                    spec_errors.append((k, "braces mismatch"))
                for tag in ("[b]", "[/b]", "[/color]"):
                    if k.count(tag) != v.count(tag):
                        bbcode_errors.append((k, f"tag {tag} count {k.count(tag)} != {v.count(tag)}"))
                if BBCODE_OPEN_COLOR_RE.findall(k) != BBCODE_OPEN_COLOR_RE.findall(v):
                    bbcode_errors.append((k, "color tag sequence mismatch"))
        self.assertEqual(spec_errors, [], f"Specifier errors: {spec_errors[:5]}")
        self.assertEqual(bbcode_errors, [], f"BBCode errors: {bbcode_errors[:5]}")


if __name__ == "__main__":
    unittest.main()
