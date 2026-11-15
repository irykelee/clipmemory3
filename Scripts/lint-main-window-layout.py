#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ClipMemory 3.0 · 主窗口版式守卫（G1-8 / ID-V3-0011）

强制三条静态判据：

  R1  条目网格不得固定列数、不得 auto-fill；必须存在 auto-fit 栅格
  R2  承载条目的容器不得声明 min-height（任何值）—— 高度由内容或用户决定
  R3  主窗口形态文件必须提供「列表 / 画廊」两态的手动切换控件

设计要点（踩过的坑，别改）：

* **跳过输入必须报红，不能静默。**
  历史候选原型（clipmemory-v3-slot.html / clipmemory-v3-native.html）违反 R1/R2，
  但它们是 G1-8 已淘汰的历史形态，不能靠"忽略"来让守卫变绿。
  ⇒ 它们登记在 frozen-design-candidates.json 里，守卫**照常扫描**，
  把违规**打印出来**（带规则号与行号），只是不计入退出码；
  同时用 sha256 锚定文件内容：**改动冻结文件 = 守卫报红**，
  逼出一次显式的重新评估，而不是让已淘汰的东西悄悄回流。

* **清单条目不许腐烂。**
  冻结清单里的文件若已不再违反任何规则 ⇒ 报红（清单条目失效），
  避免"豁免"变成永久免检。

* **退出码**
  0 = 通过（含已登记的已知偏差）
  1 = 有未登记的违规 / 冻结文件被改动 / 清单条目失效 / 用法错误

用法：
    python3 Scripts/lint-main-window-layout.py            # 扫描默认范围
    python3 Scripts/lint-main-window-layout.py --root .   # 指定仓库根
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# ── 扫描范围 ────────────────────────────────────────────────
SCAN_GLOBS = ("docs/design/**/*.html", "docs/design/**/*.css", "design/**/*.css")

# ── R3 的适用范围：路径里含这些片段的文件被视为「主窗口形态文件」 ──
MAIN_WINDOW_HINTS = ("main-window", "main_window")

# ── R1 的判定范围：选择器命中任一片段即视为「条目网格」 ──
#    只管条目网格；设计展示用的三列栅格（.logo-grid / .icon-spec / .research-strip）不在其列。
ENTRY_GRID_HINTS = (
    "entries",
    "entry-grid",
    "contact-sheet",
    "gallery-grid",
    "card-grid",
    "cards",
    "history-list",
    "history-content",
    "item-grid",
    "items-grid",
)

# ── R2 的判定范围：选择器命中任一片段即视为「承载条目的容器」 ──
#    卡片内部的 .card-body 不在其列 —— 卡片自身的最小高度不是「为密集态预留的空间」。
ENTRY_CONTAINER_HINTS = (
    "entries",
    "contact-sheet",
    "history-list",
    "history-content",
    "main-content",
    "items-container",
    "gallery-grid",
    ".content",
    ".window",
    "native-window",
)

# min-height: 0 是「允许收缩」的惯用写法，与「预留固定高度」语义相反 ⇒ 不算违规。
ZERO_MIN_HEIGHT = {"0", "0px", "0%", "0em", "0rem"}

FROZEN_MANIFEST = "Scripts/frozen-design-candidates.json"


@dataclass
class Violation:
    rule: str
    path: str
    line: int
    detail: str


@dataclass
class Report:
    scanned: list[str] = field(default_factory=list)
    violations: list[Violation] = field(default_factory=list)
    known: list[Violation] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


# ── CSS 解析 ────────────────────────────────────────────────
def strip_comments(css: str) -> str:
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    return css


def extract_css(text: str) -> list[tuple[str, int]]:
    """返回 [(css 文本, 起始行号)]：<style> 块 + 内联 style 属性。"""
    chunks: list[tuple[str, int]] = []
    for m in re.finditer(r"<style\b[^>]*>(.*?)</style>", text, flags=re.S | re.I):
        line = text.count("\n", 0, m.start()) + 1
        chunks.append((m.group(1), line))
    for m in re.finditer(r"\bstyle\s*=\s*\"([^\"]*)\"", text, flags=re.I):
        line = text.count("\n", 0, m.start()) + 1
        chunks.append((m.group(1), line))
    return chunks


def iter_rules(css: str, base_line: int):
    """产出 (selector, declarations_text, line)。

    块级解析：缓冲 buf 在 `{` 处切成「选择器」，在 `}` 处切成「声明」。
    支持 @media 嵌套 —— 内层规则先出栈，外层 @media 随后出栈且声明为空。
    """
    css = strip_comments(css)
    blocks: list[dict] = []
    buf: list[str] = []
    line = base_line
    i = 0
    n = len(css)
    while i < n:
        ch = css[i]
        if ch == "\n":
            line += 1
            buf.append(ch)
            i += 1
            continue
        if ch == "{":
            blocks.append({"sel": "".join(buf).strip(), "line": line, "decls": []})
            buf = []
            i += 1
            continue
        if ch == "}":
            if blocks:
                b = blocks.pop()
                b["decls"].append("".join(buf))
                yield (b["sel"], " ".join(x for x in b["decls"] if x), b["line"])
            buf = []
            i += 1
            continue
        if ch == ";" and not blocks:
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    if blocks:
        b = blocks.pop()
        b["decls"].append("".join(buf))
        yield (b["sel"], " ".join(x for x in b["decls"] if x), b["line"])


def css_prop(decl_text: str, prop: str) -> list[str]:
    """取出某属性的所有取值。"""
    out = []
    for m in re.finditer(
        r"(?:^|;|\})\s*" + re.escape(prop) + r"\s*:\s*([^;}]+)", decl_text, flags=re.I
    ):
        out.append(m.group(1).strip())
    return out


# ── 规则检查 ────────────────────────────────────────────────
REPEAT_FIXED = re.compile(r"repeat\(\s*(\d+)\s*,", re.I)
REPEAT_AUTO = re.compile(r"repeat\(\s*(auto-fit|auto-fill)\s*,", re.I)


def is_entry_grid(selector: str) -> bool:
    s = selector.lower()
    return any(h in s for h in ENTRY_GRID_HINTS)


def is_entry_container(selector: str) -> bool:
    s = selector.lower()
    return any(h in s for h in ENTRY_CONTAINER_HINTS)


def check_file(path: Path, root: Path) -> tuple[list[Violation], dict]:
    rel = path.relative_to(root).as_posix()
    text = path.read_text(encoding="utf-8")
    viol: list[Violation] = []
    stats = {"auto_fit": False, "min_height_hits": 0, "grid_col_rules": 0}

    for css, base_line in extract_css(text):
        for selector, decl_text, start_line in iter_rules(css, base_line):

            # ── R1：条目网格的列数 ──
            if is_entry_grid(selector):
                for value in css_prop(decl_text, "grid-template-columns"):
                    stats["grid_col_rules"] += 1
                    if REPEAT_FIXED.search(value):
                        viol.append(Violation(
                            "R1", rel, start_line,
                            f"固定列数栅格 `{value}` —— 条目网格必须用 auto-fit（选择器：{selector[:60]}）"))
                    if re.search(r"auto-fill", value, re.I):
                        viol.append(Violation(
                            "R1", rel, start_line,
                            f"`auto-fill` 会保留空轨道（稀疏时右侧留白）—— 必须用 auto-fit（选择器：{selector[:60]}）"))
                    if re.search(r"auto-fit", value, re.I):
                        stats["auto_fit"] = True

            # ── R2：条目容器不得预留高度 ──
            if is_entry_container(selector):
                for value in css_prop(decl_text, "min-height"):
                    if value.strip().lower() in ZERO_MIN_HEIGHT:
                        continue
                    stats["min_height_hits"] += 1
                    viol.append(Violation(
                        "R2", rel, start_line,
                        f"条目容器声明 `min-height: {value}` —— 预留了为密集态准备的固定高度（选择器：{selector[:60]}）"))

    # ── R1 收尾：主窗口形态文件必须真的用上 auto-fit ──
    is_main_window = any(h in rel.lower() for h in MAIN_WINDOW_HINTS)
    if is_main_window and not stats["auto_fit"]:
        viol.append(Violation(
            "R1", rel, 1,
            "主窗口形态文件未发现 `auto-fit` 栅格 —— 条目网格必须用 auto-fit（auto-fill 与固定列数都不合格）"))

    # ── R3：手动形态切换控件 ──
    if is_main_window:
        has_list = re.search(r'data-(?:mode|display)\s*=\s*"list"', text) is not None
        has_gallery = re.search(r'data-(?:mode|display)\s*=\s*"gallery"', text) is not None
        if not (has_list and has_gallery):
            viol.append(Violation(
                "R3", rel, 1,
                "主窗口形态文件必须同时提供 列表 / 画廊 两态的手动切换控件"
                "（data-mode=\"list\" + data-mode=\"gallery\"，或 data-display 同义写法）"))

    return viol, stats


# ── 冻结清单 ────────────────────────────────────────────────
def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def load_frozen(root: Path) -> list[dict]:
    manifest_path = root / FROZEN_MANIFEST
    if not manifest_path.exists():
        return []
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    return data.get("entries", [])


# ── 主流程 ──────────────────────────────────────────────────
def run(root: Path) -> Report:
    rep = Report()

    files: list[Path] = []
    for pattern in SCAN_GLOBS:
        files.extend(sorted(root.glob(pattern)))
    files = [f for f in files if f.is_file()]
    # 去重（多个 glob 可能命中同一文件）
    seen: set[Path] = set()
    unique: list[Path] = []
    for f in files:
        if f not in seen:
            seen.add(f)
            unique.append(f)

    frozen = load_frozen(root)
    frozen_paths = {e["path"] for e in frozen}

    for path in unique:
        rel = path.relative_to(root).as_posix()
        rep.scanned.append(rel)
        viol, _stats = check_file(path, root)
        if rel in frozen_paths:
            rep.known.extend(viol)
        else:
            rep.violations.extend(viol)

    # ── 冻结清单校验 ──
    for entry in frozen:
        rel = entry.get("path")
        if not rel:
            rep.errors.append(f"冻结清单条目缺少 path：{entry!r}")
            continue
        for field_name in ("sha256", "reason", "frozen_at", "decided_by"):
            if not entry.get(field_name):
                rep.errors.append(f"冻结清单条目 {rel} 缺少必填字段 `{field_name}`")
        fpath = root / rel
        if not fpath.exists():
            rep.errors.append(f"冻结清单指向的文件不存在：{rel}")
            continue
        actual = sha256_of(fpath)
        expected = entry.get("sha256", "")
        if actual != expected:
            rep.errors.append(
                f"冻结文件已被改动：{rel}\n"
                f"    清单 sha256 = {expected}\n"
                f"    实际 sha256 = {actual}\n"
                f"    ⇒ 已淘汰的历史形态发生了改动，须显式重新评估 G1-8（更新清单前先想清楚为什么改）")
        # 清单条目不许腐烂：冻结文件若已不违反任何规则 ⇒ 清单失效
        if rel not in rep.scanned:
            rep.errors.append(f"冻结清单指向的文件不在扫描范围内：{rel}")
        elif not any(v.path == rel for v in rep.known):
            rep.errors.append(
                f"冻结清单条目已失效：{rel} 现在不再违反任何规则 ⇒ "
                f"请移除该清单条目（或说明它为何仍需豁免）")

    # ── 反向检查：被当作豁免的文件必须真的登记在清单里 ──
    for rel in sorted({v.path for v in rep.known}):
        if rel not in frozen_paths:
            rep.errors.append(f"内部错误：{rel} 的偏差未经登记")

    return rep


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="ClipMemory 3.0 主窗口版式守卫（G1-8）")
    ap.add_argument("--root", default=None, help="仓库根目录（默认：脚本所在仓库的上一级）")
    args = ap.parse_args(argv)

    if args.root:
        root = Path(args.root).resolve()
    else:
        root = Path(__file__).resolve().parent.parent
    if not root.is_dir():
        print(f"仓库根不存在：{root}", file=sys.stderr)
        return 2

    rep = run(root)

    print(f"扫描范围：{root}")
    print(f"扫描文件：{len(rep.scanned)} 个")
    for s in rep.scanned:
        print(f"  · {s}")
    print()

    if rep.known:
        print(f"已知偏差（冻结的历史候选，已登记，不计入退出码）：{len(rep.known)} 条")
        for v in rep.known:
            print(f"  ! {v.rule} {v.path}:{v.line} — {v.detail}")
        print()

    if rep.violations:
        print(f"违规：{len(rep.violations)} 条")
        for v in rep.violations:
            print(f"  ✗ {v.rule} {v.path}:{v.line} — {v.detail}")
        print()

    if rep.errors:
        print(f"错误：{len(rep.errors)} 条")
        for e in rep.errors:
            print(f"  ✗ {e}")
        print()

    failed = bool(rep.violations or rep.errors)
    if failed:
        print("主窗口版式守卫：FAIL")
        return 1
    print("主窗口版式守卫：PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
