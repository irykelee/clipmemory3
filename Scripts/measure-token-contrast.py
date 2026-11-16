#!/usr/bin/env python3
"""G1-7 共享令牌的 WCAG 2.2 对比度实测。

设计要点（防止「看起来验证过了」）：
  1. 取值**从 design/tokens.css 解析**（单一来源）—— 不在本脚本里手写颜色常量，
     改令牌必须改 tokens.css，脚本跟着变；手写副本必然腐烂。
  2. 配对关系按「承载表面规则」显式声明 —— 哪类前景允许落在哪类表面上，
     是一份设计规则，不是「把所有组合都测一遍再祈祷」。
  3. 已登记的遗留项走白名单（KNOWN_FAILURES，带遗留项 ID）——
     **新增**不达标会 exit 1 ⇒ 脚本有牙齿；白名单失效（令牌被改好）也会报红。
  4. light / dark 两套必须定义**同一组角色**（少一个就报红）——
     否则深色模式会静默继承浅色值。

用法：
    python3 Scripts/measure-token-contrast.py            # 人读表格 + 退出码
    python3 Scripts/measure-token-contrast.py --markdown  # 输出 Markdown 表（贴文档用）
"""
from __future__ import annotations

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKENS = os.path.join(ROOT, "design", "tokens.css")
TOKENS_DOC = os.path.join(ROOT, "design", "design-tokens.md")

THRESHOLD = {"text": 4.5, "graphic": 3.0}

# ── 承载表面规则（design-tokens.md §2 的配套约定）────────────────────────────
#   · 内容（正文 / 次要文本 / 强调文字）只落在「内容表面」上。
#   · --surface-base 是画布外框（设计台），设计规则不放内容 ⇒ 不参与文本配对。
#   · --surface-code 是**深面**（代码块），文字一律用 --content-on-code
#     ⇒ 浅色的 --content-primary 落在它上面是无效配对，不测。
CONTENT_SURFACES = ["surface_raised", "surface_overlay", "surface_inset"]

CHECKS: list[tuple[str, str, str]] = []
for s in CONTENT_SURFACES:
    CHECKS.append(("content_primary", s, "text"))
for s in CONTENT_SURFACES:
    CHECKS.append(("content_secondary", s, "text"))
for s in ("surface_raised", "surface_overlay"):
    CHECKS.append(("content_accent", s, "text"))
CHECKS.append(("content_on_accent", "accent_primary", "text"))
CHECKS.append(("content_on_ink", "content_primary", "text"))
CHECKS.append(("content_on_code", "surface_code", "text"))
for s in ("surface_raised", "surface_overlay", "surface_inset"):
    CHECKS.append(("accent_primary", s, "graphic"))
    CHECKS.append(("line_accent", s, "graphic"))
for s in ("surface_raised", "surface_overlay"):
    for st in ("state_success", "state_warning", "state_danger"):
        CHECKS.append((st, s, "graphic"))

# ── 已登记的遗留项（白名单）─────────────────────────────────────────────────
# 登记在 design-tokens.md §7.4。令牌被改好 ⇒ 该条目失效 ⇒ 报红，
# 逼出一次显式的「已修复」更新，避免白名单变成永久豁免。
KNOWN_FAILURES = {
    ("light", "state_success", "surface_raised"): "LEG-2",
    ("light", "state_success", "surface_overlay"): "LEG-2",
    ("light", "state_warning", "surface_raised"): "LEG-2",
    ("light", "state_warning", "surface_overlay"): "LEG-2",
    ("light", "content_secondary", "surface_inset"): "LEG-3",
    ("light", "accent_primary", "surface_inset"): "LEG-4",
    ("light", "line_accent", "surface_inset"): "LEG-4",
}

# ── 豁免项（两个主题都报告，但不判定失败）──────────────────────────────────
EXEMPT: list[tuple[str, str, str]] = [
    ("line_border", "surface_base", "结构线；WCAG 1.4.11 不适用于纯装饰/结构分隔线"),
    ("line_border", "surface_raised", "结构线；WCAG 1.4.11 不适用于纯装饰/结构分隔线"),
    ("line_border", "surface_overlay", "结构线；WCAG 1.4.11 不适用于纯装饰/结构分隔线"),
    ("content_primary", "surface_base", "画布外框：设计规则不放内容"),
    ("content_secondary", "surface_base", "画布外框：设计规则不放内容"),
    ("content_accent", "surface_base", "画布外框：设计规则不放内容"),
]
# 状态色的「文字口径」参考值：状态色按**图形**语义判 3:1（见正文表）；
# 这里额外报告它们在浅底上当**小字**时的比值，供实现者判断能不能这么用。
# ⚠️ 这一组只做报告，不进白名单 —— 白名单只登记「按图形口径仍不达标」的配对。
for _st in ("state_success", "state_warning", "state_danger"):
    for _sf in ("surface_raised", "surface_overlay"):
        EXEMPT.append((_st, _sf, "状态色按图形语义判 3:1（正文表）；此处报告其作浅底小字时的 4.5:1 口径数值"))


def parse_tokens(path: str) -> dict[str, dict[str, str]]:
    """从 tokens.css 解析 :root（light）与 :root[data-theme="dark"]（dark）。"""
    css = open(path, encoding="utf-8").read()
    out: dict[str, dict[str, str]] = {}
    for sel, mode in ((r":root\s*\{", "light"), (r":root\[data-theme=\"dark\"\]\s*\{", "dark")):
        m = re.search(sel, css)
        if not m:
            sys.exit(f"FAIL: 在 {path} 里找不到 {sel} 块")
        i = css.index("{", m.start())
        depth, j = 1, i + 1
        while j < len(css) and depth:
            if css[j] == "{":
                depth += 1
            elif css[j] == "}":
                depth -= 1
            j += 1
        body = css[i + 1 : j - 1]
        # 归一化：CSS 用连字符（--surface-raised），脚本内部用下划线（surface_raised）
        vals = {k.lstrip("-").replace("-", "_"): v.strip()
                for k, v in re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;]+);", body)}
        out[mode] = vals
    return out


def _lin(c: float) -> float:
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#").strip()
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def ratio(fg: str, bg: str) -> float:
    a, b = luminance(fg), luminance(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def doc_sync_check(t: dict[str, dict[str, str]]) -> list[str]:
    """design-tokens.md 的 §2 值列是 tokens.css 的**人读副本** ⇒ 必须同步。

    不做这一步，文档里的值列就是一份没人维护的副本 —— 改令牌不改文档 ⇒ 腐烂。

    覆盖两种表格形态：
      · **5 列**（颜色角色）：`| `--role` | 用途 | 来源 | light | dark |`
        ⇒ light / dark 两值都要与 tokens.css 逐字一致。
      · **3 列**（跨主题不变的角色：字体 / 间距 / 圆角）：
        `| `--role` | 来源 | 值 |` ⇒ 与 tokens.css 的 `:root` 值一致。
    """
    problems: list[str] = []
    if not os.path.exists(TOKENS_DOC):
        return [f"找不到 {TOKENS_DOC}"]

    doc_rows: dict[str, tuple[str, str]] = {}   # 颜色角色 → (light, dark)
    doc_single: dict[str, str] = {}             # 单值角色 → 值
    for line in open(TOKENS_DOC, encoding="utf-8"):
        if not line.lstrip().startswith("| `--"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        m = re.fullmatch(r"`--([a-z0-9-]+)`", cells[0])
        if not m:
            continue
        # 归一化：文档写连字符（--surface-base），tokens.css 内部用下划线
        role = m.group(1).replace("-", "_")
        if len(cells) >= 5:
            doc_rows[role] = (cells[3], cells[4])
        elif len(cells) == 3:
            doc_single[role] = cells[2]

    def norm(s: str) -> str:
        return re.sub(r"\s+", " ", s.replace("`", "").strip())

    def hexes(cell: str) -> list[str]:
        return [h.lower() for h in re.findall(r"#[0-9a-fA-F]{3,8}\b", cell)]

    light_hex = {k: v for k, v in t["light"].items() if is_color_value(v)}
    for role, lval in sorted(light_hex.items()):
        if role not in doc_rows:
            problems.append(f"文档 §2 缺少颜色角色 `--{role}`")
            continue
        dl, dd = doc_rows[role]
        dl_h, dd_h = hexes(dl), hexes(dd)
        if not dl_h or not dd_h:
            problems.append(f"文档 §2 的 `--{role}` 行未给出 light/dark 十六进制值")
            continue
        if dl_h[0] != lval.lower():
            problems.append(f"文档 §2 `--{role}` light = {dl_h[0]}，但 tokens.css = {lval}")
        if dd_h[0] != t["dark"].get(role, "").lower():
            problems.append(f"文档 §2 `--{role}` dark = {dd_h[0]}，但 tokens.css = {t['dark'].get(role)}")

    # 跨主题不变的角色（字体 / 间距 / 圆角）⇒ 只在 :root 里，必须与文档一致
    for role, val in sorted(t["light"].items()):
        if is_color_value(val) or val.strip().lower() == "transparent":
            continue
        if role not in doc_single:
            problems.append(f"文档 §2 缺少单值角色 `--{role}`")
            continue
        if norm(doc_single[role]) != norm(val):
            problems.append(
                f"文档 §2 `--{role}` = {norm(doc_single[role])!r}，但 tokens.css = {norm(val)!r}")

    # 文档里出现但 tokens.css 没有的角色 ⇒ 幻觉值
    for role in sorted(set(doc_rows) | set(doc_single)):
        if role in t["light"] or role in t["dark"]:
            continue
        problems.append(f"文档 §2 的 `--{role}` 在 tokens.css 里不存在")
    return problems


def is_color_value(v: str) -> bool:
    v = v.strip().lower()
    return v.startswith("#") or v.startswith("rgb") or v.startswith("hsl")


def main() -> int:
    if not os.path.exists(TOKENS):
        sys.exit(f"FAIL: 找不到 {TOKENS}")
    t = parse_tokens(TOKENS)

    problems: list[str] = []

    # 角色集合一致性：**颜色角色**必须在 light / dark 两块里都定义
    #（深色块漏定义 ⇒ 静默继承浅色值 ⇒ 深色模式出现浅色色块）。
    # 字体与度量跨主题不变（深色块有意不重定义）⇒ 不参与本检查。
    def is_color(v: str) -> bool:
        return is_color_value(v)

    color_roles = {k for k, v in t["light"].items() if is_color(v)}
    color_roles |= {k for k, v in t["dark"].items() if is_color(v)}
    missing_dark = sorted(color_roles - set(t["dark"]))
    missing_light = sorted(color_roles - set(t["light"]))
    if missing_dark:
        problems.append(f"dark 块缺少颜色角色: {', '.join(missing_dark)}")
    if missing_light:
        problems.append(f"light 块缺少颜色角色: {', '.join(missing_light)}")

    # 文档 §2 值列 ↔ tokens.css 同步（防手写副本腐烂）
    problems.extend(doc_sync_check(t))

    rows: list[dict] = []
    new_failures: list[dict] = []
    stale_allowlist: list[tuple] = []
    seen_known: set[tuple] = set()

    for mode in ("light", "dark"):
        v = t[mode]
        for fg, bg, kind in CHECKS:
            if fg not in v or bg not in v:
                sys.exit(f"FAIL: tokens.css 的 {mode} 块缺少角色 {fg} 或 {bg}")
            fval, bval = v[fg], v[bg]
            if fval == "transparent":
                continue
            r = ratio(fval, bval)
            th = THRESHOLD[kind]
            ok = r >= th
            key = (mode, fg, bg)
            if not ok:
                if key in KNOWN_FAILURES:
                    seen_known.add(key)
                    status = f"已登记 {KNOWN_FAILURES[key]}"
                else:
                    status = "**新失败**"
                    new_failures.append({"mode": mode, "fg": fg, "bg": bg, "r": r, "th": th})
            else:
                status = "PASS"
            rows.append({"mode": mode, "fg": fg, "bg": bg, "kind": kind, "r": r, "th": th, "status": status})

    for key in KNOWN_FAILURES:
        if key not in seen_known:
            stale_allowlist.append(key)

    md = "--markdown" in sys.argv
    if md:
        print("| 模式 | 前景 | 背景 | 类别 | 比值 | 阈值 | 判定 |")
        print("|---|---|---|---|---|---|---|")
        for row in rows:
            print(f"| {row['mode']} | `--{row['fg']}` | `--{row['bg']}` | {row['kind']} | "
                  f"{row['r']:.2f} | {row['th']} | {row['status']} |")
    else:
        for mode in ("light", "dark"):
            print(f"\n=== {mode} ===")
            print(f"{'前景':<22}{'背景':<22}{'类别':<9}{'比值':>7}{'阈值':>7}  判定")
            for row in rows:
                if row["mode"] != mode:
                    continue
                print(f"--{row['fg']:<20}--{row['bg']:<20}{row['kind']:<9}"
                      f"{row['r']:>7.2f}{row['th']:>7}  {row['status']}")
        print("\n=== 豁免项（报告但不判定失败）===")
        for mode in ("light", "dark"):
            v = t[mode]
            for fg, bg, why in EXEMPT:
                r = ratio(v[fg], v[bg])
                print(f"  {mode:<6} --{fg} on --{bg} = {r:.2f}   {why}")

    total = len(rows)
    fails = [r for r in rows if r["status"] == "**新失败**"]
    known = [r for r in rows if r["status"].startswith("已登记")]
    print(f"\n=== 汇总 ===")
    print(f"受检配对: {total}   新失败: {len(fails)}   已登记遗留项命中: {len(known)}")
    for r in fails:
        print(f"  新失败: {r['mode']} --{r['fg']} on --{r['bg']} = {r['r']:.2f} (需 {r['th']})")
    if stale_allowlist:
        print("白名单失效（该配对已达标 ⇒ 请更新 KNOWN_FAILURES）：")
        for k in stale_allowlist:
            print(f"  {k}")
    for p in problems:
        print(f"  {p}")
    if new_failures or stale_allowlist or problems:
        return 1
    print("PASS: 无新失败，白名单全部命中，两套角色集合一致。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
