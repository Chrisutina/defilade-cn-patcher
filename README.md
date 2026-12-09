# Defilade Demo 简体中文一键汉化补丁（保留硬核术语版）

针对 Steam 战术微操沙盒 / RTS 游戏 **Defilade Demo**（Godot 4.7 定制分支）打造的**全开源、免密钥硬编码、抗热修更新**简体中文本地化工具。

---

## 核心特性

- **真正的一键安装与无损还原**：自动扫描注册表与全盘符 Steam 库定位游戏目录；双击 `一键安装汉化.bat` 数秒内完成备份与注入，双击 `一键还原原版.bat` 0.1 秒内恢复与 Steam 官方清单完全一致的原版封包。
- **专业军武型号保留 + 中文简称对照**：拒绝机翻味词不达意——`T-72 坦克`、`T-90 坦克`、`Leopard 2 坦克`、`BMP 步战车`、`Bradley 步战车`、`Stryker 装甲车`、`TOS-1A 喷火炮`、`Grad 火箭炮`、`Scud 导弹车`、`MANPADS 防空兵`、`MEDEVAC 医疗车`、`IED 路边炸弹`、`ATGM`、`FOB`、`HQ`、`FPV`、`RTS`、`Co-op`、`AI`、`MSAA`、`FPS`、`Vsync`、`UPnP`、`Tailscale` 等既保留硬核英文型号/缩写，又在建造栏与单位卡上提供清晰中文简称，一眼即懂。
- **克制有度的本土化表达**：战术按钮、HUD 状态栏干净利落；兵种说明、画质备注、语音教程字幕与大头兵战场气泡适度融入自然玩家语感（如纯手工土木打灰、补给快递截胡、弹药架飞头、核显救星等，点到为止不尬演）。
- **抗游戏小版本热修**：不依赖死板的字节码偏移，而是在玩家本地实时对 `.gdc` 脚本执行 **Token 词法流静态安全分析**（自动跳过字典键、比较分支与节点索引，严校验 `%s` / `%d` 格式化占位符顺序），并结合 Godot 原生 `TranslationServer`（`Control::atr`）渲染按钮层敏感短词。即使官方半夜推送小补丁，重新运行脚本即可自动创建新版备份并重新注入。
- **100% 纯净合规与安全透明**：
  - 仓库**不包含**任何受版权保护的原版 `.pck` / `.gdc` 游戏资产，也**不硬编码**任何私有加密密钥（运行时直接从玩家本地正版 `Defilade.exe` 动态解析参数并走 Windows 原生 `BCrypt` 硬件加速加解密）。
  - Release 单文件包由 GitHub Actions 官方云端构建并附带 `SHA256SUMS.txt`，拒绝来路不明的黑盒可疑程序。

---

## 快速使用（两种方式任选）

### 方式一：下载 Release 整合包（推荐普通玩家，零环境依赖）

1. 前往本仓库右侧 **Releases** 页面下载最新的 `Defilade-CN-Patcher-vX.Y.Z-win64.zip` 并解压到任意位置。
2. 双击 **`一键安装汉化.bat`** —— 脚本会自动定位 Steam 中的 `Defilade Demo`，自动生成 `Defilade.pck.bak` 备份并在约 4 秒内完成汉化校验。
3. 需要恢复英文原版时，双击 **`一键还原原版.bat`** 即可秒级无损还原。

### 方式二：直接运行开源仓库（纯源码党）

1. Clone 或下载本仓库源码，直接双击 **`一键安装汉化.bat`**。
2. 若本机已安装 Python 3.14+（或含 `zstandard` 的 Python 3.10+），将直接运行；若本机无 Python 环境，引导脚本会自动在当前目录 `.runtime/` 下拉取约 11 MB 的 Python 官方免安装绿色嵌入式包（不写注册表、不改系统环境变量）并完成安装。

命令行高级参数：

```powershell
# 查看当前游戏目录与补丁状态
python src/patcher.py --action status

# 非交互式指定目录一键安装 / 还原
python src/patcher.py --action install --game-dir "D:\Steam\steamapps\common\Defilade Demo" --non-interactive
python src/patcher.py --action restore --game-dir "D:\Steam\steamapps\common\Defilade Demo" --non-interactive
```

---

## 目录结构与自定义词条

所有译文均为纯文本 UTF-8 JSON，哪怕使用编译版 `.exe`，只要保留同级 `data/` 文件夹，修改 JSON 后重新双击 `一键安装汉化.bat` 即可立即生效：

```text
defilade-cn-patcher/
├── 一键安装汉化.bat            # 双击一键备份并安装/更新汉化（优先直调同级 EXE）
├── 一键还原原版.bat            # 双击秒级恢复英文原版 Defilade.pck（内置热修防降级保护）
├── CHANGELOG.md                # 各版本更新说明
├── data/
│   ├── zh_strings.json         # 5,923 条 GDSC 字节码界面、建造栏、属性卡、工事报错、RTS 规则与提示译文
│   ├── zh_ui_atr.json          # 118 条按钮/标签层 TranslationServer 兜底映射表
│   ├── tutorial_zh.json        # 10 段语音教程时间轴对齐字幕
│   └── patch_notes_zh.json     # 游戏内更新日志（按版本号结构化合并，跨热修兼容）
├── src/
│   ├── patcher.py              # 核心动态解析、安全筛查、防降级校验与尾部增量重打包引擎
│   └── bootstrap.ps1           # 纯源码环境免安装 Python 引导脚本
├── tools/
│   ├── build_exe_local.bat     # 本地打包免依赖 Defilade-CN-Patcher.exe 脚本
│   ├── package_release.py      # UTF-8 发行包组装与 SHA-256 校验脚本
│   └── extract_release_notes.py # 从 CHANGELOG.md 提取指定版本 Release 说明
├── tests/                      # 自动化防降级、词库占位符与发行包完整性测试
└── .github/workflows/
    └── release.yml             # GitHub Actions 自动测试、构建与发布流水线
```

> **贡献提示**：修改 `data/zh_strings.json` 时，请务必保持句内 `%s`、`%d`、`%.0f`、`%.1f` 等格式化占位符的**数量、类型与先后顺序**与英文原句一致（补丁引擎内置自动校验，若占位符不匹配会自动跳过该条以防游戏运行报错）。

---

## 常见问题

- **Q：Steam 更新游戏后汉化失效了怎么办？能先点「一键还原原版」吗？**  
  A：Steam 更新会把 `Defilade.pck` 替换回新版原包。**直接再双击一次 `一键安装汉化.bat`** 即可，脚本会通过目录表全量 MD5 识别新版原包、自动刷新 `Defilade.pck.bak` 备份并重新注入汉化。从 `v1.0.1` 起，「一键还原原版」内置防降级保护，若误在热修后的原版上点击还原，脚本会自动拦截以防旧 `.bak` 回退游戏版本。
- **Q：中文显示成方框 `□□□` 怎么办？**  
  A：游戏内置动态字库默认通过 Windows DirectWrite 回退调用系统 `Microsoft YaHei`（微软雅黑），正常 Windows 10/11 中文系统无需额外装字体即可清晰混排显示。

---

## 免责声明与开源协议

本项目代码与原创译文采用 [MIT License](./LICENSE) 开源，仅供正版玩家学习交流使用。游戏本体、名称及相关资产版权归原作者 **RBGames** 所有。
