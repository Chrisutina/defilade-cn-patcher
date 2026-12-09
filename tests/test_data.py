#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Data validation, property invariants, and coverage tests for Chinese localization JSON dictionaries."""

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
CJK_RE = re.compile(r"[\u4e00-\u9fff]")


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
            self.assertTrue(ver in notes, f"Missing patch notes for v{ver}")
            text = notes[ver]
            lines = text.splitlines()
            self.assertGreaterEqual(len(lines), 5)
            self.assertEqual(lines[0], f"v{ver}")
            self.assertEqual(lines[1], date_str)
            self.assertTrue(bool(CJK_RE.search(text)))

        for ver in ("0.1.211", "0.1.210"):
            self.assertTrue(
                any(line.startswith("已知问题") for line in notes[ver].splitlines()),
                f"v{ver} must keep a heading starting with '已知问题' for known-issue styling",
            )

    def test_build_cards_stats_fortifications_and_models_covered(self):
        zh = json.loads((DATA_DIR / "zh_strings.json").read_text(encoding="utf-8"))
        atr = json.loads((DATA_DIR / "zh_ui_atr.json").read_text(encoding="utf-8"))

        # 1. Previously custom-draw-starved build cards & tabs
        core_build_words = [
            "DEFENCES", "TRENCH", "WIRE", "BARRACKS", "FACTORY", "RESEARCH",
            "RIFLEMAN", "GUNNER", "MEDIC", "MARKSMAN", "TANK", "TECHNICAL",
            "HELIPAD", "ENGINEER", "ENGINEERS", "TUNNEL", "AIR STRIKE",
            "BUNKER", "SANDBAGS", "DIGGER", "OUTPOST", "BUILD",
        ]
        for w in core_build_words:
            self.assertTrue(w in zh, f"Core build word missing from zh_strings.json: {w!r}")
            self.assertTrue(bool(CJK_RE.search(zh[w])), f"Core build word not localized to Chinese: {w!r} -> {zh[w]!r}")

        # 2. Soldier rank FIGHTER must NOT be mistranslated as fighter jet ("战斗机")
        self.assertNotEqual(atr.get("FIGHTER"), "战斗机")
        self.assertNotEqual(zh.get("FIGHTER"), "战斗机")
        self.assertTrue(bool(CJK_RE.search(zh.get("FIGHTER", ""))))

        # 3. Model + Chinese short name vehicle/weapon cards
        model_cards = {
            "T-72": "T-72",
            "T-90": "T-90",
            "LEOPARD 2": "Leopard 2",
            "BMP": "BMP",
            "BMP-3": "BMP-3",
            "BRADLEY": "Bradley",
            "STRYKER": "Stryker",
            "BTR-80": "BTR-80",
            "TOS-1A": "TOS-1A",
            "KOZAK-5": "Kozak-5",
            "MAXXPRO": "MaxxPro",
            "GRAD": "Grad",
            "SCUD": "Scud",
            "JEEP": "Jeep",
            "RPG": "RPG",
            "MANPADS": "MANPADS",
            "MEDEVAC": "MEDEVAC",
            "IED": "IED",
        }
        for key, model_prefix in model_cards.items():
            self.assertTrue(key in zh, f"Model card missing from zh_strings.json: {key!r}")
            val = zh[key]
            self.assertTrue(model_prefix.lower() in val.lower(), f"{key!r} translation {val!r} should retain model {model_prefix!r}")
            self.assertTrue(bool(CJK_RE.search(val)), f"{key!r} translation {val!r} should include Chinese short name")
        # Preserve sandbox.gdc's `nm_c.begins_with("RPG")` invariant
        self.assertTrue(zh["RPG"].startswith("RPG"))

        # 4. Stats sheet, fortification placement errors, BBCode menus, RTS settings, v0.1.212 strings
        extra_required = [
            "Fill screen",
            "the battle, not the menus",
            "pauses the match for everyone",
            "pauses; you can still give orders",
            "DAMAGE",
            "TO DOWN",
            "HIS KIT",
            "HIS BODY",
            "MAIN GUN",
            "CANNON",
            "MENDS TRACKS",
            "TO KILL A TANK",
            "OFF THE MAP",
            "ON A ROAD OR A POINT",
            "NOT ON A TRENCH",
            "CANNOT BE DUG HERE",
            "TANK TRENCHES",
            "BUNKERS",
            "TRAINING IS OFF",
            "CUT OFF FROM ITS FOB",
            "DEFAULT ASSAULT",
            "FLANK L",
            "forward base",
            "[color=#9fd27a][b]unlimited[/b] credits[/color]",
            "\n[color=#9fd27a][b]ENTER[/b]  deploy[/color]",
            "[color=#9aa]SPACE[/color]     pause\n",
        ]
        for k in extra_required:
            self.assertTrue(k in zh, f"Missing translation for: {k!r}")
            self.assertNotEqual(zh[k], k)

    def test_bbcode_and_format_specifiers_in_zh_strings(self):
        zh = json.loads((DATA_DIR / "zh_strings.json").read_text(encoding="utf-8"))
        bbcode_errors = []
        spec_errors = []
        for k, v in zh.items():
            if not isinstance(v, str):
                spec_errors.append((k, "non-string value"))
                continue
            if patcher.get_specs(k) != patcher.get_specs(v):
                spec_errors.append((k, f"specs {patcher.get_specs(k)} != {patcher.get_specs(v)}"))
            if patcher.BRACE_RE.findall(k) != patcher.BRACE_RE.findall(v):
                spec_errors.append((k, "braces mismatch"))
            if "[color=" in k or "[b]" in k:
                for tag in ("[b]", "[/b]", "[/color]"):
                    if k.count(tag) != v.count(tag):
                        bbcode_errors.append((k, f"tag {tag} count {k.count(tag)} != {v.count(tag)}"))
                if BBCODE_OPEN_COLOR_RE.findall(k) != BBCODE_OPEN_COLOR_RE.findall(v):
                    bbcode_errors.append((k, "color tag sequence mismatch"))
        self.assertEqual(spec_errors, [], f"Specifier errors: {spec_errors[:5]}")
        self.assertEqual(bbcode_errors, [], f"BBCode errors: {bbcode_errors[:5]}")


if __name__ == "__main__":
    unittest.main()
