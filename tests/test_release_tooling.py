#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for .bat entrypoints, release ZIP packaging, and GitHub Release notes extraction."""

from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parent.parent


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestReleaseTooling(unittest.TestCase):
    def test_bat_entrypoints_prefer_local_exe_and_fallback_to_bootstrap(self):
        for fname, action in (("一键安装汉化.bat", "install"), ("一键还原原版.bat", "restore")):
            raw = (ROOT / fname).read_bytes()
            self.assertIn(b"\r\n", raw, f"{fname} must use CRLF line endings for Windows cmd.exe")
            self.assertNotIn(b"\n", raw.replace(b"\r\n", b""), f"{fname} must not contain bare LF line endings")

            text = raw.decode("utf-8")
            self.assertIn('if exist "%~dp0Defilade-CN-Patcher.exe"', text)
            self.assertIn(f'"%~dp0Defilade-CN-Patcher.exe" --action {action}', text)
            self.assertIn(f'src\\bootstrap.ps1" -Action {action}', text)
            self.assertNotIn("(", text, f"{fname} should avoid parenthesized if-blocks so paths like '(x86)' in %* never break cmd.exe")

    def test_package_release_includes_bootstrap_patch_notes_and_changelog(self):
        mod = _load_module("package_release", ROOT / "tools" / "package_release.py")
        self.assertTrue(hasattr(mod, "package_release"), "tools/package_release.py must expose package_release()")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            dummy_exe = tmp_path / "Defilade-CN-Patcher.exe"
            dummy_exe.write_bytes(b"MZ" + b"\x00" * 64)
            out_dir = tmp_path / "release"

            zip_path, sha256 = mod.package_release(ROOT, dummy_exe, "v1.1.0", out_dir)
            self.assertEqual(mod.default_tag(ROOT), "v1.1.0")
            self.assertTrue(zip_path.is_file())
            self.assertEqual(sha256, hashlib.sha256(zip_path.read_bytes()).hexdigest().upper())

            prefix = "Defilade-CN-Patcher-v1.1.0"
            expected = {
                f"{prefix}/Defilade-CN-Patcher.exe",
                f"{prefix}/一键安装汉化.bat",
                f"{prefix}/一键还原原版.bat",
                f"{prefix}/src/bootstrap.ps1",
                f"{prefix}/README.md",
                f"{prefix}/CHANGELOG.md",
                f"{prefix}/LICENSE",
                f"{prefix}/data/zh_strings.json",
                f"{prefix}/data/zh_ui_atr.json",
                f"{prefix}/data/tutorial_zh.json",
                f"{prefix}/data/patch_notes_zh.json",
            }
            with zipfile.ZipFile(zip_path, "r") as zf:
                names = set(zf.namelist())
            self.assertEqual(names, expected)

    def test_extract_release_notes_reads_exact_version_section(self):
        script = ROOT / "tools" / "extract_release_notes.py"
        self.assertTrue(script.is_file(), "tools/extract_release_notes.py must exist")
        mod = _load_module("extract_release_notes", script)

        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        v110 = mod.extract_notes(changelog, "v1.1.0")
        self.assertIn("v1.1.0", v110)
        self.assertIn("86/86", v110)
        self.assertNotIn("## [v1.0.1]", v110)
        self.assertFalse(v110.strip().endswith("---"), "Extracted release notes should strip trailing section divider")

        v101 = mod.extract_notes(changelog, "v1.0.1")
        self.assertIn("v1.0.1", v101)
        self.assertIn("27136715", v101)
        self.assertIn("bootstrap.ps1", v101)
        self.assertNotIn("## [v1.0.0]", v101)
        self.assertFalse(v101.strip().endswith("---"))

        latest = mod.extract_notes(changelog, "main")
        self.assertEqual(latest, v110)

    def test_release_workflow_uses_changelog_body_and_runs_tests(self):
        wf = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        self.assertIn("unittest", wf)
        self.assertIn("extract_release_notes.py", wf)
        self.assertIn("body_path:", wf)


if __name__ == "__main__":
    unittest.main()
