#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ClipMemory 3.0 · 主窗口版式守卫（G1-8 / ID-V3-0011）

强制三条静态判据：

  R1  条目网格不得固定列数、不得 auto-fill；必须存在 auto-fit 栅格
  R2  承载条目的容器不得声明 min-height（任何值）—— 高度由内容或用户决定
  R3  主窗口形态文件必须提供「列表 / 画廊」两态的手动切换控件

设计要点（踩过的坑，别改）：

* **被豁免的输入必须被看见，不能静默消失。**
  历史候选原型（clipmemory-v3-slot.html / clipmemory-v3-native.html /
  clipmemory-v3-design.html）违反 R1/R2/R4，但它们是 G1-8 已淘汰的历史形态，
  不能靠"忽略"来让守卫变绿。
  ⇒ 它们登记在 frozen-design-candidates.json 里，守卫**照常扫描**，
  把违规**逐条打印出来**（带规则号与行号），只是**不计入退出码**；
  同时用 sha256 锚定文件内容：**改动冻结文件 = 守卫报红**，
  逼出一次显式的重新评估，而不是让已淘汰的东西悄悄回流。
  ⚠️ 精确说法：豁免项**不报红**，但**一定可见**（在输出里逐条列出）；
  另外两条"报红"是真的报红：冻结文件被改动、清单条目失效。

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
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# ── 扫描范围：全仓的 HTML / CSS ─────────────────────────────
# ⚠️ `.css` 文件**整份**作为一段 CSS 解析（早先只把 HTML 的 <style> 抠出来，
#    .css 被计入"扫描文件"却从不被解析 ⇒ 假阴性；实测已复现）。
# ⚠️ 早先只扫 docs/design/ 与 design/ ⇒ **实现代码放在别处就完全看不见**
#    （实测：`crates/clipmemory-ui/main_window.html` 里的 `min-height:700px`
#      与 `repeat(3, …)` 一条都没报出来）。⇒ 改为全仓扫描。
SCAN_SUFFIXES = (".html", ".css")
# 构建产物 / VCS / 依赖目录：不扫（噪声 + 慢）
EXCLUDE_DIR_NAMES = {
    "target", "node_modules", "dist", "build", "vendor",
    "DerivedData", ".git", ".venv", "venv", "__pycache__",
}

# ── R3 / R1b 的适用范围：**由文件显式声明**，不靠文件名猜 ──
# 渲染了条目网格的文件，必须在文件里写一行标记声明自己是主窗口形态文件：
#     <!-- g1-8:main-window -->
# 声明了就必须满足 R1b（存在 auto-fit 栅格）与 R3（列表/画廊两态切换）；
# 没声明 ⇒ R4 报红（无法判断它是否受这两条约束 ⇒ 静默放过 = 失明）。
# ⚠️ 早先用「路径里含 main-window」来判定 ⇒ 文件改个名就绕过守卫（实测漏检）。
MAIN_WINDOW_MARKER = "<!-- g1-8:main-window -->"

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
    ".main",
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
# ⚠️ 必须剥掉 `!important` 再比 —— `min-height: 0 !important` 同样是「允许收缩」。
ZERO_MIN_HEIGHT = {"0", "0px", "0%", "0em", "0rem"}


def normalize_min_height(value: str) -> str:
    """归一化 min-height 取值：去 !important、去空格、转小写。"""
    v = value.strip().lower()
    v = v.replace("!important", "").strip()
    return v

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


# 内联 style 属性：连同所在标签一起抓，才能拿到它的类名（守卫按**语义类名**判定角色）。
#
# ⚠️ HTML 的属性名与引号都有多种写法，漏一种就是一个绕过：
#     style="..."   style='...'   style = "..."   STYLE="..."
#     style=grid-template-columns:repeat(3,minmax(0,1fr))   ← 无引号
# ⇒ 三种引号写法 + 无引号 + 大小写全部支持（实测漏过单引号与大写）。
INLINE_STYLE_RE = re.compile(
    r"<(?P<tag>[a-zA-Z][\w:-]*)(?P<attrs>[^>]*?)\bstyle\s*=\s*"
    r"(?:\"(?P<dq>[^\"]*)\"|'(?P<sq>[^']*)'|(?P<uq>[^\s>]+))",
    re.S | re.I,
)

# class 属性：同样支持单引号 / 大写
CLASS_ATTR_RE = re.compile(r"\bclass\s*=\s*(?:\"(?P<dq>[^\"]*)\"|'(?P<sq>[^']*)')", re.I)


def extract_css(text: str) -> list[tuple[str | None, str, int]]:
    """返回 [(选择器 or None, css 文本, 起始行号)]。

    · `<style>` 块 → 选择器 None（交给 iter_rules 逐规则解析）
    · 内联 `style="..."` → 选择器 = 该元素的语义类名（`.a.b`；无类名时用标签名）
      ⚠️ 内联样式**没有花括号**，不能走 iter_rules —— 早先被提取却从不判定 ⇒ 假阴性。
    """
    chunks: list[tuple[str | None, str, int]] = []
    for m in re.finditer(r"<style\b[^>]*>(.*?)</style>", text, flags=re.S | re.I):
        line = text.count("\n", 0, m.start()) + 1
        chunks.append((None, m.group(1), line))
    for m in INLINE_STYLE_RE.finditer(text):
        line = text.count("\n", 0, m.start()) + 1
        decl = m.group("dq")
        if decl is None:
            decl = m.group("sq")
        if decl is None:
            decl = m.group("uq") or ""
        cls = CLASS_ATTR_RE.search(m.group("attrs"))
        cls_text = ""
        if cls:
            cls_text = cls.group("dq") if cls.group("dq") is not None else (cls.group("sq") or "")
        if cls_text.strip():
            sel = "".join("." + c for c in cls_text.split())
        else:
            sel = m.group("tag")
        chunks.append((sel, decl, line))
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


def count_tracks(value: str) -> int:
    """数 grid-template-columns 的**顶层**轨道数（括号内的空格不算分隔）。"""
    depth = 0
    tokens: list[str] = []
    cur: list[str] = []
    for ch in value:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch.isspace() and depth == 0:
            if cur:
                tokens.append("".join(cur))
                cur = []
        else:
            cur.append(ch)
    if cur:
        tokens.append("".join(cur))
    return len(tokens)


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
    stats = {"auto_fit": False, "min_height_hits": 0, "grid_col_rules": 0,
             "entry_grid_rules": 0}

    if path.suffix.lower() == ".css":
        # .css 文件：整份作为一段 CSS（基线行号 1）
        css_chunks: list[tuple[str | None, str, int]] = [(None, text, 1)]
    else:
        css_chunks = extract_css(text)

    for selector_override, css, base_line in css_chunks:
        if selector_override is not None:
            # 内联 style=：没有花括号，直接当作一条规则的声明体
            rules = [(selector_override, css, base_line)]
        else:
            rules = iter_rules(css, base_line)
        for selector, decl_text, start_line in rules:

            # ── R1：条目网格的列数 ──
            if is_entry_grid(selector):
                for value in css_prop(decl_text, "grid-template-columns"):
                    stats["grid_col_rules"] += 1
                    stats["entry_grid_rules"] += 1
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
                    elif not REPEAT_FIXED.search(value):
                        # 显式多轨列表（如 `1fr 1fr`）同样是固定列数
                        tracks = count_tracks(value)
                        if tracks >= 2:
                            viol.append(Violation(
                                "R1", rel, start_line,
                                f"固定列数栅格 `{value}`（{tracks} 条显式轨道）—— "
                                f"条目网格必须用 auto-fit（选择器：{selector[:60]}）"))

            # ── R2：条目容器不得预留高度 ──
            if is_entry_container(selector):
                for prop in ("min-height", "min-block-size"):
                    for value in css_prop(decl_text, prop):
                        if normalize_min_height(value) in ZERO_MIN_HEIGHT:
                            continue
                        stats["min_height_hits"] += 1
                        viol.append(Violation(
                            "R2", rel, start_line,
                            f"条目容器声明 `{prop}: {value}` —— 预留了为密集态准备的固定高度（选择器：{selector[:60]}）"))

    # ── R5：无法判定角色的内联栅格（fail-closed，不静默放过） ──
    # 内联样式按**语义类名**判定角色；没有类名 ⇒ 守卫看不出它是条目网格还是外壳
    # ⇒ 报红并要求补类名，而不是猜一个结论。
    for _sel, decl, line in (extract_css(text) if path.suffix.lower() != ".css" else []):
        if _sel is None:
            continue
        if re.match(r"^[a-zA-Z][\w:-]*$", _sel) and "grid-template-columns" in decl:
            viol.append(Violation(
                "R5", rel, line,
                f"内联样式声明了 `grid-template-columns` 但元素没有语义类名（标签 <{_sel}>）—— "
                f"守卫无法判定它是条目网格还是外壳 ⇒ 请给它一个类名（如 class=\"entries-grid\"）"))

    # ── R6：JS 注入样式 ⇒ 静态守卫看不见它的内容 ⇒ 报红 ──
    # 静态守卫只能看 <style> / .css / 内联 style=。
    # 样式若由 JS 在运行时注入（createElement('style') / insertRule / cssText /
    # style.textContent），守卫对它**完全失明** ⇒ 明确要求把样式移出 JS。
    for pat, hint in (
        (r"insertRule\s*\(", "insertRule()"),
        (r"createElement\s*\(\s*['\"]style['\"]\s*\)", "createElement('style')"),
        (r"\.style\.cssText\s*=", "element.style.cssText ="),
        (r"\.style\.textContent\s*=", "element.style.textContent ="),
    ):
        m = re.search(pat, text)
        if m:
            viol.append(Violation(
                "R6", rel, text.count("\n", 0, m.start()) + 1,
                f"文件用 JS 注入样式（{hint}）—— 静态守卫看不见这些规则的内容 ⇒ "
                f"请把样式写在 <style> 块或 .css 文件里"))

    # ── R4 / R1b / R3：由文件显式声明「我是主窗口形态文件」 ──
    has_marker = MAIN_WINDOW_MARKER in text
    if stats["entry_grid_rules"] and not has_marker:
        viol.append(Violation(
            "R4", rel, 1,
            f"文件渲染了条目网格但未声明 `{MAIN_WINDOW_MARKER}` ⇒ "
            f"无法判断它是否受 R1b / R3 约束（静默放过 = 失明）"))
    if has_marker:
        if not stats["auto_fit"]:
            viol.append(Violation(
                "R1", rel, 1,
                "主窗口形态文件未发现 `auto-fit` 栅格 —— 条目网格必须用 auto-fit（auto-fill 与固定列数都不合格）"))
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
def collect_files(root: Path) -> list[Path]:
    """全仓收集 HTML / CSS（剪掉构建产物、VCS、依赖目录）。"""
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames
                       if d not in EXCLUDE_DIR_NAMES and not d.startswith(".")]
        for fn in filenames:
            if fn.lower().endswith(SCAN_SUFFIXES):
                out.append(Path(dirpath) / fn)
    return sorted(out)


def run(root: Path) -> Report:
    rep = Report()

    files = collect_files(root)

    frozen = load_frozen(root)
    frozen_paths = {e["path"] for e in frozen}

    for path in files:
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

    # 注：早先这里有一段「反向检查：被当作豁免的文件必须真的登记在清单里」，
    # 但 rep.known 只可能来自 frozen_paths ⇒ 该检查恒不触发，是死代码 ⇒ 已删除。
    # 真正的反向保证在上面的清单校验里：清单里登记了、但文件已不违规 ⇒ 报红（条目失效）。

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
