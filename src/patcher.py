#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Defilade / Defilade Demo — 简体中文汉化一键安装与还原工具 (Open-Source Patcher)

核心安全与兼容设计：
1. 零密钥硬编码：运行时直接从玩家本地正版 Defilade.exe 动态解析混淆表参数，仓库不含任何私有密钥或原版资产。
2. 动态字节码词法流分析：安装时实时解析本地 .gdc 常量表与 Token 流，自动保护字典键、比较分支与节点名，天然兼容后续游戏热修。
3. 尾部增量重打包：不动前 3.6+ GB 贴图音频数据，数秒内完成备份、编译、加密校验或无损还原。
"""

from __future__ import annotations
import argparse
import ctypes
from ctypes import byref, c_ulong, c_void_p, c_wchar_p, create_string_buffer
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import time
import winreg

# 兼容 Python 3.14 标准库 compression.zstd 与 Python 3.10-3.13 的第三方 zstandard 包
try:
    from compression import zstd as _stdlib_zstd

    def zstd_decompress(data: bytes, expected_len: int) -> bytes:
        return _stdlib_zstd.decompress(data)

    def zstd_compress(data: bytes) -> bytes:
        return _stdlib_zstd.compress(data)

except ImportError:
    try:
        import zstandard as _ext_zstd

        def zstd_decompress(data: bytes, expected_len: int) -> bytes:
            dctx = _ext_zstd.ZstdDecompressor()
            return dctx.decompress(data, max_output_size=max(expected_len, 1024))

        def zstd_compress(data: bytes) -> bytes:
            cctx = _ext_zstd.ZstdCompressor(level=3)
            return cctx.compress(data)

    except ImportError:
        print("[错误] 当前 Python 环境缺少 Zstandard 模块。请使用 Python 3.14+ 或运行: pip install zstandard")
        sys.exit(2)


PATCH_VERSION = "1.1.0"
PATCH_MARKER_PATH = "zh_cn_patch_meta.json"
M64 = 0xFFFFFFFFFFFFFFFF

FMT_RE = re.compile(r"%(?:%|[-+0 #]*\d*(?:\.\d+)?[sdifvxX])")
BRACE_RE = re.compile(r"\{[A-Za-z0-9_]+\}")

SAFE_TITLE_WORDS = {
    "Armies", "Attack", "Biome", "Blood", "Chat", "Clips", "Credits",
    "Crouched", "Display", "Drones", "Effects", "Enemy", "Foot", "Game", "Graphics",
    "Hand", "Hills", "Interface", "Left", "Listen", "Map", "Master", "Match", "Mode",
    "Multiplayer", "Music", "Options", "Paused", "Player", "Playtesters",
    "Pointers", "Prone", "Radio", "Replays", "Reports", "Requisition", "Resolution", "Right",
    "Rules", "Shouts", "Sound", "Spectator", "Squads", "Standing", "Starting", "Teams", "Tickets",
    "Title", "Towns", "Type", "Uploading", "Victory", "Defeat", "Draw", "Voices", "Vsync", "Waves", "Woods",
}

DEV_LAB_SCRIPTS = {
    "scripts/ui/dev_panel.gdc", "scripts/ui/explosion_panel.gdc", "scripts/ui/perf_lab_panel.gdc",
    "scripts/ui/credits_patrons.gdc", "scripts/ui/credits_roll.gdc",
    "scripts/modes/assault_test.gdc", "scripts/modes/benchmark.gdc",
}

STR_MATCH_CALLS = {
    "begins_with", "ends_with", "contains", "containsn", "find", "rfind", "findn",
    "trim_prefix", "trim_suffix", "replace", "replacen", "split", "rsplit", "match", "matchn",
}

UNSAFE_CALL_IDS = {
    "get", "has", "erase", "find_key", "get_or_add",
    "get_node", "get_node_or_null", "has_node", "find_child", "find_children", "is_class",
    "connect", "disconnect", "emit_signal", "has_signal",
    "call", "call_deferred", "has_method", "Callable",
    "set_meta", "get_meta", "has_meta",
    "is_action_pressed", "is_action_just_pressed", "is_action_just_released",
    "has_feature", "get_environment", "load", "exists", "preload",
    "get_value", "set_value", "has_section", "has_section_key",
    "add_theme_font_override", "add_theme_font_size_override", "add_theme_color_override",
    "add_theme_constant_override", "add_theme_stylebox_override", "add_theme_icon_override",
    "remove_theme_font_override", "remove_theme_font_size_override", "remove_theme_color_override",
    "remove_theme_stylebox_override", "get_theme_font", "get_theme_font_size", "get_theme_color",
    "get_theme_constant", "get_theme_stylebox", "has_theme_stylebox",
    "set_shader_parameter", "get_shader_parameter",
    "set_indexed", "get_indexed", "create_from_string", "compile",
    "is_in_group", "add_to_group", "get_nodes_in_group",
    "play", "has_animation",
} | STR_MATCH_CALLS

# 这些脚本中的字典直接以界面显示词作为查表键（如快捷键角标、老兵徽章、属性表悬停说明、排名配色），
# 必须随显示文本同步替换字典键以保持查表一致。
SYNCED_KEY_SCRIPTS = {
    "scripts/ui/key_tips.gdc",
    "scripts/ui/squad_pips.gdc",
    "scripts/ui/ui_guide_stats.gdc",
    "scripts/ui/general_league_board.gdc",
    "scripts/ui/general_league_pane.gdc",
}

# 这些脚本中的纯展示常量数组（TOOL_NAME / KIND_NAME / CAT_WORD）仅用于界面渲染，
# 允许豁免其他无关脚本对同名简写（如 campaign_glass 的 role == "GRAD"）造成的全局比较封锁。
DISPLAY_ARRAY_SCRIPTS = {
    "scripts/ui/command.gdc",
    "scripts/ui/console_look.gdc",
    "scripts/vehicles/vehicle.gdc",
}
DISPLAY_ARRAY_IDS = {"TOOL_NAME", "KIND_NAME", "CAT_WORD"}

EXTRA_TARGET_SCRIPTS = {
    "scripts/core/net.gdc",
    "scripts/core/faction.gdc",
    "scripts/core/match_config.gdc",
    "scripts/core/clip_share.gdc",
    "scripts/core/demo_front.gdc",
    "scripts/core/early_access.gdc",
    "scripts/core/net_garrison.gdc",
    "scripts/core/net_game.gdc",
    "scripts/core/net_command.gdc",
    "scripts/core/rts_settings.gdc",
    "scripts/core/perf_lab.gdc",
    "scripts/core/perf_lab_switches.gdc",
    "scripts/world/defence_line.gdc",
    "scripts/world/trench.gdc",
    "scripts/world/bunker.gdc",
    "scripts/world/tank_pit.gdc",
    "scripts/vehicles/vehicle.gdc",
    "scripts/units/soldier_class.gdc",
    "scripts/units/veterancy.gdc",
    "scripts/ai/squad.gdc",
    "scripts/ai/assault_play.gdc",
}


def get_specs(s: str) -> list[str]:
    return [m for m in FMT_RE.findall(s) if m != "%%"]


def get_data_dir() -> Path:
    """优先读取可执行文件/脚本同级的外部 data 目录（便于玩家自定义词条），否则回退打包内置目录。"""
    if getattr(sys, "frozen", False):
        ext_data = Path(sys.executable).resolve().parent / "data"
        if ext_data.is_dir():
            return ext_data
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "data"
    return Path(__file__).resolve().parent.parent / "data"


# ============================================================================
# 1. 自动寻找 Steam 游戏目录
# ============================================================================

def _steam_roots_from_registry() -> list[Path]:
    roots: list[Path] = []
    reg_queries = [
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
    ]
    for hive, subkey, val_name in reg_queries:
        try:
            with winreg.OpenKey(hive, subkey) as k:
                val, _ = winreg.QueryValueEx(k, val_name)
                if val:
                    p = Path(str(val))
                    if p.is_dir() and p not in roots:
                        roots.append(p)
        except OSError:
            pass
    return roots


def _parse_library_vdf(steam_root: Path) -> list[Path]:
    libs = [steam_root]
    vdf = steam_root / "steamapps" / "libraryfolders.vdf"
    if vdf.is_file():
        try:
            txt = vdf.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
                raw_p = m.group(1).replace("\\\\", "\\")
                lp = Path(raw_p)
                if lp.is_dir() and lp not in libs:
                    libs.append(lp)
        except OSError:
            pass
    return libs


def is_valid_game_dir(p: Path) -> bool:
    return (p / "Defilade.exe").is_file() and (p / "Defilade.pck").is_file()


def find_game_dir(cli_dir: str | None = None) -> Path | None:
    candidates: list[Path] = []
    if cli_dir:
        cp = Path(cli_dir.strip().strip('"'))
        if cp.is_file():
            cp = cp.parent
        if is_valid_game_dir(cp):
            return cp

    # 检查当前工作目录与脚本所在目录（支持把补丁直接解压进游戏目录运行）
    exe_parent = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
    for d in [Path.cwd(), exe_parent, exe_parent.parent]:
        if is_valid_game_dir(d):
            return d

    # 扫描所有 Steam 库目录
    for sroot in _steam_roots_from_registry():
        for lib in _parse_library_vdf(sroot):
            for folder_name in ("Defilade Demo", "Defilade"):
                cand = lib / "steamapps" / "common" / folder_name
                if cand not in candidates:
                    candidates.append(cand)

    # 常见盘符兜底扫描
    for drv in "CDEFGHIJ":
        for rel in (r"Steam\steamapps\common\Defilade Demo", r"SteamLibrary\steamapps\common\Defilade Demo",
                    r"Program Files (x86)\Steam\steamapps\common\Defilade Demo"):
            cand = Path(f"{drv}:\\{rel}")
            if cand not in candidates:
                candidates.append(cand)

    for cand in candidates:
        if is_valid_game_dir(cand):
            return cand
    return None


def ask_game_dir_interactively() -> Path:
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        picked = filedialog.askdirectory(title="请选择 Defilade Demo 游戏根目录（需包含 Defilade.exe 与 Defilade.pck）")
        root.destroy()
        if picked:
            p = Path(picked)
            if is_valid_game_dir(p):
                return p
    except Exception:
        pass

    while True:
        raw = input("\n未自动找到游戏目录，请粘贴或拖入 Defilade Demo 文件夹路径后按回车: ").strip().strip('"')
        if not raw:
            continue
        p = Path(raw)
        if p.is_file():
            p = p.parent
        if is_valid_game_dir(p):
            return p
        print(f"  [!] 在 {p} 下未找到 Defilade.exe 与 Defilade.pck，请重新确认路径。")


# ============================================================================
# 2. 动态本地 PE 参数提取与三层加解密引擎（零硬编码密钥）
# ============================================================================

class DefiladeCipher:
    def __init__(self, key1: bytes, seed0: int, seed1: int):
        assert len(key1) == 32
        self.key1 = key1
        self.seed0 = seed0
        self.seed1 = seed1

        self._bcrypt = ctypes.windll.bcrypt
        self._hAlg = c_void_p()
        self._bcrypt.BCryptOpenAlgorithmProvider(byref(self._hAlg), c_wchar_p("AES"), None, c_ulong(0))
        ecb = "ChainingModeECB\x00".encode("utf-16le")
        self._bcrypt.BCryptSetProperty(self._hAlg, c_wchar_p("ChainingMode"), ecb, c_ulong(len(ecb)), c_ulong(0))
        self._hKey = c_void_p()
        self._key_obj = create_string_buffer(2048)
        self._bcrypt.BCryptGenerateSymmetricKey(
            self._hAlg, byref(self._hKey), self._key_obj, c_ulong(2048), key1, c_ulong(32), c_ulong(0)
        )

    @classmethod
    def from_local_game(cls, exe_path: Path, pck_path: Path) -> "DefiladeCipher":
        """直接从玩家本地 Defilade.exe 提取混淆表并验证 GDPC 魔数，仓库零硬编码密钥。"""
        exe = exe_path.read_bytes()
        if exe[:2] != b"MZ":
            raise RuntimeError("Defilade.exe 不是有效的 PE 可执行文件。")
        pe_ofs = struct.unpack_from("<I", exe, 0x3C)[0]
        num_sec = struct.unpack_from("<H", exe, pe_ofs + 6)[0]
        opt_sz = struct.unpack_from("<H", exe, pe_ofs + 20)[0]
        sec_ofs = pe_ofs + 24 + opt_sz
        sections = []
        for i in range(num_sec):
            s = exe[sec_ofs + i * 40 : sec_ofs + (i + 1) * 40]
            vsz, va, rsz, raw = struct.unpack_from("<4I", s, 8)
            sections.append((va, max(vsz, rsz), raw))

        def file_to_rva(foff: int) -> int:
            for va, sz, raw in sections:
                if raw <= foff < raw + sz:
                    return va + (foff - raw)
            raise ValueError(f"Offset out of sections: {hex(foff)}")

        def rva_to_file(rva: int) -> int:
            for va, sz, raw in sections:
                if va <= rva < va + sz:
                    return raw + (rva - va)
            raise ValueError(f"RVA out of sections: {hex(rva)}")

        pat = re.compile(
            rb"\x41\xb8(.{4})\x31\xc0\x4c\x8d\x1d(.{4})\x4c\x8d\x15(.{4}).{0,32}?"
            rb"\x41\x0f\xb6\x14\x02\x41\x89\xc1\x44\x31\xc2\x43\x32\x14\x0b\x41\x83([\xc0\xe8])(.)\x88\x14\x01\x48\x83\xc0\x01\x48\x83\xf8\x20",
            re.DOTALL,
        )
        extracted: list[bytes] = []
        for m in pat.finditer(exe):
            f0 = m.start()
            init_r8 = struct.unpack("<I", m.group(1))[0]
            disp_b = struct.unpack("<i", m.group(2))[0]
            disp_a = struct.unpack("<i", m.group(3))[0]
            op_b = m.group(4)[0]
            step_b = struct.unpack("<b", m.group(5))[0]
            rva_b = file_to_rva(f0 + 15) + disp_b
            rva_a = file_to_rva(f0 + 22) + disp_a
            arr_b = exe[rva_to_file(rva_b) : rva_to_file(rva_b) + 32]
            arr_a = exe[rva_to_file(rva_a) : rva_to_file(rva_a) + 32]
            r8 = init_r8
            buf = bytearray(32)
            for i in range(32):
                buf[i] = (arr_a[i] ^ (r8 & 0xFF) ^ arr_b[i]) & 0xFF
                r8 = ((r8 - step_b) if op_b == 0xE8 else (r8 + step_b)) & 0xFFFFFFFF
            extracted.append(bytes(buf))

        if len(extracted) < 2:
            raise RuntimeError("未能从当前版本 Defilade.exe 解析出封包参数，游戏可能更换了底层加载器。")

        with open(pck_path, "rb") as pf:
            pck_head = pf.read(16)

        # 自动匹配外层流密码种子与内层密钥顺序
        for i in range(len(extracted)):
            for j in range(len(extracted)):
                if i == j:
                    continue
                k_inner = extracted[i]
                k_outer = extracted[j]
                pad16 = bytes(a ^ b for a, b in zip(k_outer[:16], k_outer[16:32]))
                s0, s1 = struct.unpack("<QQ", pad16)
                cand = cls(k_inner, s0, s1)
                if cand.sm64_xor(pck_head[:8], 0)[:4] == b"GDPC":
                    return cand

        raise RuntimeError("本地 Defilade.exe 与 Defilade.pck 头部校验不匹配，请先在 Steam 验证游戏文件完整性。")

    def sm64_xor(self, data: bytes, offset: int) -> bytes:
        n = len(data)
        if n == 0:
            return b""
        out = bytearray(data)
        s0, s1 = self.seed0, self.seed1
        i = 0
        while i < n and ((offset + i) & 7) != 0:
            pos = offset + i
            blk = pos >> 3
            z = ((blk * 0x9E3779B97F4A7C15) + s0) & M64
            z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
            z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
            ks = ((z ^ (z >> 31)) ^ s1) & M64
            out[i] ^= (ks >> ((pos & 7) << 3)) & 0xFF
            i += 1
        end8 = i + ((n - i) & ~7)
        blk = (offset + i) >> 3
        while i < end8:
            z = ((blk * 0x9E3779B97F4A7C15) + s0) & M64
            z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
            z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
            ks = ((z ^ (z >> 31)) ^ s1) & M64
            w = struct.unpack_from("<Q", out, i)[0] ^ ks
            struct.pack_into("<Q", out, i, w)
            i += 8
            blk += 1
        while i < n:
            pos = offset + i
            blk = pos >> 3
            z = ((blk * 0x9E3779B97F4A7C15) + s0) & M64
            z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
            z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
            ks = ((z ^ (z >> 31)) ^ s1) & M64
            out[i] ^= (ks >> ((pos & 7) << 3)) & 0xFF
            i += 1
        return bytes(out)

    def aes_cfb128_decrypt(self, iv: bytes, cip: bytes) -> bytes:
        out = bytearray(len(cip))
        state = create_string_buffer(iv, 16)
        ks = create_string_buffer(16)
        cb = c_ulong()
        for off in range(0, len(cip), 16):
            self._bcrypt.BCryptEncrypt(self._hKey, state, c_ulong(16), None, None, c_ulong(0), ks, c_ulong(16), byref(cb), c_ulong(0))
            cblk = cip[off : off + 16]
            w0, w1 = struct.unpack("<QQ", cblk)
            k0, k1 = struct.unpack("<QQ", ks.raw[:16])
            struct.pack_into("<QQ", out, off, w0 ^ k0, w1 ^ k1)
            state.raw = cblk
        return bytes(out)

    def aes_cfb128_encrypt(self, iv: bytes, plain_padded: bytes) -> bytes:
        out = bytearray(len(plain_padded))
        state = create_string_buffer(iv, 16)
        ks = create_string_buffer(16)
        cb = c_ulong()
        for off in range(0, len(plain_padded), 16):
            self._bcrypt.BCryptEncrypt(self._hKey, state, c_ulong(16), None, None, c_ulong(0), ks, c_ulong(16), byref(cb), c_ulong(0))
            pblk = plain_padded[off : off + 16]
            w0, w1 = struct.unpack("<QQ", pblk)
            k0, k1 = struct.unpack("<QQ", ks.raw[:16])
            cblk = struct.pack("<QQ", w0 ^ k0, w1 ^ k1)
            out[off : off + 16] = cblk
            state.raw = cblk
        return bytes(out)

    def fae_decrypt(self, fae_blob: bytes) -> tuple[bytes, bytes]:
        f_md5 = fae_blob[:16]
        f_len = struct.unpack_from("<Q", fae_blob, 16)[0]
        f_iv = fae_blob[24:40]
        pad_len = (f_len + 15) & ~15
        plain = self.aes_cfb128_decrypt(f_iv, fae_blob[40 : 40 + pad_len])[:f_len]
        return plain, f_md5

    def fae_encrypt(self, plain: bytes) -> tuple[bytes, bytes]:
        iv = os.urandom(16)
        md5 = hashlib.md5(plain).digest()
        flen = len(plain)
        pad_needed = (16 - (flen & 15)) & 15
        cip = self.aes_cfb128_encrypt(iv, plain + (b"\x00" * pad_needed))
        return md5 + struct.pack("<Q", flen) + iv + cip, md5

    def read_pck_index(self, pck_path: Path) -> dict:
        with open(pck_path, "rb") as f:
            hdr = self.sm64_xor(f.read(40), 0)
            magic, pver, maj, mn, pat, flags = struct.unpack_from("<4s5I", hdr, 0)
            if magic != b"GDPC":
                raise RuntimeError(f"{pck_path.name} 外层解密后非 GDPC 头。")
            file_base, dir_off = struct.unpack_from("<QQ", hdr, 24)
            f.seek(dir_off)
            raw_tail = self.sm64_xor(f.read(), dir_off)
        fcount = struct.unpack_from("<I", raw_tail, 0)[0]
        dir_plain, dir_md5 = self.fae_decrypt(raw_tail[4:])
        if hashlib.md5(dir_plain).digest() != dir_md5:
            raise RuntimeError(f"{pck_path.name} 目录表 MD5 校验失败。")
        entries = []
        pos = 0
        for _ in range(fcount):
            plen = struct.unpack_from("<I", dir_plain, pos)[0]
            raw_p = dir_plain[pos + 4 : pos + 4 + plen]
            rel_ofs, fsz = struct.unpack_from("<QQ", dir_plain, pos + 4 + plen)
            emd5 = dir_plain[pos + 20 + plen : pos + 36 + plen]
            eflags = struct.unpack_from("<I", dir_plain, pos + 36 + plen)[0]
            pos += 40 + plen
            entries.append({
                "path": raw_p.rstrip(b"\x00").decode("utf-8"),
                "raw_path": raw_p,
                "rel_ofs": rel_ofs,
                "size": fsz,
                "md5": emd5,
                "flags": eflags,
            })
        return {
            "ver": f"{maj}.{mn}.{pat}",
            "file_base": file_base,
            "dir_off": dir_off,
            "dir_md5": dir_md5,
            "entries": entries,
        }

    def read_pck_file(self, fh, file_base: int, entry: dict) -> bytes:
        abs_ofs = file_base + entry["rel_ofs"]
        fh.seek(abs_ofs)
        if entry["flags"] & 1:
            pad_len = (entry["size"] + 15) & ~15
            fae_raw = self.sm64_xor(fh.read(40 + pad_len), abs_ofs)
            plain, f_md5 = self.fae_decrypt(fae_raw)
            if len(plain) != entry["size"] or f_md5 != entry["md5"]:
                raise RuntimeError(f"文件校验不匹配: {entry['path']}")
            return plain
        plain = self.sm64_xor(fh.read(entry["size"]), abs_ofs)
        return plain


# ============================================================================
# 3. GDSC v101 字节码解析、Token 安全过滤与 RSRC/ECFG 资源构建
# ============================================================================

def skip_variant(buf: bytes, off: int):
    hdr = struct.unpack_from("<I", buf, off)[0]
    vtype = hdr & 0xFF
    flag64 = bool(hdr & 0x10000)
    p = off + 4
    if vtype == 0:
        return p, vtype, None
    if vtype == 1:
        return p + 4, vtype, bool(struct.unpack_from("<I", buf, p)[0])
    if vtype in (2, 3):
        return p + (8 if flag64 else 4), vtype, None
    if vtype in (4, 21):
        slen = struct.unpack_from("<I", buf, p)[0]
        p += 4
        sbytes = buf[p : p + slen]
        return p + slen + ((4 - (slen & 3)) & 3), vtype, sbytes.decode("utf-8", "surrogateescape")
    if vtype == 22:
        nc = struct.unpack_from("<I", buf, p)[0]
        p += 4
        if nc & 0x80000000:
            name_cnt = nc & 0x7FFFFFFF
            sub_cnt = struct.unpack_from("<I", buf, p)[0]
            p += 8
            for _ in range(name_cnt + sub_cnt):
                slen = struct.unpack_from("<I", buf, p)[0]
                p += 4 + slen + ((4 - (slen & 3)) & 3)
            return p, vtype, None
        return p + nc + ((4 - (nc & 3)) & 3), vtype, None
    if vtype == 5:
        return p + (16 if flag64 else 8), vtype, None
    if vtype == 6:
        return p + 8, vtype, None
    if vtype == 7:
        return p + (32 if flag64 else 16), vtype, None
    if vtype == 8:
        return p + 16, vtype, None
    if vtype == 9:
        return p + (24 if flag64 else 12), vtype, None
    if vtype == 10:
        return p + 12, vtype, None
    if vtype == 12:
        return p + (32 if flag64 else 16), vtype, None
    if vtype == 13:
        return p + 16, vtype, None
    if vtype == 20:
        return p + 16, vtype, None
    if vtype == 27:
        cnt = struct.unpack_from("<I", buf, p)[0] & 0x7FFFFFFF
        p += 4
        for _ in range(cnt):
            p, _, _ = skip_variant(buf, p)
            p, _, _ = skip_variant(buf, p)
        return p, vtype, None
    if vtype == 28:
        ctype = (hdr >> 16) & 0x3
        if ctype == 1:
            p += 4
        elif ctype in (2, 3):
            slen = struct.unpack_from("<I", buf, p)[0]
            p += 4 + slen + ((4 - (slen & 3)) & 3)
        cnt = struct.unpack_from("<I", buf, p)[0] & 0x7FFFFFFF
        p += 4
        for _ in range(cnt):
            p, _, _ = skip_variant(buf, p)
        return p, vtype, None
    raise ValueError(f"Unhandled Variant type {vtype}")


def encode_gdsc_string(s: str) -> bytes:
    b = s.encode("utf-8")
    pad = (4 - (len(b) & 3)) & 3
    return struct.pack("<II", 4, len(b)) + b + (b"\x00" * pad)


def is_target_script(p: str) -> bool:
    if not p.endswith(".gdc") or p in DEV_LAB_SCRIPTS:
        return False
    return p.startswith(("scripts/ui/", "scripts/modes/")) or p in EXTRA_TARGET_SCRIPTS


def analyze_script_tokens(
    ids: list[str],
    consts: list,
    toks_op: list[tuple[int, int]],
) -> tuple[set[int], set[int], set[int], set[int]]:
    """分析单个 GDSC 脚本的 Token 流，精确区分局部风险与跨脚本全局风险。

    返回: (local_unsafe_cidxs, global_unsafe_cidxs, dict_key_cidxs, display_array_cidxs)
    - local_unsafe_cidxs: 本脚本内所有不可替换常量（字典键、下标键、节点名、==/!=、in、危险调用参数）
    - global_unsafe_cidxs: 跨脚本逻辑敏感常量（仅 ==/!= 与字符串匹配调用），不再因某脚本字典键连坐全项目
    - dict_key_cidxs: 仅因作为字典键/match 分支（后接 ':' 0xD4）而标记的常量
    - display_array_cidxs: 位于 TOOL_NAME / KIND_NAME / CAT_WORD 纯展示数组字面量内的常量
    """
    tok_cnt = len(toks_op)
    const_cnt = len(consts)
    strict_local: set[int] = set()
    global_unsafe: set[int] = set()
    dict_keys: set[int] = set()
    display_array_cidxs: set[int] = set()

    for ti, (op, data) in enumerate(toks_op):
        if op == 0x82 and data < len(ids) and ids[data] in DISPLAY_ARRAY_IDS:
            # 识别 `const TOOL_NAME := [...]` / `TOOL_NAME = [...]` 等展示数组定义
            arr_start = None
            for look in range(ti + 1, min(tok_cnt, ti + 8)):
                lop, _ = toks_op[look]
                if lop == 0xC9:  # '['
                    arr_start = look
                    break
                if lop in (0xC3, 0xD0, 0xCB):  # newline / ';' / '{'
                    break
            if arr_start is not None:
                depth = 0
                for j in range(arr_start, tok_cnt):
                    jop, jd = toks_op[j]
                    if jop == 0xC9:
                        depth += 1
                    elif jop == 0xCA:
                        depth -= 1
                        if depth == 0:
                            break
                    elif jop == 0x83 and depth == 1 and 0 <= jd < const_cnt:
                        display_array_cidxs.add(jd)

        if op != 0x83 or not (0 <= data < const_cnt):
            continue

        prev_op, _ = toks_op[ti - 1] if ti > 0 else (0, 0)
        next_op, _ = toks_op[ti + 1] if ti + 1 < tok_cnt else (0, 0)
        prev2_op, prev2_d = toks_op[ti - 2] if ti > 1 else (0, 0)

        # 1. 跨脚本相等/不等比较：全局 + 局部双重保护
        if prev_op in (0x88, 0x89) or next_op in (0x88, 0x89):
            strict_local.add(data)
            global_unsafe.add(data)
        # 2. 字典下标 d["key"]（0xC9='[', 0xCA=']'）
        if prev_op == 0xC9 and next_op == 0xCA:
            strict_local.add(data)
        # 3. 字典键或 match 分支 "key": ...（0xD4=':'）——仅局部保护，不连坐其他脚本
        if next_op == 0xD4:
            dict_keys.add(data)
        # 4. 节点名赋值 node.name = "NodeName"（0x9C='='）
        if prev_op == 0x9C and prev2_op == 0x82 and prev2_d < len(ids) and ids[prev2_d] == "name":
            strict_local.add(data)
        # 5. 成员判断 "X" in container（0xBD='in'）
        if next_op == 0xBD:
            strict_local.add(data)
        # 6. 危险方法调用参数（get/has/get_node/ends_with/contains/...）
        if prev_op in (0xCD, 0xD3) and prev2_op == 0x82 and prev2_d < len(ids) and ids[prev2_d] in UNSAFE_CALL_IDS:
            strict_local.add(data)
            if ids[prev2_d] in STR_MATCH_CALLS:
                global_unsafe.add(data)

    local_unsafe = strict_local | dict_keys
    return local_unsafe, global_unsafe, dict_keys, display_array_cidxs


def analyze_and_compile_scripts(
    cipher: DefiladeCipher,
    bak_path: Path,
    file_base: int,
    entries: list[dict],
    zh_dict: dict[str, str],
) -> tuple[dict[str, bytes], int, int]:
    """两遍式实时分析：第1遍收集跨脚本 ==/!= 与字符串匹配敏感词，第2遍按作用域安全编译常量表。"""
    parsed_scripts: list[
        tuple[str, int, bytes, int, int, list[tuple[int, str | None]], set[int], set[int], set[int]]
    ] = []
    global_unsafe_strings: set[str] = set()

    with open(bak_path, "rb") as fb:
        for e in entries:
            sp = e["path"]
            if not is_target_script(sp):
                continue
            raw = cipher.read_pck_file(fb, file_base, e)
            if raw[:4] != b"GDSC":
                continue
            ver, ulen = struct.unpack_from("<II", raw, 4)
            body = zstd_decompress(raw[12:], ulen)
            id_cnt, const_cnt, _, tok_cnt = struct.unpack_from("<4I", body, 0)
            pos = 16
            ids: list[str] = []
            for _ in range(id_cnt):
                ilen = struct.unpack_from("<I", body, pos)[0]
                pos += 4
                ids.append(bytes(x ^ 0xB6 for x in body[pos : pos + ilen * 4]).decode("utf-32le", "replace").rstrip("\x00"))
                pos += ilen * 4
            const_start = pos
            consts: list[tuple[int, str | None]] = []
            for _ in range(const_cnt):
                pos, vt, val = skip_variant(body, pos)
                consts.append((vt, val if vt == 4 else None))
            const_end = pos

            tok_start = len(body) - tok_cnt * 8
            toks = [struct.unpack_from("<I", body, tok_start + ti * 8)[0] for ti in range(tok_cnt)]
            toks_op = [(w & 0xFF, w >> 8) for w in toks]

            local_unsafe, global_unsafe, dict_keys, disp_arr = analyze_script_tokens(ids, consts, toks_op)

            for ci in global_unsafe:
                if 0 <= ci < len(consts) and consts[ci][0] == 4 and consts[ci][1]:
                    global_unsafe_strings.add(consts[ci][1])

            parsed_scripts.append((sp, ver, body, const_start, const_end, consts, local_unsafe, dict_keys, disp_arr))

    modified_blobs: dict[str, bytes] = {}
    scripts_patched = 0
    consts_patched = 0

    for sp, ver, body, const_start, const_end, consts, local_unsafe, dict_keys, disp_arr in parsed_scripts:
        strict_local = local_unsafe - dict_keys if sp in SYNCED_KEY_SCRIPTS else local_unsafe
        allow_disp_exempt = sp in DISPLAY_ARRAY_SCRIPTS

        cidx_to_zh: dict[int, str] = {}
        for ci, (vt, val) in enumerate(consts):
            if vt != 4 or not val:
                continue
            if ci in strict_local:
                continue
            if val in global_unsafe_strings and not (allow_disp_exempt and ci in disp_arr):
                continue
            zh = zh_dict.get(val)
            if zh and zh != val:
                if get_specs(val) == get_specs(zh) and BRACE_RE.findall(val) == BRACE_RE.findall(zh):
                    cidx_to_zh[ci] = zh
        if not cidx_to_zh:
            continue

        pos = const_start
        chunks: list[bytes] = []
        for ci in range(len(consts)):
            np, _, _ = skip_variant(body, pos)
            if ci in cidx_to_zh:
                chunks.append(encode_gdsc_string(cidx_to_zh[ci]))
                consts_patched += 1
            else:
                chunks.append(body[pos:np])
            pos = np

        new_body = body[:const_start] + b"".join(chunks) + body[const_end:]
        # 结构完整性复核
        v_pos = const_start
        for _ in range(len(consts)):
            v_pos, _, _ = skip_variant(new_body, v_pos)
        if len(new_body) - v_pos != len(body) - const_end:
            raise RuntimeError(f"字节码重装长度校验异常: {sp}")

        comp = zstd_compress(new_body)
        modified_blobs[sp] = b"GDSC" + struct.pack("<II", ver, len(new_body)) + comp
        scripts_patched += 1

    return modified_blobs, scripts_patched, consts_patched


def _rsrc_ustr(s: str) -> bytes:
    b = s.encode("utf-8") + b"\x00"
    return struct.pack("<I", len(b)) + b


def build_translation_rsrc_bytes(atr_messages: dict[str, str], ver_str: str) -> bytes:
    parts = [int(x) for x in ver_str.split(".")[:2]]
    vmaj = parts[0] if len(parts) > 0 else 4
    vmin = parts[1] if len(parts) > 1 else 7
    out = bytearray(b"RSRC")
    out.extend(struct.pack("<5I", 0, 0, vmaj, vmin, 6))
    out.extend(_rsrc_ustr("Translation"))
    out.extend(struct.pack("<Q", 0))
    out.extend(struct.pack("<IQ", 3, 0xFFFFFFFFFFFFFFFF))
    out.extend(b"\x00" * 44)
    out.extend(struct.pack("<I", 2))
    out.extend(_rsrc_ustr("locale"))
    out.extend(_rsrc_ustr("messages"))
    out.extend(struct.pack("<II", 0, 1))
    out.extend(_rsrc_ustr("local://1"))
    ofs_pos = len(out)
    out.extend(struct.pack("<Q", 0))
    struct.pack_into("<Q", out, ofs_pos, len(out))

    out.extend(_rsrc_ustr("Translation"))
    out.extend(struct.pack("<I", 2))
    out.extend(struct.pack("<II", 0, 5))
    out.extend(_rsrc_ustr("zh"))
    items = sorted(atr_messages.items())
    out.extend(struct.pack("<III", 1, 26, len(items)))
    for k, v in items:
        out.extend(struct.pack("<I", 5))
        out.extend(_rsrc_ustr(k))
        out.extend(struct.pack("<I", 5))
        out.extend(_rsrc_ustr(v))
    out.extend(b"RSRC")
    return bytes(out)


def patch_project_binary(orig_proj: bytes, res_path: str = "res://zh_ui.res") -> bytes:
    magic, cnt = struct.unpack_from("<4sI", orig_proj, 0)
    if magic != b"ECFG":
        raise RuntimeError("project.binary 非 ECFG 格式。")
    p = 8
    entries = []
    skip_keys = {"internationalization/locale/test", "internationalization/locale/translations"}
    for _ in range(cnt):
        klen = struct.unpack_from("<I", orig_proj, p)[0]
        p += 4
        key = orig_proj[p : p + klen].decode("utf-8")
        p += klen
        vlen = struct.unpack_from("<I", orig_proj, p)[0]
        p += 4
        vb = orig_proj[p : p + vlen]
        p += vlen
        if key not in skip_keys:
            entries.append((key, vb))

    b_loc = b"zh"
    entries.append(("internationalization/locale/test", struct.pack("<II", 4, 2) + b_loc + b"\x00\x00"))

    rb = res_path.encode("utf-8") + b"\x00"
    rpad = (4 - (len(rb) & 3)) & 3
    psa = struct.pack("<III", 34, 1, len(rb)) + rb + (b"\x00" * rpad)
    entries.append(("internationalization/locale/translations", psa))

    out = bytearray(struct.pack("<4sI", b"ECFG", len(entries)))
    for key, vb in entries:
        kb = key.encode("utf-8")
        out.extend(struct.pack("<I", len(kb)) + kb + struct.pack("<I", len(vb)) + vb)
    return bytes(out)


def merge_tutorial_json(orig_bytes: bytes, zh_tut_obj: dict) -> bytes:
    orig_obj = json.loads(orig_bytes.decode("utf-8"))
    orig_clips = orig_obj.get("clips", [])
    zh_by_file = {c.get("file"): c for c in zh_tut_obj.get("clips", []) if isinstance(c, dict)}
    merged_clips = []
    for oc in orig_clips:
        zc = zh_by_file.get(oc.get("file"))
        if zc and len(oc.get("chunks", [])) == len(zc.get("chunks", [])):
            mc = dict(oc)
            mc["words"] = zc["words"]
            mc["chunks"] = zc["chunks"]
            merged_clips.append(mc)
        else:
            merged_clips.append(oc)
    out = dict(orig_obj)
    out["clips"] = merged_clips
    return json.dumps(out, ensure_ascii=False, indent=2).encode("utf-8")


def merge_patch_notes_json(orig_json_str: str, zh_notes_map: dict[str, str]) -> tuple[str, int]:
    """按版本号合并游戏内更新日志 JSON 数组；未知的新热修版本原样保留，确保跨热修不失效。"""
    if not zh_notes_map:
        return orig_json_str, 0
    try:
        items = json.loads(orig_json_str)
    except (ValueError, TypeError):
        return orig_json_str, 0
    if not isinstance(items, list):
        return orig_json_str, 0

    translated = 0
    merged = []
    for item in items:
        if isinstance(item, dict):
            ver = str(item.get("version", ""))
            zh_text = zh_notes_map.get(ver)
            if isinstance(zh_text, str) and zh_text and zh_text != item.get("text"):
                new_item = dict(item)
                new_item["text"] = zh_text
                merged.append(new_item)
                translated += 1
                continue
        merged.append(item)

    if translated == 0:
        return orig_json_str, 0
    return json.dumps(merged, ensure_ascii=False, separators=(",", ":")), translated


def compile_patch_notes_script(raw_gdsc: bytes, zh_notes_map: dict[str, str]) -> tuple[bytes, int]:
    """安全编译 scripts/core/patch_notes.gdc：仅按版本号替换 BAKED 日志数组与 known issue 样式前缀。"""
    if not zh_notes_map or raw_gdsc[:4] != b"GDSC":
        return raw_gdsc, 0

    ver, ulen = struct.unpack_from("<II", raw_gdsc, 4)
    body = zstd_decompress(raw_gdsc[12:], ulen)
    id_cnt, const_cnt, _, _ = struct.unpack_from("<4I", body, 0)
    pos = 16
    for _ in range(id_cnt):
        ilen = struct.unpack_from("<I", body, pos)[0]
        pos += 4 + ilen * 4
    const_start = pos
    consts: list[tuple[int, str | None]] = []
    for _ in range(const_cnt):
        pos, vt, val = skip_variant(body, pos)
        consts.append((vt, val if vt == 4 else None))
    const_end = pos

    cidx_to_zh: dict[int, str] = {}
    translated_versions = 0
    for ci, (vt, val) in enumerate(consts):
        if vt != 4 or not val:
            continue
        if val.lstrip().startswith("[") and '"version"' in val and '"text"' in val:
            merged_json, count = merge_patch_notes_json(val, zh_notes_map)
            if count > 0:
                cidx_to_zh[ci] = merged_json
                translated_versions += count

    if translated_versions == 0:
        return raw_gdsc, 0

    for ci, (vt, val) in enumerate(consts):
        if vt == 4 and val == "known issue":
            cidx_to_zh[ci] = "已知问题"

    pos = const_start
    chunks: list[bytes] = []
    for ci in range(len(consts)):
        np, _, _ = skip_variant(body, pos)
        if ci in cidx_to_zh:
            chunks.append(encode_gdsc_string(cidx_to_zh[ci]))
        else:
            chunks.append(body[pos:np])
        pos = np

    new_body = body[:const_start] + b"".join(chunks) + body[const_end:]
    v_pos = const_start
    for _ in range(len(consts)):
        v_pos, _, _ = skip_variant(new_body, v_pos)
    if len(new_body) - v_pos != len(body) - const_end:
        raise RuntimeError("字节码重装长度校验异常: scripts/core/patch_notes.gdc")

    return b"GDSC" + struct.pack("<II", ver, len(new_body)) + zstd_compress(new_body), translated_versions


# ============================================================================
# 4. 安装与无损还原主流程
# ============================================================================

def is_pck_patched(index: dict) -> bool:
    paths = {e["path"] for e in index["entries"]}
    return (PATCH_MARKER_PATH in paths) or ("zh_ui.res" in paths)


def _body_matches_backup(pck_path: Path, bak_path: Path, orig_dir_off: int) -> bool:
    """多点抽样校验 pck_path 与 bak_path 在 [40 .. orig_dir_off] 数据区是否完全一致，杜绝跨版本错位拼接导致闪退。"""
    if not pck_path.is_file() or not bak_path.is_file():
        return False
    if pck_path.stat().st_size < orig_dir_off or bak_path.stat().st_size < orig_dir_off:
        return False
    chunk = 65536
    probe_offsets = [
        40,
        max(40, orig_dir_off // 4),
        max(40, orig_dir_off // 2),
        max(40, (orig_dir_off * 3) // 4),
        max(40, orig_dir_off - chunk),
    ]
    with open(bak_path, "rb") as fb, open(pck_path, "rb") as fp:
        for ofs in probe_offsets:
            read_len = min(chunk, max(0, orig_dir_off - ofs))
            fb.seek(ofs)
            fp.seek(ofs)
            if fb.read(read_len) != fp.read(read_len):
                return False
    return True


def backup_matches_original(pck_path: Path, cur_idx: dict, bak_path: Path, bak_idx: dict) -> bool:
    """精确核验原版 Defilade.pck 与 Defilade.pck.bak 是否为同一构建（文件大小 + 目录表偏移 + 全量目录 MD5 + 数据区抽样）。"""
    if not pck_path.is_file() or not bak_path.is_file():
        return False
    if is_pck_patched(bak_idx):
        return False
    if pck_path.stat().st_size != bak_path.stat().st_size:
        return False
    if bak_idx.get("dir_off") != cur_idx.get("dir_off"):
        return False
    cur_md5 = cur_idx.get("dir_md5")
    bak_md5 = bak_idx.get("dir_md5")
    if cur_md5 is None or bak_md5 != cur_md5:
        return False
    return _body_matches_backup(pck_path, bak_path, cur_idx["dir_off"])


def restore_from_backup(cipher: DefiladeCipher, game_dir: Path) -> bool:
    pck_path = game_dir / "Defilade.pck"
    bak_path = game_dir / "Defilade.pck.bak"

    cur_idx = cipher.read_pck_index(pck_path)
    if not is_pck_patched(cur_idx):
        stale_backup = False
        if bak_path.is_file():
            try:
                bak_idx = cipher.read_pck_index(bak_path)
                stale_backup = not backup_matches_original(pck_path, cur_idx, bak_path, bak_idx)
            except Exception:
                stale_backup = True
        if stale_backup:
            print(
                "[安全拦截] 当前 Defilade.pck 已是未打补丁的英文原版（可能刚经 Steam 热修更新）。\n"
                "          检测到旧备份 Defilade.pck.bak 与当前原版不一致，已阻止覆盖以防游戏版本降级！\n"
                "          如需为新版安装汉化，请直接运行「一键安装汉化」（会自动刷新备份）。"
            )
        else:
            print("[提示] 当前 Defilade.pck 已是纯净英文原版，无需还原。")
        return False

    if not bak_path.is_file():
        print("[提示] 未找到备份文件 Defilade.pck.bak。若当前并非原版，请在 Steam 中验证游戏文件完整性。")
        return False

    bak_idx = cipher.read_pck_index(bak_path)
    if is_pck_patched(bak_idx):
        raise RuntimeError("备份文件 Defilade.pck.bak 似乎包含补丁标记，为安全起见已停止覆盖，请使用 Steam 验证游戏完整性。")

    orig_dir_off = bak_idx["dir_off"]
    bak_size = bak_path.stat().st_size

    # 若主数据区多点校验完全一致，直接极速恢复 40B 文件头与尾部目录表；否则执行完整文件拷贝还原
    fast_ok = _body_matches_backup(pck_path, bak_path, orig_dir_off)

    t0 = time.perf_counter()
    if fast_ok:
        with open(bak_path, "rb") as fb, open(pck_path, "r+b") as fp:
            orig_hdr = fb.read(40)
            fb.seek(orig_dir_off)
            orig_tail = fb.read()
            fp.seek(0)
            fp.write(orig_hdr)
            fp.seek(orig_dir_off)
            fp.write(orig_tail)
            fp.truncate(bak_size)
    else:
        print("正在从备份完整复制还原 Defilade.pck ...")
        shutil.copy2(bak_path, pck_path)

    # 校验还原结果
    restored_idx = cipher.read_pck_index(pck_path)
    assert (not is_pck_patched(restored_idx)) and pck_path.stat().st_size == bak_size
    dt = time.perf_counter() - t0
    print(f"[成功] 已无损还原英文原版 Defilade.pck！（耗时 {dt:.2f} 秒）")
    return True


def install_patch(cipher: DefiladeCipher, game_dir: Path) -> None:
    t0 = time.perf_counter()
    pck_path = game_dir / "Defilade.pck"
    bak_path = game_dir / "Defilade.pck.bak"
    data_dir = get_data_dir()

    zh_strings = json.loads((data_dir / "zh_strings.json").read_text(encoding="utf-8"))
    zh_atr = json.loads((data_dir / "zh_ui_atr.json").read_text(encoding="utf-8"))
    zh_tut = json.loads((data_dir / "tutorial_zh.json").read_text(encoding="utf-8"))
    patch_notes_file = data_dir / "patch_notes_zh.json"
    zh_patch_notes = json.loads(patch_notes_file.read_text(encoding="utf-8")) if patch_notes_file.is_file() else {}

    print("1/4 正在检测当前封包状态与原版备份 ...")
    cur_idx = cipher.read_pck_index(pck_path)
    currently_patched = is_pck_patched(cur_idx)

    if not currently_patched:
        # 当前 Defilade.pck 为纯净原版（首次安装或 Steam 刚更新了游戏版本） -> 自动建立/刷新完全匹配的 .bak 备份！
        need_copy = True
        if bak_path.is_file():
            try:
                b_idx = cipher.read_pck_index(bak_path)
                if backup_matches_original(pck_path, cur_idx, bak_path, b_idx):
                    need_copy = False
            except Exception:
                need_copy = True
        if need_copy:
            print(f"    检测到全新或更新后的原版封包 ({pck_path.stat().st_size / (1024**3):.2f} GB)，正在同步备份 Defilade.pck.bak ...")
            shutil.copy2(pck_path, bak_path)
    else:
        if not bak_path.is_file():
            raise RuntimeError("当前 Defilade.pck 已打过补丁，但未找到原版备份 Defilade.pck.bak。请先在 Steam 验证游戏文件完整性。")

    bak_idx = cipher.read_pck_index(bak_path)
    if is_pck_patched(bak_idx):
        raise RuntimeError("Defilade.pck.bak 非纯净原版，请先在 Steam 验证游戏文件完整性并删除损坏的 .bak 文件。")

    file_base = bak_idx["file_base"]
    orig_dir_off = bak_idx["dir_off"]
    entries = [dict(e) for e in bak_idx["entries"]]
    by_path = {e["path"]: e for e in entries}

    print(f"2/4 正在动态分析字节码并编译中文词条（词库共 {len(zh_strings)} 条 + 控件映射 {len(zh_atr)} 条）...")
    modified_blobs, scripts_patched, consts_patched = analyze_and_compile_scripts(
        cipher, bak_path, file_base, entries, zh_strings
    )

    patch_notes_versions = 0
    with open(bak_path, "rb") as fb:
        if zh_patch_notes and "scripts/core/patch_notes.gdc" in by_path:
            orig_pn = cipher.read_pck_file(fb, file_base, by_path["scripts/core/patch_notes.gdc"])
            new_pn, patch_notes_versions = compile_patch_notes_script(orig_pn, zh_patch_notes)
            if patch_notes_versions > 0:
                modified_blobs["scripts/core/patch_notes.gdc"] = new_pn
                scripts_patched += 1

        if "Assets/Audio/tutorial/tutorial.json" in by_path:
            orig_tut = cipher.read_pck_file(fb, file_base, by_path["Assets/Audio/tutorial/tutorial.json"])
            modified_blobs["Assets/Audio/tutorial/tutorial.json"] = merge_tutorial_json(orig_tut, zh_tut)

        orig_proj = cipher.read_pck_file(fb, file_base, by_path["project.binary"])
        modified_blobs["project.binary"] = patch_project_binary(orig_proj, "res://zh_ui.res")
        fb.seek(0)
        orig_enc_hdr = fb.read(40)

    res_bytes = build_translation_rsrc_bytes(zh_atr, bak_idx["ver"])
    modified_blobs["zh_ui.res"] = res_bytes

    meta_bytes = json.dumps(
        {
            "patch": "defilade-cn-patcher",
            "version": PATCH_VERSION,
            "scripts": scripts_patched,
            "consts": consts_patched,
            "patch_notes_versions": patch_notes_versions,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    modified_blobs[PATCH_MARKER_PATH] = meta_bytes

    for extra_p, extra_b in [("zh_ui.res", res_bytes), (PATCH_MARKER_PATH, meta_bytes)]:
        if extra_p not in by_path:
            rp = extra_p.encode("utf-8")
            rp_padded = rp + (b"\x00" * ((4 - (len(rp) & 3)) & 3))
            ne = {
                "path": extra_p,
                "raw_path": rp_padded,
                "rel_ofs": 0,
                "size": len(extra_b),
                "md5": hashlib.md5(extra_b).digest(),
                "flags": 1,
            }
            entries.append(ne)
            by_path[extra_p] = ne

    pn_note = f" + {patch_notes_versions} 版更新日志" if patch_notes_versions else ""
    print(f"    已安全编译 {scripts_patched} 个脚本（注入 {consts_patched} 处汉化常量）{pn_note} + 语音教程字幕 + 按钮层翻译资源。")
    print("3/4 正在执行双层流加密增量重打包 ...")

    write_cursor = (orig_dir_off + 15) & ~15
    tail_buf = bytearray(b"\x00" * (write_cursor - orig_dir_off))

    for path_key, plain_bytes in modified_blobs.items():
        cur_abs = orig_dir_off + len(tail_buf)
        align_pad = (16 - (cur_abs & 15)) & 15
        if align_pad:
            tail_buf.extend(b"\x00" * align_pad)
            cur_abs += align_pad
        fae_blob, plain_md5 = cipher.fae_encrypt(plain_bytes)
        tail_buf.extend(cipher.sm64_xor(fae_blob, cur_abs))
        e = by_path[path_key]
        e["rel_ofs"] = cur_abs - file_base
        e["size"] = len(plain_bytes)
        e["md5"] = plain_md5
        e["flags"] = 1

    new_dir_off = orig_dir_off + len(tail_buf)
    align8 = (8 - (new_dir_off & 7)) & 7
    if align8:
        tail_buf.extend(b"\x00" * align8)
        new_dir_off += align8

    dir_parts = []
    for e in entries:
        rp = e["raw_path"]
        dir_parts.append(struct.pack("<I", len(rp)) + rp + struct.pack("<QQ", e["rel_ofs"], e["size"]) + e["md5"] + struct.pack("<I", e["flags"]))
    dir_plain = b"".join(dir_parts)
    dir_fae, _ = cipher.fae_encrypt(dir_plain)
    tail_buf.extend(cipher.sm64_xor(struct.pack("<I", len(entries)) + dir_fae, new_dir_off))

    hdr_plain = bytearray(cipher.sm64_xor(orig_enc_hdr, 0))
    struct.pack_into("<Q", hdr_plain, 32, new_dir_off)
    new_enc_hdr = cipher.sm64_xor(bytes(hdr_plain), 0)

    # 写入前强制校验目标 Defilade.pck 数据体与备份完全一致，若曾发生跨版本混写则先从备份重置基底
    if not _body_matches_backup(pck_path, bak_path, orig_dir_off):
        print("    检测到封包数据区与备份基底不一致，正在先从备份对齐基底 ...")
        shutil.copy2(bak_path, pck_path)

    with open(pck_path, "r+b") as fp:
        fp.seek(0)
        fp.write(new_enc_hdr)
        fp.seek(orig_dir_off)
        fp.write(tail_buf)
        fp.truncate()

    print("4/4 正在回读校验全部加密块与 MD5 完整性 ...")
    v_idx = cipher.read_pck_index(pck_path)
    v_by_path = {e["path"]: e for e in v_idx["entries"]}
    with open(pck_path, "rb") as fv:
        for path_key, expected_plain in modified_blobs.items():
            if cipher.read_pck_file(fv, v_idx["file_base"], v_by_path[path_key]) != expected_plain:
                raise RuntimeError(f"回读校验不一致: {path_key}")

    dt = time.perf_counter() - t0
    print(f"\n[成功] 简体中文汉化安装完毕！共校验通过 {len(modified_blobs)} 个资源块（总耗时 {dt:.2f} 秒）。")
    print(f"       原版备份保留于: {bak_path}")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Defilade Demo 简体中文一键汉化与还原工具")
    parser.add_argument("--action", choices=["install", "restore", "status", "menu"], default="menu", help="执行操作")
    parser.add_argument("--game-dir", default=None, help="手动指定 Defilade Demo 游戏根目录")
    parser.add_argument("--non-interactive", action="store_true", help="非交互模式（不等待回车退出）")
    args = parser.parse_args()

    print("=" * 66)
    print(f"  Defilade Demo 简体中文汉化补丁工具 v{PATCH_VERSION} (保留军事术语版)")
    print("=" * 66)

    game_dir = find_game_dir(args.game_dir)
    if game_dir is None:
        if args.non_interactive:
            print("[错误] 未能自动定位游戏目录，请通过 --game-dir 指定路径。")
            sys.exit(1)
        game_dir = ask_game_dir_interactively()

    exe_path = game_dir / "Defilade.exe"
    pck_path = game_dir / "Defilade.pck"
    bak_path = game_dir / "Defilade.pck.bak"
    print(f"游戏目录: {game_dir}")

    try:
        cipher = DefiladeCipher.from_local_game(exe_path, pck_path)
        idx = cipher.read_pck_index(pck_path)
        patched_entry = is_pck_patched(idx)
        status_str = "已安装中文汉化" if patched_entry else "英文原版 (未打补丁)"
        bak_str = "尚未创建"
        if bak_path.is_file():
            if not patched_entry:
                try:
                    b_idx = cipher.read_pck_index(bak_path)
                    bak_str = "存在 (与当前原版一致)" if backup_matches_original(pck_path, idx, bak_path, b_idx) else "存在 (旧版备份，安装时将自动刷新)"
                except Exception:
                    bak_str = "存在 (无法校验，安装时将自动刷新)"
            else:
                bak_str = "存在"
        print(f"当前状态: {status_str}  |  引擎版本: Godot {idx['ver']}  |  原版备份: {bak_str}")

        action = args.action
        if action == "status":
            return

        if action == "menu":
            print("\n请选择要执行的操作：")
            print("  [1] 一键安装 / 更新简体中文汉化（自动备份原版）")
            print("  [2] 一键无损还原英文原版")
            print("  [Q] 退出")
            choice = input("\n请输入选项 [默认 1]: ").strip().lower()
            if choice in ("", "1"):
                action = "install"
            elif choice == "2":
                action = "restore"
            else:
                print("已取消。")
                return

        print()
        if action == "install":
            install_patch(cipher, game_dir)
        elif action == "restore":
            restore_from_backup(cipher, game_dir)

    except Exception as exc:
        print(f"\n[失败] {exc}")
        if not args.non_interactive:
            input("\n按回车键退出...")
        sys.exit(1)

    if not args.non_interactive:
        input("\n全部完成，现在可直接从 Steam 启动游戏！按回车键关闭窗口...")


if __name__ == "__main__":
    main()
