# ClipMemory 3.0 · 共享设计令牌（design-tokens）

> **状态**：🟢 **G1-7 已定稿（2026-11-16）** —— 方向已拍板、令牌值已落盘、可复现实测。
>
> **单一来源**：
> - 令牌**值** ⇒ [`design/tokens.css`](tokens.css)（唯一文件，两个 UI 候选与样稿共用）
> - 键盘 / 交互契约 ⇒ [`design/interaction.md`](interaction.md)
> - 本文件 ⇒ **角色定义 + 取值出处 + 映射判定 + 定稿结论 + 遗留项**（值不在这里手写副本）
>
> **方向（用户 2026-11-15 拍板，混合方向）**：
> **视觉语言单一来源 = A · Local Slot**，**信息架构单一来源 = B · Continuum**。
> 「混合」逐项写明取自谁（见 §7.1），**不得变成「A 的变量 + B 的变量」两份并存**。
>
> **依据**：总纲 §7 `G1-7` 要求「定稿结论、淘汰理由与共享 design-tokens 落盘」；
> 审查报告 P1-1.3 指出三套原型「各自定义 CSS 变量，无 design-tokens，A/B 色彩令牌完全不同」。

## 1. 为什么需要这一份

三套原型的令牌实测（2026-11-15 / 2026-11-16 复核）：

| 原型 | 文件 | 令牌数 | 覆盖 | 缺口 |
|---|---|---|---|---|
| 第一代（已废弃） | `clipmemory-v3-design.html` | 31 | 颜色 + 间距 + 圆角 + 字体 | 材质层只有 `--shadow` 一个令牌（另有 `backdrop-filter` 模糊，但无 glass 变量）；语义色用 HSL 三元组写法 |
| A · Local Slot | `clipmemory-v3-slot.html` | 16 | 颜色 + 字体（原型另有 2 处大面积悬浮阴影，**3.0 不继承**，见 §2.5） | **无间距、无圆角** |
| B · Continuum | `clipmemory-v3-native.html` | 18 | 颜色 + 字体 + 阴影/材质 | **无间距、无圆角** |

⇒ 三套**互不覆盖**且**命名不同**（A: `paper/ink/muted/line/signal`；
B: `label/secondary/tertiary/content/row/glass/fill/accent/brand`），
直接合并会得到一套语义重复的变量表。

⇒ **做法**：先定义**一套统一的语义角色**（下文 §2），
再把每套原型的现有变量**映射**到角色（§3），定稿后只保留被选中那套的映射结果。

> ⚠️ **§3 的映射表与 §2 的角色表曾有一处已查实的错误**（`A signal-ink` 原被映射为
> `--content-on-accent`「强调底色上的文字」）—— 实测证明它实际是**强调色文字**
> （链接域名 / 徽标），而强调底色上的文字在样稿里是硬编码的 `#fff`。
> 本次已更正，详见 §2.2 注与 §3。

---

## 2. 统一语义角色（**结构与值均已定稿**）

> 命名约定：`--<类别>-<角色>[-<状态>]`
> 每个颜色角色**必须有 light / dark 两套值**（G1-6 要求深浅色并排样稿）。
>
> ⚠️ **值列只在本文件出现一次作为「人读记录」**；**机器事实来源是 [`tokens.css`](tokens.css)**。
> 两者若不一致，以 `tokens.css` 为准，且 `python3 Scripts/measure-token-contrast.py` 会报红。

### 2.1 表面与层（surface）

| 角色 | 用途 | 取值来源 | light | dark |
|---|---|---|---|---|
| `--surface-base` | 应用画布底色 —— **画布外框，设计规则不放内容** | A `desk` | `#dde2dd` | `#111512` |
| `--surface-raised` | 面板 / 卡片 / 侧栏 / 检查器 | A `paper` | `#f4f6f2` | `#1b201c` |
| `--surface-overlay` | 内容表面 / 浮层 | A `surface` | `#fafbf8` | `#222823` |
| `--surface-inset` | 内嵌区 / 弱填充 / 行悬停底 | A `soft` | `#e8ece7` | `#2b332c` |
| `--surface-code` | 代码块表面（**两主题都是深面**） | A `code` | `#202522` | `#121612` |
| `--surface-row` | 列表行常态 —— **无独立底色**（透明） | G1-8 样稿实测 | `transparent` | `transparent` |
| `--surface-row-hover` | 列表行悬停 | A `soft` | `#e8ece7` | `#2b332c` |
| `--surface-row-selected` | 列表行选中（+ `inset 2px var(--accent-primary)` 定位条） | G1-8 样稿实测 | `#e8ece7` | `#2b332c` |
| `--surface-card` | 画廊卡底色 | G1-8 样稿实测 | `#f4f6f2` | `#1b201c` |

### 2.2 文本（content）

| 角色 | 用途 | 取值来源 | light | dark |
|---|---|---|---|---|
| `--content-primary` | 主文本 | A `ink` | `#1c211e` | `#eef2eb` |
| `--content-secondary` | 次要文本 | A `muted` | `#667069` | `#a0aaa1` |
| `--content-accent` | **强调色文字**（链接域名 / 徽标） | A `signal-ink` | `#b93d1d` | `#ff8a69` |
| `--content-on-accent` | 强调底色上的文字 | A 已有的两个墨（见下注） | `#1c211e` | `#121612` |
| `--content-on-ink` | 墨底上的文字（主动作按钮） | A `paper` | `#f4f6f2` | `#1b201c` |
| `--content-on-code` | 代码块文字 | A `code-ink` | `#d7e0d6` | `#d7e0d6` |

> ⚠️ **已查实并更正的映射错误**（原 §3 写 `A signal-ink → --content-on-accent`）：
>
> 1. `signal-ink` 在 G1-8 样稿里的实际用法是**强调色文字** ——
>    `.card-body .link-domain { color: var(--signal-ink); }` ⇒ 它映射到 `--content-accent`。
> 2. 强调底色上的文字在样稿里是**硬编码 `#fff`** ——
>    `.segmented button.active { background: var(--signal); color: #fff; }` 与
>    `.paste-btn:hover { background: var(--signal); color: #fff; }`。
> 3. **`#fff` 不达 WCAG AA**：实测对比度 light `3.47:1` / dark `2.61:1`（阈值 4.5）。
> 4. ⇒ 令牌改用 A 已有的两个墨（light = `--content-primary` 的 `#1c211e`，
>    dark = `--surface-code` 的 `#121612`），实测 **4.71:1 / 7.01:1，达标**。
> 5. ⇒ **冻结样稿不追改**（它是历史快照，见 §7.3）；新实现一律用令牌。
> 6. ⇒ **用户 2026-11-16 确认：保持墨字**（选项二选一：墨字 4.71/7.01 达标 vs 白字 3.47/2.61 不达标）
>    ⇒ 该项不再是待决项，登记为 **LEG-1（已关闭）**。

### 2.3 描边与填充（line & fill）

| 角色 | 用途 | 取值来源 | light | dark |
|---|---|---|---|---|
| `--line-border` | 常规结构描边 | A `line` | `#c9d0c9` | `#3b453d` |
| `--line-accent` | 强调描边（选中卡边框 / 行定位条） | A `signal` | `#e85d36` | `#ff7852` |
| `--fill-muted` | 弱填充 | A `soft` | `#e8ece7` | `#2b332c` |

### 2.4 强调与状态（accent & state）

| 角色 | 用途 | 取值来源 | light | dark |
|---|---|---|---|---|
| `--accent-primary` | 主强调（选择 / 焦点 / 关键动作） | A `signal` | `#e85d36` | `#ff7852` |
| `--state-success` | 成功 —— **填充 / 图形语义**（见下注） | 平台原生语义色 | `#34c759` | `#30d158` |
| `--state-warning` | 警告 —— 同上 | 平台原生语义色 | `#ff8d28` | `#ff9230` |
| `--state-danger` | 危险 —— 同上 | 平台原生语义色 | `#ff383c` | `#ff4245` |

> ⚠️ **状态色是 G1-7 新增角色，不来自 A 也不来自 B** ——
> 实测：A 的色彩表 9 行（Desk/Paper/Surface/Ink/Muted/Line/Soft/Signal/Code）、
> B 的色彩表 8 行（Label/Content/Row/Glass/Fill/Accent/Brand/Green），**两套都没有状态色**。
>
> ⇒ 这不是 A 的缺口，而是**两套方向共同的边界** ⇒ 按总纲 §8.2「一套令牌，三种平台行为」，
> 状态色由**平台原生语义色**承担：
> - 本文件落的是 **macOS 原生语义色的 sRGB 等价值（实测）**：
>   `systemGreen` `#34c759`/`#30d158`、`systemOrange` `#ff8d28`/`#ff9230`、`systemRed` `#ff383c`/`#ff4245`。
> - **平台实现层必须优先用原生语义色**（macOS: `NSColor.systemGreen` / `systemOrange` / `systemRed`
>   —— 它们自带深浅色与「增强对比度」适配）。
> - **用法约束**：状态色是**填充 / 图形**语义（色块、指示条、图标底），
>   **不得**用作浅色纸面上的小字 —— 实测在浅底上仅 2.04–3.44:1（见 LEG-2）。
>   状态**文字**用 `--content-primary` / `--content-secondary` 配合状态图标。

### 2.5 材质（material）—— 🗑 **整层删除**

> 原 §2.5 的 `--material-overlay` / `--material-overlay-strong` / `--shadow-panel` /
> `--shadow-overlay` **与原 §2.3 的 `--line-glass`** —— 共 5 个角色 **全部删除**，**不是留空值**。

**删除依据**（两条独立依据，均为原文）：
1. **A 方向文档 §5.3**：细结构线、小圆角、**无渐变、无装饰性玻璃、无大面积悬浮阴影**。
2. **总纲 §8.2**：**不把玻璃效果当跨平台设计系统**。

⇒ 留空会让后续实现者以为「预留了」就去逐平台做等价物（玻璃在 Windows/Linux 的实现成本与降级路径完全不同）
⇒ **删除比留空诚实**。

> ⚠️ **规范 vs 原型的区别（不要把规范性主张当成事实）**：
> A **方向文档** §5.3 写的是「无大面积悬浮阴影」，但 A **原型**里 `.recall-panel` 与 `.action-menu`
> **各有一处 `box-shadow` 大面积阴影** ⇒ **方向文档与自己的原型本就不一致**。
> ⇒ **3.0 的决定是采用平面语言**（A 方向文档 §5.3 的规范性主张），
> **不是**「A 的视觉语言本来就是平面的」—— **A 原型的这 2 处阴影 3.0 不继承**。
> 3.0 的深度线索只有：1px 描边 + 2px `inset` 定位条。

### 2.6 排版与度量（中性，已定稿）

> ⚠️ **本组跨主题不变**（深色块有意不重定义）⇒ 表格形态是「角色 + 单值」，
> 由 `Scripts/measure-token-contrast.py` 的文档同步检查**逐条**比对 `tokens.css` 的 `:root`。

| 角色 | 取值来源 | 值 |
|---|---|---|
| `--font-sans` | A `body` | `-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif` |
| `--font-display` | A `display`（随角色改名：A 原型写 `var(--body)`，此处改为 `var(--font-sans)`） | `"Aptos Display", "Arial Narrow", "Helvetica Neue", var(--font-sans)` |
| `--font-mono` | A `mono` | `"SFMono-Regular", Consolas, "Liberation Mono", monospace` |
| `--space-1` | 第一代基准组（经 G1-8 定稿样稿归一，见下方注） | `4px` |
| `--space-2` | 同上 | `8px` |
| `--space-3` | 同上 | `12px` |
| `--space-4` | 同上 | `16px` |
| `--space-5` | 同上 | `20px` |
| `--space-6` | 同上 | `24px` |
| `--space-7` | 同上（**由第一代 `--space-8` 重编号**） | `32px` |
| `--space-8` | 同上（**由第一代 `--space-10` 重编号**） | `40px` |
| `--radius-s` | 第一代**基准组**（方向 b / c 另有 6/10/14/20 与 10/14/20/28 两组，**未采纳**） | `8px` |
| `--radius-m` | 同上 | `12px` |
| `--radius-l` | 同上 | `18px` |
| `--radius-xl` | 同上 | `26px` |

> ⚠️ **出处的事实澄清（独立核验发现并已更正）**：
> 1. **A 原型没有间距 / 圆角令牌**（它的 16 个变量里无 `--space-*` / `--radius-*`）
>    ⇒ 不得写「A 样稿同值」。
> 2. **第一代没有 `--space-7`**：它只有 `--space-1..6` + `--space-8`(32px) + `--space-10`(40px)
>    ⇒ 本表的 `--space-7` / `--space-8` 是**重编号**而来（32px / 40px 数值不变）。
> 3. **第一代圆角有 3 组**（基准 8/12/18/26、方向 b 6/10/14/20、方向 c 10/14/20/28）⇒ 本表取**基准组**。
> 4. **字面来源是 G1-8 定稿样稿** `docs/design/v3-main-window-preview/index.html`（`:root` 块）：
>    它的 `--space-1..8` 与 `--radius-s..xl` 与本表**逐字相同**，并已被 G1-8 定稿采用。
>
> ⇒ 继承链是：**第一代 → G1-8 定稿样稿 → 本表**，**不是新设计**。
>
> ✅ 间距与圆角是**中性度量**，与视觉风格无关 ⇒ 两套候选一致。
> ⚠️ **跨平台一致性仍需另查**：macOS 27 的连续圆角与固定 px 圆角不同源 ⇒ 阶段 1 按平台核对。

### 2.7 主窗口形态（G1-8 / ID-V3-0011）

> G1-8 定稿：主窗口**双形态**（列表 / 画廊），**手动切换**，条目容器**零预留**。
> ⇒ 令牌必须能表达「形态」这个状态维度，否则两个形态会各长一套颜色。

| 角色 | 用途 | 取值来源 | light | dark |
|---|---|---|---|---|
| `--layout-sidebar` | 侧栏底色 | A `paper` | `#f4f6f2` | `#1b201c` |
| `--layout-inspector` | 检查器底色 | A `paper` | `#f4f6f2` | `#1b201c` |
| `--layout-form-toggle-active` | 「列表 / 画廊」分段控件**选中态底色** | A `signal` | `#e85d36` | `#ff7852` |
| `--layout-form-toggle-idle` | 分段控件**未选中态底色** | A `surface` | `#fafbf8` | `#222823` |

> ✅ **形态不另起一套颜色**：列表行复用 §2.1 的 `--surface-row*`，画廊卡复用 `--surface-card`，
> 分段控件的选中/未选中态复用 `--accent-primary` / `--surface-overlay` 的值
> ⇒ 形态只切换**引用哪个角色**，不新增调色板。

> ⚠️ **形态切换不是「深浅色」那种自动跟随**：用户手动选，**不设自动阈值** ⇒
> 实现上必须**记住上次的形态**（持久化），而不是每次按条目数重算。

---

## 3. 三套原型的变量 → 角色映射表（**已逐行判定**）

> 「处理」列取值：**保留**（值被采纳）/ **合并**（一个原型变量供给多个角色，值相同）/ **弃用**（不采纳）。
> **覆盖范围**：三份原型 HTML 里出现的**每一个** `--*` 变量都在下面出现（含色板演示脚手架变量的弃用说明）——
> 独立核验已逐份抽变量集合与本表对照，确认无遗漏、无幻觉角色。

### 3.1 A · Local Slot（**视觉语言的唯一来源**）

| 原型变量 | 映射到角色 | 处理 |
|---|---|---|
| A `desk` | `--surface-base` | 保留 |
| A `paper` | `--surface-raised` | 保留 |
| A `surface` | `--surface-overlay` | 保留 |
| A `soft` | `--surface-inset` / `--surface-row-hover` / `--surface-row-selected` / `--fill-muted` | **合并**（4 个角色同值） |
| A `ink` | `--content-primary` | 保留 |
| A `muted` | `--content-secondary` | 保留 |
| A `line` | `--line-border` | 保留 |
| A `signal` | `--accent-primary` / `--line-accent` / `--layout-form-toggle-active` | **合并**（3 个角色同值） |
| A `signal-ink` | `--content-accent` | 保留（**角色已更正** —— 原映射到 `--content-on-accent` 是错的，见 §2.2 注） |
| A `code` | `--surface-code` | 保留（**角色已更正** —— 原映射到 `--surface-inset` 会与 `soft` 冲突；代码块是**深面**） |
| A `code-ink` | `--content-on-code` | 保留（**角色已更正** —— 原映射到 `--content-on-accent` 同样冲突） |
| A `body` / `display` / `mono` | `--font-sans` / `--font-display` / `--font-mono` | 保留 |
| A `chip` / `swatch` | —— | **弃用**（**色板演示脚手架**：`.token-chip` / `.tile-color` 的背景色，不是设计令牌） |

### 3.2 B · Continuum（**只贡献信息架构，不贡献颜色**）

| 原型变量 | 映射到角色 | 处理 |
|---|---|---|
| B `content` / `content-solid` / `label` / `secondary` / `tertiary` / `row` / `row-hover` / `fill` | —— | **弃用**（B 的表面与文本体系属于系统蓝语言，与 A 的纸面/墨线互斥） |
| B `line` | —— | **弃用**（B 的结构线属于系统蓝材质体系；与 A 的 `--line` **同名不同义**） |
| B `glass` / `glass-strong` / `glass-border` / `shadow` / `glass-shadow` | —— | **弃用**（材质层整层删除，§2.5） |
| B `accent` / `accent-soft` / `brand` / `green` | —— | **弃用**（B 的系统蓝 + 品牌暖色不属于 A 的视觉语言；状态色改由平台原生语义色承担，§2.4） |

> ✅ B 的**信息架构**（侧栏 + 主区 + 检查器 + 列表/画廊）**被采纳**，
> 由 G1-8 的主窗口形态定稿承载（[`v3-main-window-form.md`](../docs/design/v3-main-window-form.md)）。
> ⇒ **「弃用 B 的颜色」不等于「弃用 B」**。

### 3.3 第一代（**整体停止维护，仅继承中性度量**）

| 原型变量 | 映射到角色 | 处理 |
|---|---|---|
| 第一代 `space-*` / `radius-*` | `--space-1..8` / `--radius-s..xl` | **保留**（中性度量；第一代**基准组**经 G1-8 定稿样稿归一后重编号，出处澄清见 §2.6 注） |
| 第一代 `canvas` / `panel` / `panel-raised` / `hover` / `selected` / `subtle` / `muted` / `text` / `border` / `accent` / `accent-soft` / `accent-strong` / `shadow` | —— | **弃用**（第一代整体停止维护；其 HSL 三元组体系与 A 的十六进制体系不合并） |
| 第一代 `success` / `danger` / `secondary` | —— | **弃用**（状态色改由平台原生语义色承担，§2.4） |
| 第一代 `font-sans` / `font-mono` | —— | **弃用**（第一代 `--font-sans` 比 A 的 `--body` 多 `"SF Pro Text"`；3.0 采用 A 的版本，见 §2.6） |
| 第一代 `swatch` | —— | **弃用**（**色板演示脚手架**，不是设计令牌） |

---

## 4. 键盘契约（**已收敛成一套** —— G1-6 / G1-7）

> 📄 **完整契约见 [`design/interaction.md`](interaction.md)**（两个 UI 候选按它实现）。
> 本节只给结论与推导要点。

三套原型现状实测（逐行读三份 HTML 的 `keydown` 处理函数，2026-11-16）：

| 原型 | 处理的键 | Esc 语义 |
|---|---|---|
| 第一代 | `↑` `↓` `Enter` `Esc` | 清空搜索 |
| A · Local Slot | `←` `→` `↑` `↓` `Enter` `Esc` `Space` `⌘K` | 关动作面板 → 清搜索 → 关预览（三级） |
| B · Continuum | `←` `→` `Enter` `Esc` `Space` `⌘K` | 关弹层 + 恢复列表与选中项 |

**收敛结果**：

| 决策点 | 定稿 | 推导 |
|---|---|---|
| 列表导航 | **按区域分工，同一区域内不重叠**：QuickBar `←`/`→`（`↑`/`↓` 等效）；主窗口列表 `↑`/`↓`；主窗口 `←`/`→` = **在侧栏/主区/检查器之间移动焦点** | B 的 IA 是纵向分组列表 + 横向三区域；原 §4「←→ 与 ↑↓ 都用在同一列表」的写法把 **QuickBar 的横向条**与**主窗口的纵向列表**混为一谈，其「横向切换分组」的理由出自已被 G1-8 淘汰的 A 横向接触表版式 |
| Esc 层级 | **多级递进（5 级）**：关动作面板 → 关预览 → 清搜索 → 恢复列表与选中项 → 取消选中 | A 的三级 + B 的「恢复列表与选中项」（B 方向文档称其为**核心路径**）；**顺序修正**：IA 归 B ⇒ 预览是浮层 ⇒ 浮层先关；**第 5 级「取消选中」为本轮新增**（三套原型均无） |
| Enter 语义 | **选中即回贴**（即使搜索框仍聚焦也回贴） | ⚠️ **三套实测完全一致** ⇒ 原表把它列为待拍板是**伪分歧**，自动收敛 |
| **形态切换（G1-8 新增）** | `⌘1` / `⌘2` = 列表 / 画廊 | 形态是持久状态 ⇒ 快捷键切的是状态；不用 `Tab` 循环（会破坏焦点预期） |

---

## 5. 收编流程（G1-6 / G1-7 时执行）—— 状态

| # | 步骤 | 状态 |
|---|---|---|
| 1 | 定稿方向 ⇒ 在 §2 各角色填入 light/dark 两套值 | ✅ **已完成**（§2 值列全满） |
| 2 | 在 §3 逐行填「保留 / 合并 / 弃用」 | ✅ **已完成**（§3） |
| 3 | 把定稿后的令牌写成**一个** `design/tokens.css` | ✅ **已完成**（[`tokens.css`](tokens.css)） |
| 4 | 原型改为**引用**该文件，删掉各自内联的变量定义 | ⛔ **不执行** —— 三份原型是**冻结的历史候选快照**（sha256 锚定在 `Scripts/frozen-design-candidates.json`）⇒ 改写等于篡改历史快照。见 §7.3 |
| 5 | 守卫：任何 HTML/CSS 里出现**未在 `tokens.css` 定义**的 `--*` 变量 ⇒ 报红 | ⏭ **降级为约定** —— 3.0 尚无自有 HTML/CSS 代码（UI 在 Rust 侧）⇒ 守卫现在没有可扫描对象；且历史候选必然误报。**触发条件**：阶段 1 第一个 UI 候选落地时，**必须**同时 ① 接入 `tokens.css` ② 落地这条守卫。见 §7.4 LEG-6 |
| 6 | 键盘契约写进 `design/interaction.md`，两个 UI 候选按它实现 | ✅ **已完成**（[`interaction.md`](interaction.md)） |
| 7 | 主窗口版式守卫接入 CI | ✅ 已在 `.github/workflows/design-guard.yml`（workflow `design-guard`，**job id `main-window-layout`**）；**G1-8 后已冻结**，见 [`v3-main-window-form.md`](../docs/design/v3-main-window-form.md) §6 |
| 8 | **令牌可访问性守卫**：`Scripts/measure-token-contrast.py` | ✅ **新增**（2026-11-16）—— 从 `tokens.css` 解析取值，按 WCAG 2.2 实测 46 个配对；**新增不达标即 exit 1**；已登记遗留项走白名单（令牌被改好 ⇒ 白名单失效 ⇒ 也报红）；**并校验 `design-tokens.md` §2 的值列 ↔ `tokens.css` 同步**（颜色角色 light/dark 两值 + 跨主题不变的字体/度量单值，**逐条**比对）。CI job `token-contrast` |

---

## 6. 相关文件

| 文件 | 作用 |
|---|---|
| [`tokens.css`](tokens.css) | **令牌值的单一来源**（light + dark） |
| [`interaction.md`](interaction.md) | **键盘 / 交互契约**（两个 UI 候选共用） |
| [`../Scripts/measure-token-contrast.py`](../Scripts/measure-token-contrast.py) | 令牌可访问性实测守卫（从 `tokens.css` 解析） |
| [`../docs/design/v3-style-a-local-slot.md`](../docs/design/v3-style-a-local-slot.md) | A 方向文档（**视觉语言来源**，§5 色彩令牌表） |
| [`../docs/design/v3-style-b-continuum.md`](../docs/design/v3-style-b-continuum.md) | B 方向文档（**信息架构来源**，§3 界面结构） |
| [`../docs/design/clipmemory-v3-slot.html`](../docs/design/clipmemory-v3-slot.html) | A 原型（**冻结历史候选**，令牌实测来源） |
| [`../docs/design/clipmemory-v3-native.html`](../docs/design/clipmemory-v3-native.html) | B 原型（**冻结历史候选**，信息架构来源） |
| [`../docs/design/clipmemory-v3-design.html`](../docs/design/clipmemory-v3-design.html) | 第一代原型（**冻结历史候选**，仅中性度量被继承） |
| [`../docs/design/v3-compare/index.html`](../docs/design/v3-compare/index.html) | 并排样稿（G1-7 输入） |
| [`../docs/design/ui-lock-contract.md`](../docs/design/ui-lock-contract.md) | 应用锁契约（锁定态可见性，与令牌正交） |
| [`../docs/design/v3-main-window-form.md`](../docs/design/v3-main-window-form.md) | 主窗口形态定稿（G1-8 / ID-V3-0011）：判据、实测、遗留项 |
| [`../docs/design/v3-main-window-preview/index.html`](../docs/design/v3-main-window-preview/index.html) | 主窗口形态样稿（§2.7 形态角色的实测来源；**不含键盘处理**） |

---

## 7. 定稿结论（G1-7 落盘）

### 7.1 构成表 —— 每一部分取自谁

| 维度 | 单一来源 | 具体内容 | 判定依据 |
|---|---|---|---|
| **视觉语言 · 颜色** | **A · Local Slot** | 11 个颜色变量 | 用户 2026-11-15 拍板；A 方向文档 §5.1（色彩表 9 行） |
| **视觉语言 · 字体** | **A · Local Slot** | 三档字体（`--font-sans` / `--font-display` / `--font-mono`） | A 方向文档 §5.2（正文 / 展示 / 等宽三档） |
| **信息架构**（入口与区域划分） | **B · Continuum** | 侧栏 + 主区 + 检查器 + 列表/画廊 | 用户 2026-11-15 拍板；B 方向文档 §3.2；G1-8 已用 B 的 IA 定稿主窗口形态 |
| **间距 / 圆角** | 第一代**基准组**（经 G1-8 定稿样稿归一） | `--space-1..8` / `--radius-s..xl` | 中性度量，与视觉风格无关；继承链 **第一代 → G1-8 定稿样稿 → 本表**，不是新设计（出处澄清见 §2.6 注） |
| **状态色** | **平台原生语义色**（不是 A 也不是 B） | macOS systemGreen / systemOrange / systemRed 实测值 | A、B **均未定义**状态色；总纲 §8.2「一套令牌，三种平台行为」 |
| **材质层** | **不存在** | —— | **3.0 决定采用平面语言**：A 方向文档 §5.3「无装饰性玻璃、无大面积悬浮阴影」（规范性主张；A 原型本身有 2 处大面积阴影，**不继承**）+ 总纲 §8.2「不把玻璃效果当跨平台设计系统」 |
| **动效 / 焦点环 / 减少动态效果** | **尚未落盘** | —— | 总纲 §8.2 要求共享「动效时长和减少动态效果规则」+「焦点环」，但 A / B / 第一代**都没有**相应令牌 ⇒ 登记为 **LEG-7**，阶段 1 补 |

### 7.2 淘汰理由

1. **B 的颜色体系全部淘汰**（保留 B 的信息架构）
   B 的视觉语言是「系统蓝 + Liquid Glass + 以 macOS 27 为参照」，
   与 A 的「纸面 + 墨线 + 信号橙 + 跨平台中性」**互斥**。
   总纲 §8.2 明确「不把玻璃效果当跨平台设计系统」
   ⇒ 玻璃 / 材质层**整层删除**（§2.5），B 的系统蓝与品牌暖色一并弃用。
   **弃用 B 的颜色 ≠ 弃用 B**：B 的区域划分被 G1-8 定稿采纳。

2. **第一代整体停止维护**（仅继承中性度量）
   它的三个方向（`data-direction="a"/"b"/"c"`）、HSL 三元组写法、
   固定多列接触表版式均已被 G1-8 判淘汰。
   仅间距 / 圆角被继承 —— 且这些数值经**第一代基准组 → G1-8 定稿样稿 → 本表**这条链继承
   （`space-7`/`space-8` 由第一代 `space-8`/`space-10` 重编号），**不是新设计**。
   其 `success` / `danger` 未被采纳（状态色改由平台原生语义色承担）。

3. **材质层删除而不是留空**
   留空 ⇒ 实现者以为「预留了」就去逐平台做等价物，而玻璃在 Windows/Linux 的
   实现成本与降级路径与 macOS 完全不同 ⇒ **删除比留空诚实**。

### 7.3 被弃用部分不再维护声明

> **三份原型 HTML = 历史候选快照，内容不再修改。**
> 它们的 sha256 锚定在 [`../Scripts/frozen-design-candidates.json`](../Scripts/frozen-design-candidates.json)
> ⇒ 改动它们会让主窗口版式守卫报红（逼出一次显式的重新评估）。
>
> **明确包含**：**不改写成引用 `tokens.css`**（§5 第 4 步因此不执行）。
> 原型是**历史证据**，不是活的设计源 —— 把它们改成引用新令牌会**销毁它们作为历史候选的证据价值**，
> 也会让「G1-8 判定了它们哪些版式」这条结论失去可核对的对象。
>
> ⇒ 3.0 的**唯一活的设计源**是本文件 + [`tokens.css`](tokens.css) + [`interaction.md`](interaction.md)。
> ⇒ 后续若需要修改令牌，**改 `tokens.css`**，并同步本文件的 §2 值列记录。

### 7.4 遗留项登记

| ID | 项 | 实测 | 处理 |
|---|---|---|---|
| **LEG-1** | ✅ **已关闭**（用户 2026-11-16 确认）：`--content-on-accent` 与冻结样稿不一致（样稿硬编码 `#fff`） | 令牌 `#1c211e`/`#121612` ⇒ **4.71 / 7.01 达标**；样稿 `#fff` ⇒ **3.47 / 2.61 不达标** | **用户拍板：保持墨字**；冻结样稿**不追改**（历史快照）；新实现一律用令牌 |
| **LEG-2** | **`success` / `warning`** 在**浅色**纸面上作图形不足 3:1 | success `2.04`（raised）/`2.14`（overlay）、warning `2.12`/`2.22` —— **不达标**；**`danger` `3.28`/`3.44` ⇒ 达标**；dark 三者全部 ≥ `4.38` 达标 | success / warning 一律用「色块 + 文字/图标」承载，**不得裸用色点**；阶段 1 必须复核 |
| **LEG-3** | `--content-secondary` on `--surface-inset` | light `4.30`（阈值 4.5）—— 行悬停时次要文本掉出 AA | 轻微；阶段 1 决定是否为悬停态单独加深次要文本 |
| **LEG-4** | `--accent-primary` **与 `--line-accent`** on `--surface-inset` | light 两者同为 `2.91`（阈值 3.0）—— 选中行 2px 定位条 | 轻微；阶段 1 决定定位条是否加粗或改用其他色 |
| **LEG-5** | 控件级快捷键（检查器开关 / 搜索聚焦）未定义 | 三套原型均无 | 阶段 1 定并**写回** `interaction.md`；在此之前两个候选**不得各自发明** |
| **LEG-6** | 「未定义 `--*` 变量报红」守卫未落地 | 3.0 尚无自有 HTML/CSS 可扫；历史候选必然误报 | 阶段 1 第一个 UI 候选落地时**必须**与 `tokens.css` 接入**同时**落地 |
| **LEG-7** | **动效时长 / 焦点环 / 减少动态效果**未落盘 | 总纲 §8.2 明确要求共享这三项，但 A / B / 第一代**都没有**对应令牌，`tokens.css` 里也没有 | 阶段 1 补齐并写回本文件；在此之前两个 UI 候选**不得各自发明时长与缓动** |

> 🔒 **遗留项与守卫的对应关系**（`Scripts/measure-token-contrast.py` 的 `KNOWN_FAILURES`）：
> `LEG-2` × 4（success / warning × raised / overlay）+ `LEG-3` × 1 + `LEG-4` × 2 = **7 条已登记配对**。
> **白名单只登记「按图形口径仍不达标」的配对** ⇒ `danger` 达标 ⇒ 不在白名单内。
> 令牌被改好 ⇒ 白名单条目失效 ⇒ 守卫会报红，逼出一次显式的「已修复」更新。

### 7.5 可复现命令

```bash
# 令牌可访问性实测（46 配对；0 新失败；7 项已登记遗留项命中）
python3 Scripts/measure-token-contrast.py

# 人类可读的 Markdown 表（贴文档用）
python3 Scripts/measure-token-contrast.py --markdown

# 主窗口版式守卫（G1-8，已冻结）
python3 Scripts/lint-main-window-layout.py
python3 Scripts/lint-main-window-layout-mutation-suite.py
```
