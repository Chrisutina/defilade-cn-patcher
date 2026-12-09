# 更新日志 (Changelog)

## [v1.1.0] - 2026-12-09

彻底修复游戏内建造模块大量英文残留的架构根因，并将汉化范围从纯 UI 脚本扩展到全量实战建造、单位属性、工事报错、班组指令与 RTS 规则面板。

### 核心架构修复（彻底解决建造栏大面积英文残留）
- **解除全局连坐封锁（精确作用域静态分析）**：重构 `src/patcher.py` 的 GDSC 词法分析器——原先只要百科字典 `ui_guide_words.gdc` 将 `"TANK"`、`"TRENCH"`、`"DEFENCES"` 等词用作字典键，引擎就一刀切禁止全项目 199 个脚本替换这些词；但建造侧边栏（`rts_sidebar.gdc` / `console_look.gdc`）与建造轮盘（`build_ring.gdc`）使用自定义 `_draw()` / `Font.draw_string()` 渲染，不会触发 `Control::atr()`，导致 21 张核心建造卡与 `DEFENCES` 分类标签一直裸露英文。新版改为**仅跨脚本 `==`/`!=` 与字符串匹配调用全局保护，纯字典键仅局部保护**，彻底释放 96+ 个界面词直注。
- **修复字节码分析漏检**：修正字典下标 `d["key"]` 的操作码识别（`0xC9..0xCA`），新增 `node.name = "..."` 节点名赋值保护、`"X" in container` 成员判断与 `begins_with`/`ends_with`/`contains`/`trim_suffix` 字符串匹配保护。
- **查表字典同步与展示数组豁免**：为直接以界面显示词作键的 5 个查表脚本（`key_tips.gdc` 快捷键角标、`squad_pips.gdc` 老兵徽章、`ui_guide_stats.gdc` 属性表悬停说明、`general_league_board.gdc` / `general_league_pane.gdc`）增加锁步同步替换；对 `TOOL_NAME` / `KIND_NAME` / `CAT_WORD` 纯展示数组豁免无关脚本的同名枚举比较封锁。

### 建造模块与全游戏补全翻译（词库增至 5,923 条，注入 216 个脚本 / 6,151+ 处文本）
- **侧边建造栏 86/86 卡片全量中文化**：
  - 4 个分类标签全部汉化（`防御工事` / `基地` / `步兵` / `装甲力量`）；
  - 21 张此前被架构 Bug 吞掉的核心卡片恢复中文（`坦克`、`武装皮卡`、`掘壕车`、`步枪兵`、`机枪手`、`医疗兵`、`精确射手`、`工兵`、`工兵班`、`战壕`、`铁丝网`、`地堡`、`沙袋掩体`、`前哨站`、`地道`、`兵营`、`载具工厂`、`科研所`、`停机坪`、`空中打击` 等）；
  - 15+ 个军武载具/装备卡片采用**「型号 + 中文简称」**格式（如 `T-72 坦克`、`T-90 坦克`、`Leopard 2 坦克`、`BMP 步战车`、`Bradley 步战车`、`Stryker 装甲车`、`BTR-80 装甲车`、`TOS-1A 喷火炮`、`Kozak-5 装甲车`、`MaxxPro 防雷车`、`Grad 火箭炮`、`Scud 导弹车`、`Jeep 吉普车`、`RPG 火箭筒手`、`MANPADS 防空兵`、`MEDEVAC 医疗车`、`IED 路边炸弹`、`Black Hawk 直升机` 等）。
- **单位/载具/工事属性卡与悬浮面板**：补全 `stats_sheet.gdc`、`unit_stats.gdc`、`ui_guide_stats.gdc`、`hull_readout.gdc`、`hover_plate.gdc` 全套属性条目（伤害、击倒需弹、射速、散布落点、随身装备、身体机能、主炮、机炮、炮射导弹、抢修履带、击毁坦克需弹等）。
- **新增 15 个非 UI 实战脚本纳入安全汉化**：
  - **造工事现场红字报错**：`scripts/world/defence_line.gdc`、`trench.gdc`、`bunker.gdc`、`tank_pit.gdc`（如超出地图边界、压在道路上、未落在战壕上、战壕拐弯过急、此处无法挖掘等）；
  - **载具/兵种/军衔/服役战绩**：`scripts/vehicles/vehicle.gdc`、`scripts/units/soldier_class.gdc`、`scripts/units/veterancy.gdc`（同时修正旧版将步兵军衔 `FIGHTER` 误译为“战斗机”、`CHF` 误译为“箔条”的乌龙）；
  - **班组指令与突击战术**：`scripts/ai/squad.gdc`、`scripts/ai/assault_play.gdc`；
  - **前哨驻军报错、联机提示、性能实验室与 RTS 自定义规则（272 条）**：`scripts/core/net_garrison.gdc`、`net_game.gdc`、`net_command.gdc`、`perf_lab.gdc`、`perf_lab_switches.gdc`、`rts_settings.gdc`。
- **菜单与模式收尾**：补全 `loadout_menu.gdc`、`force_menu.gdc`、`army_menu.gdc`、`menu.gdc`、`hud.gdc` 剩余 BBCode 编成提示、`chat_box.gdc` 斜杠命令说明，以及基准测试、CQB 实验室、大逃杀、工作室与指挥官联赛模式词条。

---

## [v1.0.1] - 2026-12-08

适配 **Defilade Demo** Steam 热修构建 **Build 27136715**（游戏内版本 `v0.1.212`，2026-12-04 更新，该热修亦修复了民间汉化退出崩溃等问题）。

### 安全修复（防热修后误操作降级）
- **拦截热修后的误还原降级**：当 `Defilade.pck` 已因 Steam 更新被替换为纯净英文原版时，运行「一键还原原版」会直接触发安全拦截并拒绝覆盖，防止旧版 `Defilade.pck.bak` 把游戏回退到上一构建。
- **目录表全量 MD5 备份核验**：`read_pck_index()` 同步校验目录表 `dir_md5`（覆盖包内全部 15,061 个文件校验值），杜绝后续热修体积相近或抽样命中导致未自动刷新 `.bak` 的隐患。
- **状态提示增强**：`--action status` 与启动状态栏现在会直接标明旧 `.bak` 是否与当前原版一致。

### 发行包与启动入口修复
- **修复 `v1.0.0` 发行 ZIP 双击无法启动**：补齐发行包漏打的 `src/bootstrap.ps1`、`data/patch_notes_zh.json` 与 `CHANGELOG.md`。
- **双击 `.bat` 直调单文件 EXE**：`一键安装汉化.bat` 与 `一键还原原版.bat` 改为优先直接调用同级 `Defilade-CN-Patcher.exe`（免绕 PowerShell 启动），仅在纯源码环境下回退 `src/bootstrap.ps1`。

### 补全漏译（+118 条 UI/HUD 词条 + 3 版游戏内更新日志）
- **游戏内更新日志结构化汉化**：新增 `data/patch_notes_zh.json`，按版本号结构化合并 `scripts/core/patch_notes.gdc`（完整覆盖 `v0.1.212` / `v0.1.211` / `v0.1.210` 三版日志），保留“已知问题”小节原有样式；后续 Steam 推新热修时已译版本仍保持生效，不会因整段文本变化而全部失效。
- **设置菜单漏译**：补全 `游戏设置 -> 界面` 中的 `Fill screen`（填满屏幕）及其副标题 `the battle, not the menus`，以及地图规模选项与说明等词条。
- **HUD 键位与工事提示**：补齐 `scripts/ui/hud.gdc` 中带 BBCode 颜色标签的键位说明、战壕/铁丝网/地雷/伪装网建造提示与战场态势状态条。
- **战术暂停说明**：补齐指南中两句 `SPACE` 战术暂停说明。

### 升级与安装说明
- 如果你的游戏刚经历 Steam 热修更新，**无需也不要先点「一键还原原版」**，直接双击 **`一键安装汉化.bat`** 即可自动用最新原版刷新 `Defilade.pck.bak` 并完成汉化。

---

## [v1.0.0] - 2026-12-03

- 首个公开发布版本：支持动态本地 PE 参数解析（零密钥硬编码）、GDSC 字节码词法流安全分析、尾部增量重打包、4,858 条脚本译文 + 118 条控件 `TranslationServer` 映射 + 10 段语音教程时间轴对齐中文字幕。
