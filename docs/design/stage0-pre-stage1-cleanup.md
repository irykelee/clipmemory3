# 阶段 1 写代码前的仓库整理清单

> **来源**：2026-11-15 对本仓做的全局体检（实测，非印象）。
> 每条都带**证据位置**；状态列记录处理进度。
>
> ⚠️ **本清单的条目状态可能随时间变化** ⇒ 以本文档记录的检查日期为准，
> 复核时重跑对应命令。

## 0. 体检基线

| 项 | 值 |
|---|---|
| 检查日期 | 2026-11-15 |
| 仓库 | `irykelee/clipmemory3`（PRIVATE），`main` = `603a868` |
| 2.x 参照仓 | `irykelee/clipmemory`，`main` = `65715ba` |
| 检查范围 | 文档口径一致性 / 落地文件齐备度 / 原型标准度 / 入库内容卫生 |

## 1. 清单（9 项）

### A · 需要梳理（口径冲突）

| # | 项 | 实测证据 | 影响 | 状态 |
|---|---|---|---|---|
| A1 | **G1-7 判据与已定方向冲突**：总纲原文要求「Local Slot 与 Continuum **之间选定其一**」，而已定方向是「取 A 视觉语言 + B 信息架构」= 非二选一 | 总纲 §7 `G1-7` 行 | 按原文该门**无法通过** ⇒ 阶段 3 无合法输入 | ✅ **已修**（`c53f7e2` 后的修订）：总纲新增「G1-7 修订」行 —— 允许混合，但要求**视觉语言单一来源 + 信息架构单一来源 + 逐项构成表 + 令牌重抽**，并**保留**「未定稿不得进阶段 3」的硬约束；另新增 **G1-8**（主窗口形态）门 |
| A2 | **G0 各门状态三处不对齐**：总纲门表只有 G0-2/5/6 标了状态，G0-1/3/4 完全没有 | 总纲 §7 门表（检查前） | 总纲是唯一事实源，却在最需要标注处缺状态 | ✅ **已修**（`603a868`） |
| A3 | **`bench.json` 仍是 `visual_strategy_decision.choice = "diverge"`** | `spark-output/context/bench.json` | 视觉方向定稿后该字段应落盘为实际结论 + 淘汰理由 | ⏸ 依赖 G1-8（主窗口形态定了才能写完整结论） |
| **A4（新增）** | **主窗口在内容稀少时的形态无判据**：Local Slot 主窗口 `min-height: 700px` + **固定 3 列**接触表 + 时间尺 ⇒ 条目 1–3 条时 **66% 空白**，且属**版式空白**（拖窗口消不掉）；Continuum 主窗口 `min-height: 680px` + 单列列表 ⇒ 空白率不低但属**窗口空白**（拖小即消） | `slot.html` / `native.html` 的 CSS 实测 + 渲染实测 | 「A 视觉语言 + B 信息架构」若误实现成「整个接触表版式取 A」⇒ 新用户面对空网格 | ⏸ 待拍板（总纲已建 G1-8 门） |

### B · 需要添加（缺失的落地文件）

| # | 项 | 实测证据 | 影响 | 状态 |
|---|---|---|---|---|
| B4 | **G0-1 的 10 项冒烟没有清单文件** | 全文仅散文列举，无逐项判定标准 | 「逐项留截图/日志」这条门**无法执行** | ✅ **已修**（`docs/design/stage0-macos-smoke-checklist.md`） |
| B5 | **三套原型 CSS 变量各自为政**，无共享 `design-tokens` | 令牌实测：第一代 31 个 / A 16 个 / B 18 个；**A 与 B 都无间距与圆角令牌** | G1-7 硬要求「共享 design-tokens 落盘」；审查报告 P1-1.3 同指 | ◐ **骨架已立**（`design/design-tokens.md`：统一语义角色 + 三套变量映射表 + 键盘契约收敛点 + 收编流程）；**具体值待方向定稿** |
| B6 | **总纲 §4.1 目标目录缺 6 个**：`core/domain`、`core/storage`、`core/crypto`、`core/migration`、`apps/desktop`、`fixtures/`、`localization/` | 目录实测 | 阶段 1 才建；但 `core` 现在只有 `lib.rs`，四层未拆 | ⏸ 按阶段推进 |

### C · 需要调整（已过时的状态）

| # | 项 | 实测证据 | 影响 | 状态 |
|---|---|---|---|---|
| C7 | **两套原型不是完整 HTML 文档**：`design.html` 与 `slot.html` **无 DOCTYPE / `<html>` / `lang`**（只有 `<meta>` 片段 ⇒ quirks mode 渲染）；`native.html` 是标准文档 | 各文件头部实测 | 直接影响 G1-2 截图基线的可比性（同一 CSS 在 quirks 与 standards 下表现不同） | ⏸ 待范围确认 |

### D · 可以删减

| # | 项 | 实测证据 | 影响 | 状态 |
|---|---|---|---|---|
| D8 | **`.workbuddy/memory/2026-11-13.md` 已入库** | `git ls-files .workbuddy` | 外部工具的会话记忆，内容是「当时未入库、无 README/CI/lockfile」等**已过时**的审查快照 ⇒ 现在反而误导 | ⏸ 待范围确认 |
| D9 | **`vibe_images/` 空目录**（已 gitignore，git 不跟踪空目录）+ `spark-output/`（看板/bench 产物）是否长期留库 | 目录实测 | 看板是工具视图，与工程阶段无映射；`bench.json` 是竞品研究产物 | ⏸ 待范围确认 |

## 2. 已完成的处理（`603a868`）

| 项 | 处理 | 验证 |
|---|---|---|
| A2 | 总纲门表新增「状态」列，G0-1…G0-6 全部标注 | 三处（总纲/矩阵/README）状态**脚本判读**一致，6/6 通过 |
| B4 | 新增 `docs/design/stage0-macos-smoke-checklist.md`：10 项逐项 + PASS/FAIL/SKIPPED 三态 + 证据落盘规范 + 迁移约束登记表 | 36 条相对引用 → 0 断链 |
| B5 | 新增 `design/design-tokens.md`：统一语义角色表（6 类）+ 三套原型变量→角色映射表 + 键盘契约三套现状与待拍板决策点 + 6 步收编流程 | 角色维度基于**三套原型的实测令牌**；间距/圆角一组可直接继承第一代（中性度量，与风格无关） |

## 3. 还没做、但已明确不做的事（记录理由）

| 事 | 不做的理由 |
|---|---|
| 现在就建 `core/domain|storage|crypto|migration` | 总纲 §4.1 明写「本文件不要求一次性移动现有源码」⇒ 阶段 1 有真实用例时再拆，避免空壳目录 |
| 现在就建 `fixtures/` `localization/` `apps/desktop/` | 同上；且 `apps/` 取决于 G1-2 的 Tauri/Slint 选型结果 |
| 给原型补 DOCTYPE（C7） | 改的是历史产物的结构，影响其与第一代「已废弃」定位的关系 ⇒ 待范围确认 |
| 删 `.workbuddy`（D8） | 删已入库内容需明确授权（可恢复删除，但仍是删） |
| 现在写 design-tokens 的**具体值**（B5） | 依赖 A1 的方向结论 ⇒ 骨架（角色维度 + 映射表 + 收编流程）已立，值待定稿 |
| 现在给三套原型接上 `tokens.css` | 依赖定稿值 ⇒ 收编流程的 3–5 步待方向定稿后执行 |
| 现在收敛键盘契约 | 依赖信息架构定稿 ⇒ 已把三套现状与三个待拍板决策点写进 `design/design-tokens.md` §4 |

## 4. 复核方式

```bash
# A2：三处 G0 状态一致性（脚本判读，非目测）
python3 - <<'PY'
import re
def row(p,g):
    for l in open(p,encoding='utf-8'):
        if l.strip().startswith(f'| {g} '): return l
    return ''
def st(s):
    if '未满足' in s: return 'W'
    if '部分完成' in s: return 'P'
    if '未完成' in s: return 'N'
    return '?'
rd=open('README.md',encoding='utf-8').read()
for g in ['G0-1','G0-2','G0-3','G0-4','G0-5','G0-6']:
    p=st(row('docs/design/v3.0-reset-plan.md',g)); m=st(row('docs/design/stage0-support-matrix.md',g))
    print(g, p, m, 'README' if g in rd else '-', 'OK' if p==m and p!='?' else 'MISMATCH')
PY

# B4：断链
python3 - <<'PY'
import os,re,glob
bad=[]
for md in glob.glob('**/*.md',recursive=True):
    if '/target/' in md: continue
    d=os.path.dirname(md)
    for m in re.finditer(r'\[[^\]]*\]\(([^)]+)\)', open(md,encoding='utf-8').read()):
        l=m.group(1).split('#')[0]
        if l and not l.startswith(('http','mailto:','#')) and not os.path.exists(os.path.normpath(os.path.join(d,l))):
            bad.append(f"{md} -> {l}")
print("broken links:", bad or "none")
PY

# C7 / D8：原型头部与入库内容
head -1 docs/design/clipmemory-v3-slot.html
git ls-files .workbuddy spark-output
```
