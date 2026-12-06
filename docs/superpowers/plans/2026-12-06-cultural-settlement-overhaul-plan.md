# FFPA — Cultural Settlement System 全面大翻修计划

- 日期：2026-12-06
- 适用仓库：`ffpa-cultural-settlement-system`（`com.wyb.ffpa-cultural-settlement-system`）
- 对标范式：`2050-firefall-myflavor` 的统一风格总纲（`docs/agent-style-guide.md`）、自制美术规范（`2026-12-03` + `12-04` 返工增补）与日志表现层/零裸变量规约（`2026-12-05`）
- 配套美术规格书：[docs/superpowers/specs/2026-12-06-cultural-settlement-art-spec.md](../specs/2026-12-06-cultural-settlement-art-spec.md)
- 工程红线：**不修改任何拓殖推进公式、路线判定、费用（£100,000）、并行名额、AI 策略或任何 `ffcs_*_v1`/`_v2` 存档变量契约**；施工时严格避开仓库当前已有的未提交开发改动（仅修改本地化、日志/修正视觉字段与美术资产）。

---

## 1. 现状诊断与核心偏差

本仓库共 56 个双语本地化键（`ffcs_cultural_settlement_l_*.yml`），1 条日志（`je_ffcs_cultural_settlement_overview`）、1 项外交行动（`da_ffcs_establish_cultural_settlement`）、1 个州级静态修正（`ffcs_cultural_settlement_project`）、1 个自定义只读日志小组件（`gui/journal_entry_widgets/ffcs_settlement_overview.gui`）及 1 张既有透镜图标。

1. **文风黑名单重灾区**：
   - 4 处高频出现明确禁用的中二灾难词 **“大火”**（英文侧同理核查 `the Fire`）：
     - `law_colonial_resettlement_desc`：“大火使旧国瓦解……”
     - `law_frontier_colonization_desc`：“大火后的国境……”
     - `da_ffcs_establish_cultural_settlement_desc`：“大火摧毁了旧国的道路……”
     - `je_ffcs_cultural_settlement_overview_reason`：“大火击碎了旧国……”
   - 法律描述与外交行动描述把叙事开篇与大段底层工程说明直接硬拼在一起（如直接解释 `$state_colony_growth_creation_factor$` 减值为何存在），需要按“开篇历史政治叙事 + 分段克制清晰的机制规则说明”重构排版层次。
   - `je_ffcs_cultural_settlement_overview_reason` 仅 3 句，篇幅远低于标准日志主文（220–320 字）且混杂了界面操作指引（“下方列出……点击项目即可打开所在州”），应将主文升格为纯叙事（核战断代后流散人口、地籍户籍记忆与主权重塑的张力），把简明操作提示留给 `status_desc` 与小组件本身的 tooltip。
2. **表现层与可见条件核查**：
   - `common/journal_entries/ffcs_settlement_journal_entries.txt` 的 `outcome` 带有 `flags = { hidden invalid_outcome }`，其 `has_variable = ffcs_active_settlement_count_v1` 为隐藏失效条件，不直接暴露给玩家；需复核 `common/diplomatic_actions/ffcs_cultural_settlement.txt` 及其调用的 `scripted_triggers` 是否存在任何玩家可见的裸变量，若有则统一以 `hidden_trigger` + `custom_tooltip` 收口。
   - 全仓统一采用 Victoria 3 原版深色语义高亮标签（`#header`、`#V`、`#O`、`#P`、`#N`、`#lore`），不新增 `textformatting.gui`，零反向依赖。
3. **美术资产缺口**：
   - 现有 `gfx/interface/icons/lens_toolbar_icons/da_ffcs_establish_cultural_settlement.dds` 为 `100×100`，且直接复用作日志图标；按新规范重绘为 600×600 高精度母图，同源双导出 `100×100` 透镜版与 `150×150` 日志版，全面对齐 FFPA 风格、24 px 辨识度与暖黄铜质感；
   - 州级修正 `ffcs_cultural_settlement_project` 当前定义为空块 `{ }` 无专属图标，补充专属 B 类图标 `ffcs_icon_settlement_corridor.dds` 绑定到该修正，提升地图州面板与日志的视觉辨识度。

---

## 2. 分层改造方案

### 2.1 双语语言重写（Gemini 执行）

| 文本槽位 | 改造方向 | 规则与尺度约束 |
|---|---|---|
| `law_colonial_resettlement_desc` / `law_frontier_colonization_desc` | 清除“大火”，以冷峻政治史笔法写出两种拓殖法律的政治取向差异（国家主导的跨海/故土再安置 vs 陆疆纵队推进），随后以清晰 `#header` 分区给出准确的故土拓殖规则与法律效果说明 | 保留全部机制事实（故土范围、`$neoimperialism$` 解锁、制度并行名额、£100,000 海路费用与 1 级港口、`$state_colony_growth_creation_factor$` 说明、移民吸引力 `+50%`） |
| `da_ffcs_establish_cultural_settlement` 与 `_desc` / 通知文案 | 清除“大火”，将外交行动说明拆成“2–3 句历史语境 + 紧凑清晰的陆/海路线与推进规则”；通知文案更具现场纪实感 | 保持 `FFCS_*_TT` 条件短句自然、准确、不暴露内部变量 |
| `je_ffcs_cultural_settlement_overview_reason` 与 `_status` | 主文重写为 220–300 字纯叙事（大崩溃后的疆界解体、户籍地籍与故土记忆如何成为主权动员工具、陆海拓殖纵队背后的财政与竞争博弈），移出“下方列出/点击打开”等界面说明书；`_status` 保持 1 句动态焦点提示 | 严禁出现“大火/烈火/天火”、科员账本味；双语动态引用与概念链接 100% 对齐 |
| `ffcs_cultural_settlement_project_desc` / 游戏规则与调试文案 | 州级修正 `_desc` 改写为 50–80 字 `#lore` 厚重史笔，交代测绘纵队、地方交涉与补给线推进；游戏规则与 UI 标签保持克制统一的原版深色高光 | 不更改任何技术键名，保持 UTF-8 BOM 与双语键集合完全一致 |

### 2.2 美术资产接入映射（共 2 件，详见配套 Art Spec）

- 源文件落盘目录：`Victoria 3/mod/ffpa-art-src/ffpa-cultural-settlement-system/icons/`
- 成品 `.dds` 路径（本仓库 `gfx/` 下）：

| 资产 ID | PNG 尺寸 | 游戏内 `.dds` 路径与尺寸 | 接入目标 |
|---|---|---|---|
| `ffcs_icon_homeland_settlement` | 600×600 RGBA | 1) `gfx/interface/icons/ffcs_icons/ffcs_icon_homeland_settlement.dds`（150×150 BGRA32）<br>2) `gfx/interface/icons/lens_toolbar_icons/da_ffcs_establish_cultural_settlement.dds`（100×100 BGRA32，重绘替换） | 1) `je_ffcs_cultural_settlement_overview` 日志图标<br>2) `da_ffcs_establish_cultural_settlement` 外交透镜按钮图标 |
| `ffcs_icon_settlement_corridor` | 600×600 RGBA | `gfx/interface/icons/ffcs_icons/ffcs_icon_settlement_corridor.dds`（150×150 BGRA32） | `common/static_modifiers/ffcs_settlement_modifiers.txt` 中 `ffcs_cultural_settlement_project` 的 `icon = ...` |

---

## 3. 执行步骤与验证清单

1. **阶段 A（与 GPT Image 生图并行）**：
   - 重写 `localization/simp_chinese/ffcs_cultural_settlement_l_simp_chinese.yml` 与 `localization/english/ffcs_cultural_settlement_l_english.yml`；
   - 复核外交行动与日志的所有玩家可见条件，确认零裸变量；
   - 运行 `python3 tools/validate_mod.py` 与双语键集合/BOM/标签闭合校验 + `git diff --check`。
2. **阶段 B（GPT Image 交付 PNG 后）**：
   - 质检 `ffpa-art-src/ffpa-cultural-settlement-system/icons/` 下 2 张 PNG（600×600 RGBA、实心覆盖率 25%–40%、主体 alpha 255、暖黄铜一致、24 px 辨识度、无文字）；
   - 双尺寸导出 `.dds` 写入 `gfx/` 并更新日志与修正的 `icon` 引用；
   - 复跑 `python3 tools/validate_mod.py` 并记录待实机视觉验收项（外交透镜 40–50 px 显示、日志列表 24–30 px 显示、州面板修正图标清晰度）。
