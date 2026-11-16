# ClipMemory 3.0 · 共享设计令牌（design-tokens）

> **状态**：🟡 **骨架已立，具体值待 G1-7 视觉方向定稿后填入。**
>
> ⚠️ **G1-7 已定方向（2026-11-15，混合方向）但令牌值仍为空** ⇒ §2 的值列仍是 ⬜
> ⇒ **阶段 3 的生产垂直切片仍缺合法输入**（总纲 §7 G1-7 的「未定稿不得进入阶段 3」硬约束仍在生效）。
>
> ⚠️ **G1-7 已修订（2026-11-15，用户拍板）：允许「混合方向」**，不再强制二选一
> ⇒ 但「混合」必须逐项写明哪一部分取自哪个候选，且**视觉语言单一来源**、
> **信息架构单一来源** ⇒ **令牌体系仍是「一套」**（本文件 §2 的统一语义角色不变），
> 不得变成「A 的变量 + B 的变量」两份并存。
>
> **依据**：总纲 §7 `G1-7` 要求「定稿结论、淘汰理由与**共享 design-tokens 落盘**」；
> 审查报告 P1-1.3 指出三套原型「各自定义 CSS 变量，无 `design-tokens`，
> A/B 色彩令牌完全不同」。
>
> ⚠️ **本文件当前不含任何颜色/间距的具体值** —— 因为选哪套方向尚未拍板（见 §1）。
> 这里先落**角色维度**（与具体风格无关的部分），把「哪些角色必须存在」钉死，
> 定稿后只填值、不再改结构。

## 1. 为什么需要这一份

三套原型当前各自的令牌实测（2026-11-15）：

| 原型 | 令牌数 | 覆盖 | 缺口 |
|---|---|---|---|
| 第一代（已废弃） | 31 | 颜色 + 间距 + 圆角 + 字体 | 无材质层；语义色用 HSL 三元组写法 |
| A · Local Slot | 16 | 颜色 + 字体 | **无间距、无圆角** |
| B · Continuum | 18 | 颜色 + 字体 + 阴影/材质 | **无间距、无圆角** |

⇒ 三套**互不覆盖**且**命名不同**（A: `paper/ink/muted/line/signal`；
B: `label/secondary/tertiary/content/row/glass/fill/accent/brand`），
直接合并会得到一套语义重复的变量表。

⇒ **做法**：先定义**一套统一的语义角色**（下文 §2），
再把每套原型的现有变量**映射**到角色（§3），定稿后只保留被选中那套的映射结果。

## 2. 统一语义角色（结构已定，值待填）

> 命名约定：`--<类别>-<角色>[-<状态>]`
> 每个颜色角色**必须有 light / dark 两套值**（G1-6 要求深浅色并排样稿）。

### 2.1 表面与层（surface）

| 角色 | 用途 | A 现状 | B 现状 | 值 |
|---|---|---|---|---|
| `--surface-base` | 应用画布底色 | `desk` | `content` | ⬜ |
| `--surface-raised` | 面板 / 卡片 | `paper` | `content-solid` | ⬜ |
| `--surface-overlay` | 浮层 / 弹层 | `surface` | `glass` | ⬜ |
| `--surface-inset` | 内嵌区（代码块等） | `soft` | `fill` | ⬜ |
| `--surface-row` | 列表行 | — | `row` | ⬜ |
| `--surface-row-hover` | 列表行悬停 | — | `row-hover` | ⬜ |

### 2.2 文本（content）

| 角色 | 用途 | A 现状 | B 现状 | 值 |
|---|---|---|---|---|
| `--content-primary` | 主文本 | `ink` | `label` | ⬜ |
| `--content-secondary` | 次要文本 | `muted` | `secondary` | ⬜ |
| `--content-tertiary` | 三级文本 / 占位 | — | `tertiary` | ⬜ |
| `--content-on-accent` | 强调色上的文字 | `signal-ink` | — | ⬜ |

### 2.3 描边与填充（line & fill）

| 角色 | 用途 | A 现状 | B 现状 | 值 |
|---|---|---|---|---|
| `--line-border` | 常规描边 | `line` | `line` | ⬜ |
| `--line-glass` | 玻璃层描边（若采纳材质） | — | `glass-border` | ⬜ |
| `--fill-muted` | 弱填充 | `soft` | `fill` | ⬜ |

### 2.4 强调与状态（accent & state）

| 角色 | 用途 | A 现状 | B 现状 | 值 |
|---|---|---|---|---|
| `--accent-primary` | 主强调（选择/焦点） | `signal` | `accent` | ⬜ |
| `--accent-soft` | 强调的弱背景 | — | `accent-soft` | ⬜ |
| `--brand` | 品牌色 | — | `brand` | ⬜ |
| `--state-success` | 成功 | — | `green` | ⬜ |
| `--state-warning` | 警告 | — | — | ⬜ |
| `--state-danger` | 危险 | — | — | ⬜ |

### 2.5 材质（material）—— **是否保留取决于方向**

| 角色 | 用途 | A 现状 | B 现状 | 值 |
|---|---|---|---|---|
| `--material-overlay` | 浮层材质 | 无（不透明） | `glass` | ⬜ |
| `--material-overlay-strong` | 强浮层 | 无 | `glass-strong` | ⬜ |
| `--shadow-panel` | 面板投影 | 无 | `shadow` | ⬜ |
| `--shadow-overlay` | 浮层投影 | 无 | `glass-shadow` | ⬜ |

> ⚠️ 总纲 §8.2 明确「**不把玻璃效果当跨平台设计系统**」
> ⇒ 若定稿采 A 的语言，材质层应**整层删除**（不是留空值），
> 以免后续实现者以为「预留了」就去逐平台做等价物。

### 2.6 排版与度量（可直接继承第一代）

| 角色 | 值来源 | 状态 |
|---|---|---|
| `--font-sans` / `--font-mono` | 第一代 `font-sans` / `font-mono` | ✅ 已有可用值 |
| `--space-1` … `--space-8`（4/8/12/16/20/24/32/40px） | 第一代 | ✅ 已有可用值 |
| `--radius-s/m/l/xl`（8/12/18/26px） | 第一代 | ✅ 已有可用值 |

> ✅ **这是本次整理中唯一「值已经能定」的一组** ——
> 间距与圆角是**中性度量**，与视觉风格无关 ⇒ 无论选哪套方向都成立。
> ⚠️ 但**跨平台一致性**需另查：A/B 的圆角语义差异较大，
> 且 macOS 27 的连续圆角与固定 px 圆角不同源 ⇒ 定稿时按平台核对。

### 2.7 主窗口形态（G1-8 定稿后新增）

> G1-8（ID-V3-0011）定稿：主窗口**双形态**（列表 / 画廊），**手动切换**，条目容器**零预留**。
> ⇒ 令牌必须能表达「形态」这个状态维度，否则两个形态会各长一套颜色。

| 角色 | 用途 | 值 |
|---|---|---|
| `--layout-list-row` | 列表行底色（悬停态用 `--surface-row-hover`） | ⬜ |
| `--layout-list-row-selected` | 列表行选中态底色 | ⬜ |
| `--layout-card` | 画廊卡底色 | ⬜ |
| `--layout-card-selected` | 画廊卡选中态描边色（用 `--accent-primary`） | ⬜ |
| `--layout-form-toggle-active` | 「列表 / 画廊」分段控件的选中态底色 | ⬜ |
| `--layout-form-toggle-idle` | 分段控件未选中态底色 | ⬜ |
| `--layout-sidebar` | 侧栏底色 | ⬜ |
| `--layout-inspector` | 检查器底色 | ⬜ |

> ⚠️ **形态切换不是「深浅色」那种自动跟随**：用户手动选，**不设自动阈值** ⇒
> 实现上必须**记住上次的形态**（持久化），而不是每次按条目数重算。

## 3. 三套原型的变量 → 角色映射表

> 填「保留 / 合并 / 弃用」即可完成收编。定稿后把被选中那套的映射结果写进 §2 的值列。

| 原型变量 | 映射到角色 | 处理 |
|---|---|---|
| A `desk` | `--surface-base` | |
| A `paper` | `--surface-raised` | |
| A `surface` | `--surface-overlay` | |
| A `soft` | `--surface-inset` | |
| A `ink` | `--content-primary` | |
| A `muted` | `--content-secondary` | |
| A `line` | `--line-border` | |
| A `signal` | `--accent-primary` | |
| A `signal-ink` | `--content-on-accent` | |
| A `code` / `code-ink` | `--surface-inset` / `--content-on-accent` | |
| B `content` | `--surface-base` | |
| B `content-solid` | `--surface-raised` | |
| B `glass` / `glass-strong` | `--material-overlay` / `--material-overlay-strong` | |
| B `glass-border` | `--line-glass` | |
| B `row` / `row-hover` | `--surface-row` / `--surface-row-hover` | |
| B `label` / `secondary` / `tertiary` | `--content-primary` / `--content-secondary` / `--content-tertiary` | |
| B `line` | `--line-border` | |
| B `fill` | `--fill-muted` | |
| B `accent` / `accent-soft` | `--accent-primary` / `--accent-soft` | |
| B `brand` | `--brand` | |
| B `green` | `--state-success` | |
| B `shadow` / `glass-shadow` | `--shadow-panel` / `--shadow-overlay` | |

## 4. 键盘契约（**必须收敛成一套** —— G1-6 / G1-7）

> 三套原型现状实测（2026-11-15）：

| 原型 | 处理的键 | Esc 语义 |
|---|---|---|
| 第一代 | ↑ ↓ Enter Esc | 清空搜索 |
| A · Local Slot | ← → ↑ ↓ Enter Esc | 关动作面板 → 清搜索 → 关预览（三级） |
| B · Continuum | ← → Enter Esc | 关弹层 + 恢复列表与选中项 |

⚠️ 三套**互不相同** ⇒ 阶段 1 两个 UI 候选（Tauri 2 / Slint）若各按一套实现，
用户切换候选时肌肉记忆会失效 ⇒ **必须在阶段 1 之前收敛成一套**。

**待拍板的收敛点**（定稿时一起定）：

| 决策点 | 选项 |
|---|---|
| 列表导航 | 仅 ↑↓ ／ ←→+↑↓ ／ ←→ |
| Esc 层级 | 单一动作 ／ 多级递进（关面板 → 清搜索 → 清选中） |
| Enter 语义 | 选中即回贴 ／ 选中仅预览，第二次 Enter 回贴 |
| **形态切换（G1-8 新增）** | `⌘1` / `⌘2` ／ `Tab` 循环 ／ 无快捷键（只点工具栏分段控件） |

> ⚠️ 「形态切换」是 G1-8 引入的**新动作** ⇒ 键盘契约必须给它一个位置，
> 否则两个 UI 候选会各自发明一个（这正是 §4 要防的事）。

> 建议随**信息架构**走：A 的视觉语言 + B 的信息架构 ⇒
> 列表需要「行内预览 + 检查器」⇒ ←→ 与 ↑↓ 都需要（横向切换分组 / 纵向选择行），
> Esc 需要多级递进。**但这是建议，不是已定结论。**

## 5. 收编流程（G1-6 / G1-7 时执行）

1. 定稿方向 ⇒ 在 §2 各角色填入 light/dark 两套值；
2. 在 §3 逐行填「保留 / 合并 / 弃用」；
3. 把定稿后的令牌写成**一个** `design/tokens.css`（单一来源，三原型与两个 UI 候选共用）；
4. 原型改为**引用**该文件（`<link rel="stylesheet" href="../design/tokens.css">`），
   删掉各自内联的变量定义；
5. 落地一条机器守卫：任何 HTML/CSS 里出现**未在 `tokens.css` 定义**的
   `--*` 变量 ⇒ 报红（防止又各自为政）；
6. 键盘契约写进同目录 `design/interaction.md`，两个 UI 候选按它实现。
7. **主窗口版式守卫接入 CI**：`Scripts/lint-main-window-layout.py`
   （已在 `.github/workflows/design-guard.yml` 中运行；CI job `design-guard`）。
   ⇒ 本仓的 HTML/CSS 一旦出现「固定列数 / `auto-fill` / 条目容器 `min-height` /
   缺少列表·画廊两态切换 / 内联版式属性无语义类名 / JS 运行时注入样式」，CI 立即变红。
   ⚠️ 守卫对**冻结的历史候选**照常扫描并打印违规（不静默跳过），
   文件内容用 sha256 锚定 —— 改动它们会让 CI 变红，逼出一次显式的重新评估。
   ⚠️ 守卫自己也被盯着：`Scripts/lint-main-window-layout-mutation-suite.py`
   （129 项变异验证）**与守卫同跑**在 CI 里 —— 断言的是「**命中预期规则号**」（且要求**全部命中**），不只是「变红」。
   ⚠️ 其中 16 条是**实测过的真绕过口**（结束标签写法 / raw text 结束标签 / 脚本内含 raw text 标签 /
   注释语义 / `Object.assign` 等价写法）—— 详见 `docs/design/v3-main-window-form.md` §3.1c。

## 6. 相关文件

| 文件 | 作用 |
|---|---|
| `../docs/design/v3-style-a-local-slot.md` | A 方向文档（令牌章节为来源之一） |
| `../docs/design/v3-style-b-continuum.md` | B 方向文档 |
| `../docs/design/v3-compare/index.html` | 并排样稿（G1-7 输入） |
| `../docs/design/ui-lock-contract.md` | 应用锁契约（锁定态可见性，与令牌正交） |
| `../docs/design/stage0-pre-stage1-cleanup.md` | 本清单（B5 的来源与状态） |
| `../docs/design/v3-main-window-form.md` | 主窗口形态定稿（G1-8 / ID-V3-0011）：判据、实测、遗留项 |
| `../docs/design/v3-main-window-preview/index.html` | 主窗口形态样稿（自带运行时量测读数） |
