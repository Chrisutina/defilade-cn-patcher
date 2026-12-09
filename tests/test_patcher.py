#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for defilade-cn-patcher safety guards, patch_notes merging, and packaging."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import patcher  # noqa: E402


class FakeCipher:
    """Minimal in-memory cipher implementing read_pck_index / read_pck_file for synthetic PCK fixtures."""

    def __init__(self, index_by_path: dict[Path, dict]):
        self._index_by_path = {p.resolve(): idx for p, idx in index_by_path.items()}

    def read_pck_index(self, pck_path: Path) -> dict:
        return self._index_by_path[pck_path.resolve()]


def _build_synthetic_gdsc(ids: list[str], string_consts: list[str], toks: list[tuple[int, int]] | None = None) -> bytes:
    """Build a valid GDSC v101 binary blob with the given identifiers, string constants, and optional token stream."""
    tok_list = toks or []
    body = bytearray()
    body.extend(struct.pack("<4I", len(ids), len(string_consts), 0, len(tok_list)))
    for ident in ids:
        raw = (ident + "\x00").encode("utf-32le")
        body.extend(struct.pack("<I", len(raw) // 4))
        body.extend(bytes(b ^ 0xB6 for b in raw))
    for s in string_consts:
        body.extend(patcher.encode_gdsc_string(s))
    for op, data in tok_list:
        word = (op & 0xFF) | ((data & 0xFFFFFF) << 8)
        body.extend(struct.pack("<II", word, 1))
    comp = patcher.zstd_compress(bytes(body))
    return b"GDSC" + struct.pack("<II", 101, len(body)) + comp


def _extract_gdsc_strings(raw: bytes) -> list[str]:
    assert raw[:4] == b"GDSC"
    _, ulen = struct.unpack_from("<II", raw, 4)
    body = patcher.zstd_decompress(raw[12:], ulen)
    id_cnt, const_cnt, _, _ = struct.unpack_from("<4I", body, 0)
    pos = 16
    for _ in range(id_cnt):
        ilen = struct.unpack_from("<I", body, pos)[0]
        pos += 4 + ilen * 4
    out = []
    for _ in range(const_cnt):
        pos, vt, val = patcher.skip_variant(body, pos)
        if vt == 4:
            out.append(val)
    return out


class TestPatcherSafetyAndMerge(unittest.TestCase):
    def test_patch_version_bumped(self):
        self.assertEqual(patcher.PATCH_VERSION, "1.1.0")

    def test_scoped_safety_does_not_globally_poison_dict_keys_but_protects_eq_and_node_names(self):
        # Script A (guide dict): {"TANK": "A tank."} -> "TANK" is ONLY a local dict key
        toks_dict = [
            (0xCB, 0),  # {
            (0x83, 0),  # "TANK"
            (0xD4, 0),  # :
            (0x83, 1),  # "A tank."
            (0xCC, 0),  # }
        ]
        # Script B (display + eq + node.name + subscript + str_match):
        #   TOOL_NAME = ["TANK", "GRAD"]
        #   if why == "CAN'T AFFORD": pass
        #   if role == "GRAD": pass
        #   node.name = "Expiry"
        #   x = d["KEY"]
        #   s.ends_with(" MEN")
        ids_b = ["TOOL_NAME", "why", "role", "node", "name", "d", "s", "ends_with"]
        consts_b = ["TANK", "GRAD", "CAN'T AFFORD", "Expiry", "KEY", " MEN"]
        toks_b = [
            (0x82, 0), (0xD4, 0), (0x9C, 0), (0xC9, 0), (0x83, 0), (0xCF, 0), (0x83, 1), (0xCA, 0),
            (0x82, 1), (0x88, 0), (0x83, 2),
            (0x82, 2), (0x88, 0), (0x83, 1),
            (0x82, 3), (0xD1, 0), (0x82, 4), (0x9C, 0), (0x83, 3),
            (0x82, 5), (0xC9, 0), (0x83, 4), (0xCA, 0),
            (0x82, 6), (0xD1, 0), (0x82, 7), (0xCD, 0), (0x83, 5), (0xCE, 0),
        ]
        loc_a, glob_a, dkeys_a, disp_a = patcher.analyze_script_tokens(["TOOL"], ["TANK", "A tank."], toks_dict)
        self.assertIn(0, loc_a)
        self.assertIn(0, dkeys_a)
        self.assertNotIn(0, glob_a, "Pure dict key must NOT globally poison other scripts")

        loc_b, glob_b, dkeys_b, disp_b = patcher.analyze_script_tokens(ids_b, consts_b, toks_b)
        self.assertNotIn(0, loc_b, "TANK in TOOL_NAME display array is locally safe")
        self.assertIn(0, disp_b)
        self.assertIn(1, disp_b)
        self.assertIn(2, glob_b, "== comparison must remain globally protected")
        self.assertIn(3, loc_b, "node.name = 'Expiry' must be locally protected")
        self.assertIn(4, loc_b, "d['KEY'] subscript (0xC9..0xCA) must be locally protected")
        self.assertIn(5, glob_b, "s.ends_with(' MEN') must be globally protected")

    def test_analyze_and_compile_scripts_translates_build_cards_and_syncs_key_tips(self):
        # Build synthetic PCK blobs in memory via fake cipher
        # 1) ui_guide_words.gdc: {"TANK": "A tank."}
        raw_gw = _build_synthetic_gdsc(
            ["TOOL"],
            ["TANK", "A tank."],
            [(0xCB, 0), (0x83, 0), (0xD4, 0), (0x83, 1), (0xCC, 0)],
        )
        # 2) command.gdc: const TOOL_NAME := ["TANK", "GRAD"]; if why == "CAN'T AFFORD": pass
        raw_cmd = _build_synthetic_gdsc(
            ["TOOL_NAME", "why"],
            ["TANK", "GRAD", "CAN'T AFFORD"],
            [
                (0x82, 0), (0xD4, 0), (0x9C, 0), (0xC9, 0), (0x83, 0), (0xCF, 0), (0x83, 1), (0xCA, 0),
                (0x82, 1), (0x88, 0), (0x83, 2),
            ],
        )
        # 3) campaign_glass.gdc: if role == "GRAD": pass  (GRAD compared with == here!)
        raw_cg = _build_synthetic_gdsc(
            ["role"],
            ["GRAD"],
            [(0x82, 0), (0x88, 0), (0x83, 0)],
        )
        # 4) key_tips.gdc: KEYS = {"BUILD": "B"} (synced-key script!)
        raw_kt = _build_synthetic_gdsc(
            ["KEYS"],
            ["BUILD", "B"],
            [(0xCB, 0), (0x83, 0), (0xD4, 0), (0x83, 1), (0xCC, 0)],
        )
        # 5) world/defence_line.gdc (newly added target script!)
        raw_dl = _build_synthetic_gdsc(
            ["LABEL"],
            ["FIRE TRENCH"],
            [(0x82, 0), (0x9C, 0), (0x83, 0)],
        )

        blobs = {
            "scripts/ui/ui_guide_words.gdc": raw_gw,
            "scripts/ui/command.gdc": raw_cmd,
            "scripts/ui/campaign_glass.gdc": raw_cg,
            "scripts/ui/key_tips.gdc": raw_kt,
            "scripts/world/defence_line.gdc": raw_dl,
        }
        entries = [{"path": k} for k in blobs]

        class BlobCipher:
            def read_pck_file(self, fh, file_base, entry):
                return blobs[entry["path"]]

        zh_dict = {
            "TANK": "坦克",
            "A tank.": "一辆主战坦克。",
            "GRAD": "Grad 火箭炮",
            "CAN'T AFFORD": "补给不足",
            "BUILD": "建造工事",
            "FIRE TRENCH": "火力战壕",
        }
        with tempfile.TemporaryDirectory() as tmp:
            dummy_bak = Path(tmp) / "Defilade.pck.bak"
            dummy_bak.write_bytes(b"")
            modified, _, _ = patcher.analyze_and_compile_scripts(BlobCipher(), dummy_bak, 0, entries, zh_dict)

        # ui_guide_words.gdc: key "TANK" stays English, value "A tank." translated!
        self.assertEqual(_extract_gdsc_strings(modified["scripts/ui/ui_guide_words.gdc"]), ["TANK", "一辆主战坦克。"])
        # command.gdc: BOTH "TANK" and "GRAD" in TOOL_NAME translated, while "CAN'T AFFORD" (==) stays protected!
        self.assertEqual(_extract_gdsc_strings(modified["scripts/ui/command.gdc"]), ["坦克", "Grad 火箭炮", "CAN'T AFFORD"])
        # campaign_glass.gdc: "GRAD" in role == "GRAD" stays English (not modified)!
        self.assertNotIn("scripts/ui/campaign_glass.gdc", modified)
        # key_tips.gdc: synced-key dict translates "BUILD" key so KeyTips.key_for("建造工事") still works!
        self.assertEqual(_extract_gdsc_strings(modified["scripts/ui/key_tips.gdc"]), ["建造工事", "B"])
        # world/defence_line.gdc: included in target scripts and translated!
        self.assertEqual(_extract_gdsc_strings(modified["scripts/world/defence_line.gdc"]), ["火力战壕"])

    def test_restore_refuses_to_downgrade_unpatched_pck(self):
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp)
            pck = gdir / "Defilade.pck"
            bak = gdir / "Defilade.pck.bak"
            new_bytes = b"NEW_STEAM_HOTFIX_PCK" * 64
            old_bytes = b"OLD_BACKUP_PCK_BYTES" * 64
            pck.write_bytes(new_bytes)
            bak.write_bytes(old_bytes)

            cipher = FakeCipher({
                pck: {
                    "ver": "4.7.0",
                    "file_base": 0,
                    "dir_off": 512,
                    "dir_md5": hashlib.md5(b"new-dir").digest(),
                    "entries": [{"path": "scripts/core/game.gdc"}],
                },
                bak: {
                    "ver": "4.7.0",
                    "file_base": 0,
                    "dir_off": 512,
                    "dir_md5": hashlib.md5(b"old-dir").digest(),
                    "entries": [{"path": "scripts/core/game.gdc"}],
                },
            })

            buf = io.StringIO()
            with redirect_stdout(buf):
                restored = patcher.restore_from_backup(cipher, gdir)

            self.assertFalse(restored)
            self.assertEqual(pck.read_bytes(), new_bytes, "Unpatched PCK must not be overwritten by stale .bak")
            self.assertIn("原版", buf.getvalue())

    def test_restore_succeeds_when_pck_is_patched(self):
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp)
            pck = gdir / "Defilade.pck"
            bak = gdir / "Defilade.pck.bak"
            orig_bytes = b"A" * 40 + b"BODY" * 200 + b"TAIL_ORIG"
            patched_bytes = b"B" * 40 + b"BODY" * 200 + b"TAIL_PATCHED_LONGER"
            bak.write_bytes(orig_bytes)
            pck.write_bytes(patched_bytes)

            orig_dir_off = 40 + len(b"BODY" * 200)
            pck_idx = {
                "ver": "4.7.0",
                "file_base": 0,
                "dir_off": orig_dir_off + 10,
                "dir_md5": hashlib.md5(b"patched").digest(),
                "entries": [{"path": patcher.PATCH_MARKER_PATH}, {"path": "zh_ui.res"}],
            }
            bak_idx = {
                "ver": "4.7.0",
                "file_base": 0,
                "dir_off": orig_dir_off,
                "dir_md5": hashlib.md5(b"orig").digest(),
                "entries": [{"path": "scripts/core/game.gdc"}],
            }

            class FlippingCipher:
                def read_pck_index(self, path: Path) -> dict:
                    if path.resolve() == bak.resolve():
                        return bak_idx
                    return bak_idx if path.read_bytes() == orig_bytes else pck_idx

            buf = io.StringIO()
            with redirect_stdout(buf):
                restored = patcher.restore_from_backup(FlippingCipher(), gdir)

            self.assertTrue(restored)
            self.assertEqual(pck.read_bytes(), orig_bytes)

    def test_backup_matches_original_detects_dir_md5_mismatch_even_with_same_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp)
            pck = gdir / "Defilade.pck"
            bak = gdir / "Defilade.pck.bak"
            payload = b"\x11" * 1024
            pck.write_bytes(payload)
            bak.write_bytes(payload)

            cur_idx = {
                "ver": "4.7.0",
                "file_base": 0,
                "dir_off": 512,
                "dir_md5": hashlib.md5(b"new-hotfix-dir").digest(),
                "entries": [{"path": "scripts/core/game.gdc"}],
            }
            bak_idx = {
                "ver": "4.7.0",
                "file_base": 0,
                "dir_off": 512,
                "dir_md5": hashlib.md5(b"old-build-dir").digest(),
                "entries": [{"path": "scripts/core/game.gdc"}],
            }

            self.assertFalse(patcher.backup_matches_original(pck, cur_idx, bak, bak_idx))

            bak_idx_same = dict(bak_idx, dir_md5=cur_idx["dir_md5"])
            self.assertTrue(patcher.backup_matches_original(pck, cur_idx, bak, bak_idx_same))

    def test_merge_patch_notes_json_preserves_unknown_future_versions(self):
        orig = json.dumps([
            {"version": "0.1.213", "date": "2026-12-10", "text": "v0.1.213\n2026-12-10\n\nfixes\n- future fix\n"},
            {"version": "0.1.212", "date": "2026-12-04", "text": "v0.1.212\n2026-12-04\n\ncrash fixes\n- old text\n"},
        ])
        zh_map = {
            "0.1.212": "v0.1.212\n2026-12-04\n\n崩溃修复\n- 中文测试\n",
        }
        merged_str, count = patcher.merge_patch_notes_json(orig, zh_map)
        self.assertEqual(count, 1)
        parsed = json.loads(merged_str)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["version"], "0.1.213")
        self.assertIn("future fix", parsed[0]["text"])
        self.assertEqual(parsed[1]["version"], "0.1.212")
        self.assertEqual(parsed[1]["date"], "2026-12-04")
        self.assertIn("中文测试", parsed[1]["text"])

    def test_merge_patch_notes_json_handles_invalid_json_gracefully(self):
        merged_str, count = patcher.merge_patch_notes_json("not json", {"0.1.212": "x"})
        self.assertEqual(count, 0)
        self.assertEqual(merged_str, "not json")

    def test_compile_patch_notes_script_translates_baked_json_and_known_issue_prefix(self):
        orig_json = json.dumps([
            {"version": "0.1.212", "date": "2026-12-04", "text": "v0.1.212\n2026-12-04\n\nstill on the list\n- bug\n"},
        ])
        raw_gdsc = _build_synthetic_gdsc(
            ["PatchNotes", "BAKED"],
            [orig_json, "JAN", "still ", "not done yet", "known issue", "version"],
        )
        zh_map = {
            "0.1.212": "v0.1.212\n2026-12-04\n\n已知问题（待修）\n- 某显卡驱动问题\n",
        }
        new_gdsc, translated_versions = patcher.compile_patch_notes_script(raw_gdsc, zh_map)
        self.assertEqual(translated_versions, 1)
        out_strings = _extract_gdsc_strings(new_gdsc)
        self.assertEqual(json.loads(out_strings[0])[0]["text"], zh_map["0.1.212"])
        self.assertEqual(out_strings[1], "JAN")
        self.assertEqual(out_strings[2], "still ")
        self.assertEqual(out_strings[3], "not done yet")
        self.assertEqual(out_strings[4], "已知问题")
        self.assertEqual(out_strings[5], "version")


if __name__ == "__main__":
    unittest.main()
