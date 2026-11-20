#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ClipMemory 3.0 · 主窗口版式守卫（G1-8 / ID-V3-0011）

强制七条静态判据：

  R1   条目网格不得固定列数、不得 auto-fill；必须存在 auto-fit 栅格
  R1b  主窗口形态文件必须真的用上 auto-fit 栅格
  R2   承载条目的容器不得声明 min-height（任何非 0 值）—— 高度由内容或用户决定
  R3   主窗口形态文件必须提供「列表 / 画廊」两态的手动切换控件
  R4   渲染条目网格的文件必须显式声明自己是主窗口形态文件
  R5   内联样式里的版式属性必须能判定角色（无语义类名 ⇒ 报红，不猜）
  R6   样式不得由 JS 在运行时注入（整段注入 ⇒ 报红；单属性赋值 ⇒ 按 R1/R2 判定）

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

扫描范围：
    全仓的 .html / .css（**实现代码放在 crates/ 下也在范围内**）。
    排除的**目录名**：target / node_modules / dist / build / vendor / DerivedData / .git /
    .venv / venv / __pycache__，**以及所有以 "." 开头的目录名**。
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# ⚠️ **这里不再有任何「条数」常量**（第二十三轮独立核验 ⇒ 第三十四轮换机制）。
#:
#: 旧版这里有 5 个手写裸整数（`MUTATION_ITEMS` / `LAYOUT_*_COUNT`），
#: 靠「变异套件里那个比较**会不会执行**」来保证它们不腐烂 ——
#: 而「证明一个比较会执行」在 Python 里**不可判定** ⇒ 连续三轮各被找出 4/4/6 个绕过口。
#:
#: ⇒ 现在**承诺只写在文档里**（文档里的总数与四项 breakdown 必须等于现算值），
#:   真值由 `Scripts/lint-main-window-layout-mutation-suite.py` 的
#:   **用例登记表现算** ⇒ `Scripts/check-count-contracts.py` 直接拿现算值核对文档。
#: ⇒ 代码里**不再有**可以腐烂的条数副本 ⇒ 「这个比较会不会执行」这个问题**从机制上消失**。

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

# 数值层面的零：文档口径是「任何**非 0** 值」⇒ 判据必须是**数值**，不是字符串。
# ⚠️ 只用上面的精确字符串集合会把 `0.0px` / `00px` / `0vh` / `0pt` / `0cm` / `calc(0px)`
#    这些写法误报成违规 —— 方向是**假阳性**（噪声），但噪声会让人无视守卫（比漏报更糟）。
#    反过来，含**未知量**的表达式（`var()` / `env()` / `attr()`）又**不能**被当成 0 ——
#    `calc(0px + env(safe-area-inset-bottom))` 求值不是 0（刘海屏 inset ≈ 34px），
#    但纯数字扫描会看到 `[0, 0]` ⇒ 误判成 0 ⇒ **真漏报**。
# ⇒ 两头都要堵：未知量一律「证不出是 0」⇒ 报红；纯数字一律按**数值**判。
_NUM_RE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
# 运行时才知道取值的函数 ⇒ 一律「证不出是 0」
_UNKNOWN_VALUE_FUNCS = ("var(", "env(", "attr(")


def normalize_min_height(value: str) -> str:
    """归一化 min-height 取值：去 !important、去空格、转小写。"""
    v = value.strip().lower()
    v = v.replace("!important", "").strip()
    return v


def is_zero_length(value: str) -> bool:
    """这个 min-height 取值是不是「数值上的 0」？

    · 精确 0 写法（`0` / `0px` / `0%` …）⇒ 是
    · 任何单位的 0（`0vh` / `0pt` / `0cm` / `00px` / `0.0px` / `0e2`）⇒ 是
    · `calc(0px)` / `calc(0px + 0%)` ⇒ 是（每个数值分量都是 0）
    · 含**未知量**（`var()` / `env()` / `attr()`）⇒ **不是** —— 守卫生效范围取 fail-closed：
      **证不出它是 0，就不能放过**（宁可多问一句，也不放过一个可能是 700px 的地板）。
      ⚠️ `var(--h, 0px)` 的**兜底值是 0** 也一样不算数 —— `--h` 一旦被定义成 700px，
      生效值就是 700px ⇒ 兜底值不能拿来当「它是 0」的证据。
      ⚠️ 同理 `calc(0px + env(safe-area-inset-bottom))` 的纯数字分量全是 0，
      但 `env()` 的值运行时才知道（≈ 34px）⇒ 不能当成 0。
    """
    v = normalize_min_height(value)
    if any(f in v for f in _UNKNOWN_VALUE_FUNCS):
        # 变量 / 环境量 / 特性值 ⇒ 数值不可知 ⇒ 不能证明是 0（兜底值也不行）
        return False
    if v in ZERO_MIN_HEIGHT:
        return True
    nums = _NUM_RE.findall(v)
    if not nums:
        return False
    return all(float(n) == 0.0 for n in nums)

FROZEN_MANIFEST = "Scripts/frozen-design-candidates.json"


def _one_line(value: str) -> str:
    """把一段文本压成**单行**（换行写成可见的 ``\\n``）。

    ⚠️ 守卫的输出是「一行一条违规」⇒ 文案里带换行会破坏格式，
       还会造出「行首 `错误：…`」⇒ 套件的 `error_section()` 锚点被违规文案顶替
       （独立核验第六轮 Minor ③）⇒ 统一在这里压行。
    """
    return value.replace("\r", "\\r").replace("\n", "\\n")


@dataclass
class Violation:
    rule: str
    path: str
    line: int
    detail: str

    def __post_init__(self):
        # ⚠️ 违规文案必须**一行一条** —— CSS 取值里的换行会造出「行首 `错误：…`」
        #    ⇒ 套件的 `error_section()` 锚点会被**违规文案**顶替 ⇒ 错误文案断言假绿
        #    （独立核验第六轮 Minor ③）。⇒ 在这里统一压行。
        self.detail = _one_line(self.detail)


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


# ── 内联样式：先按**整个标签**切分，再分别取 style / class ──────
#
# ⚠️ 早先的实现用 `INLINE_STYLE_RE` 抓 `style=` **之前**的那段属性，
#    再在这段里找 class ⇒ **`class` 写在 `style` 之后时类名丢失**
#    ⇒ 守卫判定不了元素角色 ⇒ 静默放过。
#    实测绕过：<div style="min-height:700px" class="entries-list"> ⇒ R2 零告警。
# ⇒ 现在先按标签切分（拿到全部属性），再分别取 style / class ⇒ **属性顺序不再影响**。
#
# ⚠️ 属性名与引号都有多种写法，漏一种就是一个绕过：
#     style="..."   style='...'   style = "..."   STYLE="..."
#     style=grid-template-columns:repeat(3,minmax(0,1fr))   ← 无引号
#     class="..."   class='...'   CLASS="..."
# ⇒ 三种引号写法 + 无引号 + 大小写全部支持（实测漏过单引号与大写）。
#
# ⚠️ 标签扫描**覆盖 <script> 里的字符串** —— innerHTML 拼出来的
#    `style="…"` 同样是运行时注入的样式，守卫必须看见它。
#    代价：JS 里写 `<div style="…">` 字面量会被当成真标签 ⇒ 那正是「JS 注入样式」，
#    本来就该报 ⇒ 不是假阳性。
TAG_RE = re.compile(
    r"<(?P<tag>[a-zA-Z][\w:-]*)(?P<attrs>(?:\"[^\"]*\"|'[^']*'|[^>\"'])*)>",
    re.S,
)
# ⚠️ 属性本身改用 `_ATTR_RE`（按**属性名**取）—— 早先的 `\bstyle\s*=` 会把
#    `data-style="…"` 当成 style（`-` 与 `s` 之间存在词边界）⇒ 现在不会了。


def _markup_sources(text: str) -> list[tuple[str, str, int]]:
    """产出「可能变成标记」的开标签：(tag, attrs, attrs 在原文件中的偏移)。

    · **真实元素** ⇒ 由分词器给出（含 `<textarea>` / `<style>` / `<script>` 自己的属性）
    · **脚本块里的字符串** ⇒ 运行时会变成标记（`innerHTML = '<div style=…>'`）
      ⇒ 照扫（fail-closed，刻意；早先就是覆盖 `<script>` 里的字符串）
    ⚠️ **raw text 元素的内容不扫** —— `<textarea>` 里的 `<div style=…>` 是纯文本，
       永远变不成标记 ⇒ 早先照扫是假阳性。
    """
    out: list[tuple[str, str, int]] = []
    for item in _scan_html(text):
        if item["kind"] in ("element", "rawtext", "script", "style"):
            out.append((item["tag"], item["attrs"], item["attrs_at"]))
        if item["kind"] == "script":
            cs, ce = item["content"]
            for m in TAG_RE.finditer(text, cs, ce):
                out.append((m.group("tag"), m.group("attrs"), m.start("attrs")))
    return out


def iter_inline_styles(text: str):
    """产出 (tag, cls_text, decl, line)。

    cls_text 为空字符串 ⇒ 该元素**没有 class 属性** ⇒ 守卫判定不了它的角色。
    """
    for tag, attrs, at in _markup_sources(text):
        decl = None
        cls = ""
        cls_seen = False
        for name, val, _off in _parse_attrs(attrs, at):
            if name == "style" and decl is None:
                decl = val              # 重复属性第一个生效
            elif name == "class" and not cls_seen:
                cls_seen = True
                cls = val
        if decl is None:
            continue
        line = text.count("\n", 0, at) + 1
        yield (tag, cls.strip(), decl, line)


def extract_css(text: str) -> list[dict]:
    """返回样式来源列表。

    每项：{"selector": str|None, "css": str, "line": int,
           "inline": bool, "has_class": bool, "tag": str}

    · `<style>` 块 → selector None（交给 iter_rules 逐规则解析）
      ⚠️ 用**浏览器认的结束标签**切（`</style >` / `</style/>` 都算数）——
        早先只认「正好 </style>」⇒ 样式块切错 ⇒ 里面的违规被藏起来。
      ⚠️ `<style>` 出现在 `<textarea>` / 注释里 ⇒ **惰性**，不提取
        （早先照扫全文 ⇒ 假阳性）。
    · 内联 `style="..."` → selector = 该元素的语义类名（`.a.b`；无类名时用标签名）
      ⚠️ 内联样式**没有花括号**，不能走 iter_rules —— 早先被提取却从不判定 ⇒ 假阴性。
    """
    chunks: list[dict] = []
    for item in _scan_html(text):
        if item["kind"] != "style":
            continue
        cs, ce = item["content"]
        line = text.count("\n", 0, item["elem"][0]) + 1
        chunks.append({"selector": None, "css": text[cs:ce], "line": line,
                       "inline": False, "has_class": True, "tag": ""})
    for tag, cls, decl, line in iter_inline_styles(text):
        sel = "".join("." + c for c in cls.split()) if cls else tag
        chunks.append({"selector": sel, "css": decl, "line": line,
                       "inline": True, "has_class": bool(cls), "tag": tag})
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


# ── R1 的取值判据：写出来就违规吗？（auto-fit 不违规） ──────────
def grid_columns_violates(value: str) -> bool:
    """按 R1 判据，这条 `grid-template-columns` 取值是不是违规的。

    违规 = 固定列数（`repeat(<n>, …)`）/ `auto-fill` / 显式多轨（`1fr 1fr`）。
    `auto-fit` 合规。
    """
    if REPEAT_FIXED.search(value):
        return True
    if re.search(r"auto-fill", value, re.I):
        return True
    if re.search(r"auto-fit", value, re.I):
        return False
    return count_tracks(value) >= 2


# ── R6：JS 注入样式 ────────────────────────────────────────
# ⚠️ 赋值运算符要**全**覆盖 —— `||=` / `&&=` / `??=` / `**=` 都是标准 JS 运算符，
#    早先只认 `=` 与 `+=` ⇒ `.style.minHeight ||= '700px'` 完全绕过
#    （独立核验第七轮 Major-3：Chromium 实测真的赋值）。
_ASSIGN_OP = r"(?:\*\*|>>>|<<|>>|&&|\|\||\?\?|[+\-*/%&|^])?="

# 整段注入 ⇒ 守卫**看不见内容** ⇒ 必报。
R6_BLIND_PATTERNS = (
    # `insertRule(` / `insertRule?.(` / `insertRule.call(` 都算 ⇒ 一次覆盖三种调用形态
    (r"insertRule\s*(?:\?\.|\.)\s*(?:call|apply|bind)?\s*\(|insertRule\s*\(",
     "insertRule()", "运行时插入 CSS 规则"),
    # ⚠️ 只把**字符串字面量**做成大小写不敏感（`(?i:…)`）——
    #    JS 方法名本身是大小写敏感的（`SetAttribute` 不是 API），但
    #    HTML 的**属性名**与**标签名**是大小写不敏感的：
    #    `setAttribute('STYLE', …)` 真的会把 style 属性设上、`createElement('STYLE')`
    #    真的造得出 <style> ⇒ 这两个字面量必须大小写不敏感，否则就是一个绕过口。
    (r"createElement\s*\(\s*(?i:['\"]style['\"])\s*\)", "createElement('style')", "运行时创建 <style>"),
    # ⚠️ 字符串字面量里出现 `<style` ⇒ 内联注入 <style> 元素（innerHTML / document.write / …）
    (r"['\"][^'\"]*<style\b", "'<style…' 字符串字面量", "把 <style> 标签塞进 HTML 字符串"),
    (r"\.style\.cssText\s*" + _ASSIGN_OP, "element.style.cssText =", "整体覆盖 cssText"),
    (r"\.style\.textContent\s*\+?=", "element.style.textContent =", "写入 <style> 文本"),
    (r"\.style\.setProperty\s*\(", "element.style.setProperty(", "按属性写入内联样式"),
    (r"setAttribute\s*\(\s*(?i:['\"]style['\"])", "setAttribute('style', …)", "通过 style 属性注入"),
    (r"\.replaceSync\s*\(", "sheet.replaceSync(", "构造式样式表"),
    (r"adoptedStyleSheets", "adoptedStyleSheets", "挂载构造式样式表"),
    # ⚠️ 绕过 `.style.<属性> =` 的三种等价写法（Chromium 实测**真的执行**，
    #    独立核验第六轮列为既存缺口）：
    #      Object.assign(el.style, {minHeight:'700px'})
    #      Object.defineProperty(el.style, 'minHeight', {value:'700px'})
    #      Reflect.apply(sheet.insertRule, sheet, [css])
    # ⇒ 与 `.style.minHeight =` / `insertRule?.(` 同族 ⇒ 一并封堵。
    (r"Object\s*\.\s*assign\s*\(\s*[^,]{0,120}?\.\s*style\b",
     "Object.assign(el.style, …)", "用 Object.assign 写布局属性"),
    (r"Object\s*\.\s*defineProperty\s*\(\s*[^,]{0,120}?\.\s*style\b",
     "Object.defineProperty(el.style, …)", "用 defineProperty 写布局属性"),
    (r"Reflect\s*\.\s*apply\s*\(\s*[^,]{0,120}?\.\s*(?:insertRule|style)\b",
     "Reflect.apply(…insertRule/style…)", "用 Reflect.apply 转发样式注入"),
)

# 单属性赋值里，守卫「拥有」的布局属性 —— 其余（display / opacity / 进度条宽度…）
# 是**行为**而不是版式，报出来只会制造噪声、让守卫被无视 ⇒ 不在 R6 管辖范围。
JS_LAYOUT_PROPS = {
    "grid-template-columns",
    "min-height",
    "min-block-size",
}
JS_STYLE_ASSIGN_RE = re.compile(
    r"\.style\.(?P<prop>[A-Za-z][A-Za-z-]*)\s*" + _ASSIGN_OP + r"\s*(?P<value>[^;\n]*)")
# 方括号取值：`.style['minHeight'] = …` 与点号写法等价 ⇒ 同样是绕过口
JS_STYLE_INDEX_ASSIGN_RE = re.compile(
    r"\.style\[\s*['\"](?P<prop>[A-Za-z][A-Za-z-]*)['\"]\s*\]\s*" + _ASSIGN_OP +
    r"\s*(?P<value>[^;\n]*)")

# ⚠️ R6 只扫 **JS 上下文**，不扫全文。
#    理由：JS 注入样式只可能发生在 JS 里 —— `<script>` 块、内联 `on*=` 事件属性、
#    `javascript:` URL。早先扫全文 ⇒ **把文档正文里描述规则的文字也当成违规**
#    （实测：样稿页写了一句 `setAttribute('style',…)` 就在正文里，
#      守卫直接报红 ⇒ 守卫连「用自己的语言解释自己」都做不到）。
#    ⇒ 扫全文会让守卫在被文档化的瞬间失去可用性 ⇒ 必须限定到 JS 区域。
# ══════════════════════════════════════════════════════════════
# HTML 分词：判定「哪些区域是活的 / 哪些是死的」
# ══════════════════════════════════════════════════════════════
#
# ⚠️ 2026-11-15/16 两轮实测（自查攻击 + 独立核验第六轮）共确认 **16 个真绕过口**，
#    根因**全部**是同一件事：**「边界」与浏览器对不齐** ⇒ 一条对不齐就是一个静默绕过口。
#
#   ① 结束标签只认「正好 </tag>」
#      ⇒ 浏览器认的 `</script >` / `</script/>` / `</script foo="bar">`
#        / `</textarea class=x>` 全部落空 ⇒ 后面**真实执行的 JS 被整段藏起来**
#   ② 先剥 HTML 注释再找 <script>
#      ⇒ 脚本里的 `<!-- … -->` 是 **ECMAScript Annex B 单行注释**，不是 HTML 注释
#        ⇒ 整段脚本被当成注释剥掉 ⇒ 同样藏起真实违规
#   ③ raw text 元素的内容区按正则算 ≠ 浏览器算
#      ⇒ `<script>` 在 `<textarea>` 内 ⇒ 浏览器里是**文本**（不执行），守卫却当 JS（假阳性）
#      ⇒ `<textarea>` 在 `<script>` 内 ⇒ 浏览器里是**文本**，守卫却当 raw text 剥掉
#        ⇒ 藏起真实违规
#
# ⇒ 结论：这类边界只要有一条对不齐，就是一个静默绕过口 ⇒ **不能靠正则猜**，
#   要按 HTML5 的**元素类型规则**切区域。
#
# ── 元素类型 ────────────────────────────────────────────────
#   script   ⇒ 内容是 JS（**执行**）
#   style    ⇒ 内容是 CSS（不执行，但是样式来源）
#   raw text ⇒ 内容是纯文本（**不执行**）：
#              `<textarea>` / `<title>` / `<xmp>` / `<noembed>` / `<noframes>`
#              / `<noscript>` / `<iframe>`
#   element  ⇒ 普通元素（继续往下走）
#
# ⚠️ `<noscript>` 只有在**脚本开启**时才是 raw text（浏览器默认开启）⇒ 按 raw text 处理
# ⚠️ `<template>` **不在此列**：它的内容被解析但**不执行**，被克隆进文档时才执行
#    ⇒ 守卫把 template 里的 `<script>` 当成「可能会执行」⇒ 报红（fail-closed，刻意）
# ⚠️ `<svg>` 里的 `<script>` **会执行**（Chromium 实测）⇒ 同样不在此列
# ⚠️ `<math>` 里的 `<script>` 实测**不执行**（MathML 惰性）⇒ 守卫仍按 fail-closed 报红
#    （MathML 有 HTML 集成点，静态判不了 ⇒ 宁可误报不可漏报）
_RAW_TEXT_TAGS = frozenset({
    "textarea", "title", "xmp", "noembed", "noframes", "noscript", "iframe",
})

# `<script>` 的 type 属性决定它是「脚本」还是「**数据块**」：
# 只有 JavaScript MIME 类型（或缺省 / `module` / 空）才**执行** ⇒ 其余是惰性数据块。
# ⚠️ 按 HTML Standard 判定，不靠猜 ⇒ 不执行就是惰性（不扫成 JS）。
# ⚠️ 这份清单**必须完整**：HTML Standard 的「JavaScript MIME type」共 **16** 项，
#    早先只列了 4 项 ⇒ `application/x-javascript` / `text/x-javascript` /
#    `text/jscript` / `text/javascript1.5` 等**被当成数据块** ⇒ 真实执行的 JS 被漏掉
#    （独立核验第七轮 Major-1）。
# ⚠️ type 属性按**整串**匹配（不是 MIME essence 匹配）⇒ `text/javascript; charset=utf-8`
#    **不执行**（Chromium 实测）⇒ 不能剥参数。
_JS_MIME_TYPES = frozenset({
    "", "module",
    "application/ecmascript", "application/javascript",
    "application/x-ecmascript", "application/x-javascript",
    "text/ecmascript", "text/javascript",
    "text/javascript1.0", "text/javascript1.1", "text/javascript1.2",
    "text/javascript1.3", "text/javascript1.4", "text/javascript1.5",
    "text/jscript", "text/livescript",
    "text/x-ecmascript", "text/x-javascript",
})

# 开始标签：属性值可以带引号（引号里的 `>` 不结束标签），也可以无引号；
# ⚠️ 结尾的 `/` 一律**忽略**（HTML 里 `<script/>` 不是自闭合 ⇒ 内容照旧）
_START_TAG_RE = re.compile(
    r"<(?P<tag>[a-zA-Z][a-zA-Z0-9:_-]*)"
    r"(?P<attrs>(?:\"[^\"]*\"|'[^']*'|[^>])*?)(?P<slash>/?)>",
    re.S)

# 属性：名字 [= 值（双引号 / 单引号 / 无引号）]
# ⚠️ **无引号值可以含引号** —— HTML5 词法里无引号值只吃到空白或 `>`，
#    引号只是 parse error，不截断值（实测：`onclick=createElement('style')` 浏览器照常执行）
_ATTR_RE = re.compile(
    r"""(?P<name>[^\s"'>/=]+)(?:\s*=\s*(?:"(?P<dq>[^"]*)"|'(?P<sq>[^']*)'|(?P<uq>[^\s>]*)))?""",
    re.ASCII)

# 会承载 URL 的属性（`javascript:` 协议在这些属性里会执行）
_URL_ATTRS = frozenset({
    "href", "src", "xlink:href", "action", "formaction", "data",
})

# 事件处理属性（`on*="JS"`）
_EVENT_ATTR_NAME_RE = re.compile(r"on[a-z]+", re.ASCII)

# 结束标签：`</tag` 后面跟 **空白 / / / >**，之后可以带属性（Chromium 实测）
_END_TAG_RES = {
    t: re.compile(r"</" + re.escape(t) + r"(?=[\s/>])", re.I)
    for t in {"script", "style"} | _RAW_TEXT_TAGS
}


def _tag_end(text: str, i: int, n: int) -> int:
    """从 i（标签名之后）起找该标签的 `>`；跳过引号里的 `>`。找不到 ⇒ n。"""
    while i < n:
        c = text[i]
        if c == '"' or c == "'":
            j = text.find(c, i + 1)
            i = n if j < 0 else j + 1
            continue
        if c == ">":
            return i + 1
        i += 1
    return n


def _find_end_tag(text: str, tag: str, start: int, n: int) -> tuple[int, int] | None:
    """找浏览器认的结束标签 ⇒ 返回 (内容结束位置, 整个元素结束位置)。

    ⚠️ **未闭合** ⇒ 返回 None（由调用方按元素类型决定后果）：
      · `<script>` 未闭合 ⇒ 浏览器在 EOF 处停下 ⇒ 元素没「就绪」⇒ **不执行**
        （Chromium 实测）⇒ 当惰性，不扫成 JS
      · `<style>` 未闭合 ⇒ EOF-in-rawtext ⇒ 样式表**照样解析并应用**
        （Chromium 实测：div 在前、style 未闭合 ⇒ 样式仍生效）⇒ 继续扫成 CSS
      · raw text 未闭合 ⇒ 内容到 EOF ⇒ 惰性 ✓
    """
    m = _END_TAG_RES[tag].search(text, start)
    if not m:
        return None
    return m.start(), _tag_end(text, m.end(), n)


def _find_script_end(text: str, start: int, n: int) -> tuple[int, int] | None:
    """`<script>` 的结束标签 ⇒ (内容结束, 元素结束)；未闭合 ⇒ None。

    ⚠️ HTML5 的 **script-data 状态机**（只实现与「结束标签在哪」有关的部分）：

      · **DATA**     ：`<!--` ⇒ ESCAPED ；`</script` ⇒ **结束脚本**
      · **ESCAPED**  ：`-->` ⇒ DATA ；`<script` ⇒ DOUBLE ；`</script` ⇒ **结束脚本**
      · **DOUBLE**   ：`</script` ⇒ ESCAPED（**不结束脚本**，只把状态退一级）

    ⚠️ Chromium 实测：脚本内容里的 `<!--<script>` 会进入 DOUBLE ⇒ 其后的**第一个**
       `</script` 只把状态退回 ESCAPED ⇒ 真正的结束标签是**下一个**
       （独立核验第七轮 Major-4：守卫若在第一个 `</script>` 处截止 ⇒ 漏报）。

    ⚠️ 规范里 DOUBLE 的进入条件是 `<script` 后面跟 空白 / `/` / `>`；
       这里按 Chromium 实测取同样的判据。
    """
    pos = start
    state = "data"
    low = text.lower()
    while pos < n:
        cands: list[tuple[int, str]] = []
        i_c = text.find("<!--", pos)
        if i_c >= 0:
            cands.append((i_c, "comment"))
        i_b = text.find("-->", pos)
        if i_b >= 0:
            cands.append((i_b, "comment_end"))
        i_s = low.find("<script", pos)
        if i_s >= 0 and i_s + 7 < n and text[i_s + 7] in " \t\n\r\f/>":
            cands.append((i_s, "double_start"))
        m = _END_TAG_RES["script"].search(text, pos)
        if m:
            cands.append((m.start(), "end"))
        if not cands:
            return None
        i, kind = min(cands, key=lambda x: x[0])
        if kind == "end":
            if state == "double":
                state = "escaped"          # 这个 </script> 不结束脚本 ⇒ 继续找
                pos = m.end()
                continue
            return m.start(), _tag_end(text, m.end(), n)
        if kind == "comment":
            if state == "data":
                state = "escaped"
            pos = i + 4
            continue
        if kind == "comment_end":
            if state == "escaped":
                state = "data"
            pos = i + 3
            continue
        # double_start：只有从 ESCAPED 才能进 DOUBLE
        if state == "escaped":
            state = "double"
        pos = i + 7
    return None


def _find_comment_end(text: str, start: int, n: int) -> int:
    """HTML 注释的结束位置（`>` 的下标；没有 ⇒ n）。

    ⚠️ HTML5 的注释状态机里，注释**不止**在 `-->` 结束：
      · `<!-->`        ⇒ abrupt-closing-of-empty-comment ⇒ **立即结束**
      · `<!--->`       ⇒ 同上（comment start dash state 见 `>`）
      · `<!-- x --!>`  ⇒ incorrectly-closed-comment ⇒ 结束
      · `<!-- x ->`    ⇒ comment end dash state ⇒ 结束
    ⇒ 统一判据：**第一个「前面是 `-`」或「前面三个是 `--!`」的 `>`**。
    ⚠️ 只认 `-->` ⇒ 会把**余下整份文档**当成注释丢掉 ⇒ 守卫对整份文件失明
       （独立核验第七轮 Critical-1：4 个字符 `<!-->` 就让 R1–R6 同时失效）。
    """
    i = start
    while i < n:
        gt = text.find(">", i)
        if gt < 0:
            return n
        if gt >= 1 and text[gt - 1] == "-":
            return gt
        if gt >= 3 and text[gt - 3:gt] == "--!":
            return gt
        i = gt + 1
    return n


def _scan_html(text: str) -> list[dict]:
    """左到右按 HTML5 的元素类型切分文档。

    每项：{"kind", "tag", "attrs", "attrs_at", "content": (s, e), "elem": (s, e)}
    kind ∈ {"script", "style", "rawtext", "element"}
    ⚠️ 顺序处理 ⇒ 天然解决「`<textarea>` 在 `<script>` 内」与「`<script>` 在
       `<textarea>` 内」两种互斥关系（早先用正则 ⇒ 两种都会算错）。
    """
    n = len(text)
    out: list[dict] = []
    i = 0
    while i < n:
        lt = text.find("<", i)
        if lt < 0:
            break
        # ── 注释 ──（注释里的一切都不执行；脚本里的 <!-- 是 JS 注释，见下）
        if text.startswith("<!--", lt):
            gt = _find_comment_end(text, lt + 4, n)
            i = n if gt >= n else gt + 1
            continue
        # ── bogus comment（<!DOCTYPE …> / <?…> / <![CDATA[…]]>）──
        #    HTML（非外来内容）里它们到第一个 `>` 为止 ⇒ 不执行
        if lt + 1 < n and text[lt + 1] in "!?":
            gt = text.find(">", lt)
            i = n if gt < 0 else gt + 1
            continue
        # ── 结束标签 ──
        if lt + 1 < n and text[lt + 1] == "/":
            i = _tag_end(text, lt + 2, n)
            continue
        # ── 开始标签 ──
        m = _START_TAG_RE.match(text, lt)
        if not m:
            i = lt + 1
            continue
        tag = m.group("tag").lower()
        attrs = m.group("attrs")
        content_start = m.end()
        if tag == "script":
            # ⚠️ `<script type="application/json">` 是**数据块** ⇒ 浏览器**不执行**
            #    ⇒ 按 raw text 处理（不扫成 JS，也不扫成潜在标记）
            kind = "rawtext" if _is_data_block(attrs) else "script"
        elif tag == "style":
            kind = "style"
        elif tag in _RAW_TEXT_TAGS:
            kind = "rawtext"
        else:
            kind = "element"
        item = {"kind": kind, "tag": tag, "attrs": m.group("attrs"),
                "attrs_at": m.start("attrs"),
                "content": (content_start, content_start),
                "elem": (lt, content_start)}
        if kind != "element":
            if kind == "script":
                found = _find_script_end(text, content_start, n)
            else:
                found = _find_end_tag(text, tag, content_start, n)
            if found is None:
                # ⚠️ **未闭合**：浏览器在 EOF 处停下 ⇒ 元素没有「就绪」⇒ 不执行。
                #    · `<script>` 未闭合 ⇒ **不执行**（Chromium 实测）⇒ 惰性，不扫成 JS
                #    · `<style>`  未闭合 ⇒ **仍然生效**（Chromium 实测）
                #      ⇒ 继续扫成 CSS（内容到 EOF）
                c_end, e_end = n, n
                if kind == "script":
                    item["kind"] = kind = "rawtext"
            else:
                c_end, e_end = found
            item["content"] = (content_start, c_end)
            item["elem"] = (lt, e_end)
            i = e_end
        else:
            i = content_start
        out.append(item)
    return out


def _is_data_block(attrs: str) -> bool:
    """这个 `<script>` 是**数据块**吗（浏览器**不执行**它）？

    只有 JavaScript MIME 类型（或缺省 / `module` / 空）才执行 ⇒ 其余一律惰性。
    ⚠️ 按 HTML Standard 判定，不靠猜 ⇒ 不执行就是惰性（不扫成 JS）。
    """
    script_type = None
    for name, val, _off in _parse_attrs(attrs, 0):
        if name == "type":
            # ⚠️ 重复属性**第一个生效** ⇒ 只看第一个 `type`（无值 ⇒ type="" ⇒ 会执行）
            script_type = val
            break
    if script_type is None:
        return False            # 没有 type ⇒ classic script ⇒ 执行
    # ⚠️ type 属性按**整串**匹配（不是 MIME essence 匹配）——
    #    Chromium 实测 `type="text/javascript; charset=utf-8"` **不执行** ⇒ 不能剥参数。
    essence = script_type.strip().lower()
    return essence not in _JS_MIME_TYPES


def _parse_attrs(attrs: str, base: int) -> list[tuple[str, str, int]]:
    """产出 (属性名小写, 值, 值在原文件中的偏移)。

    ⚠️ **无值的属性也要产出**（值 = ""）：HTML 里重复属性**第一个生效**，
       而第一个 `type` 若**没有值** ⇒ `type=""` ⇒ classic script ⇒ 会执行
       （独立核验第七轮 Major-2：早先跳过无值属性 ⇒ 取到第二个 `type`
         ⇒ 误判成数据块 ⇒ 真实执行的 JS 被漏掉）。

    ⚠️ 早先用 `\\bstyle\\s*=` 这类正则取属性 ⇒ `data-style="…"` 会被当成 style
       （`\\b` 在 `-` 与 `s` 之间成立）⇒ 现在按**属性名**取，更准。
    """
    out: list[tuple[str, str, int]] = []
    for m in _ATTR_RE.finditer(attrs):
        name = m.group("name").lower()
        if m.group("dq") is not None:
            val, off = m.group("dq"), m.start("dq")
        elif m.group("sq") is not None:
            val, off = m.group("sq"), m.start("sq")
        elif m.group("uq") is not None:
            val, off = m.group("uq"), m.start("uq")
        else:
            val, off = "", m.start("name")
        out.append((name, val, base + off))
    return out


def _is_javascript_url(value: str) -> bool:
    """这个 URL 是 `javascript:` 吗？

    浏览器会先解实体、再忽略前导控制字符与空白 ⇒ 协议名按**解码后**的值判。
    """
    val = html.unescape(value)
    stripped = "".join(ch for ch in val if ord(ch) > 0x20).lower()
    return stripped.startswith("javascript:")


def _js_regions_in_document(value: str, off: int, depth: int) -> list[tuple[str, int]]:
    """把一个属性值（`srcdoc`）当作**独立文档**再扫一遍。

    · 原文扫 ⇒ 偏移精确
    · 实体解码后再扫一遍 ⇒ `srcdoc="&lt;script&gt;…"` 也会被抓到（偏移近似）
    """
    out = js_regions(value, depth)
    decoded = html.unescape(value)
    if decoded != value:
        out += js_regions(decoded, depth)
    return [(code, off + rel) for code, rel in out]


def js_regions(text: str, _depth: int = 0) -> list[tuple[str, int]]:
    """抽出文件里**会执行**的 JS 区域。

    返回 [(代码片段, 该片段在原文件中的起始偏移)] —— 偏移用于把违规行号算准。
    """
    out: list[tuple[str, int]] = []
    for item in _scan_html(text):
        kind = item["kind"]
        cs, ce = item["content"]
        if kind == "script":
            out.append((text[cs:ce], cs))
        for name, val, off in _parse_attrs(item["attrs"], item["attrs_at"]):
            if not val:
                continue
            if _EVENT_ATTR_NAME_RE.fullmatch(name):
                # ⚠️ 浏览器会先解实体 ⇒ 解码后再判
                out.append((html.unescape(val), off))
            elif name in _URL_ATTRS and _is_javascript_url(val):
                out.append((html.unescape(val), off))
            elif name == "srcdoc" and _depth < 3:
                out += _js_regions_in_document(val, off, _depth + 1)
    return out


def camel_to_kebab(prop: str) -> str:
    """camelCase / kebab-case 属性名 → 统一的 kebab-case。"""
    return re.sub(r"(?<=[a-z0-9])([A-Z])", r"-\1", prop).lower()


def is_css_literal(value: str) -> bool:
    """这个 JS 取值是**字面量**吗？

    字面量 ⇒ 守卫读得到 ⇒ 可以按 R1/R2 判定；
    变量 / 表达式 / 模板串 ⇒ 守卫读不到 ⇒ 只能报红（R6）。
    """
    v = value.strip()
    if not v:
        return False
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return True
    if re.fullmatch(r"-?\d+(\.\d+)?(px|%|em|rem|vh|vw|pt|ch)?", v, re.I):
        return True
    return v.lower() in ("null", "inherit", "initial", "unset", "auto")


def check_file(path: Path, root: Path) -> tuple[list[Violation], dict]:
    rel = path.relative_to(root).as_posix()
    text = path.read_text(encoding="utf-8")
    viol: list[Violation] = []
    stats = {"auto_fit": False, "min_height_hits": 0, "grid_col_rules": 0,
             "entry_grid_rules": 0}

    if path.suffix.lower() == ".css":
        # .css 文件：整份作为一段 CSS（基线行号 1）
        css_chunks: list[dict] = [{"selector": None, "css": text, "line": 1,
                                   "inline": False, "has_class": True, "tag": ""}]
    else:
        css_chunks = extract_css(text)

    inline_chunks: list[dict] = []

    for chunk in css_chunks:
        selector_override = chunk["selector"]
        css = chunk["css"]
        base_line = chunk["line"]
        if selector_override is not None:
            # 内联 style=：没有花括号，直接当作一条规则的声明体
            rules = [(selector_override, css, base_line)]
            inline_chunks.append(chunk)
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
                        if is_zero_length(value):
                            continue
                        stats["min_height_hits"] += 1
                        viol.append(Violation(
                            "R2", rel, start_line,
                            f"条目容器声明 `{prop}: {value}` —— 预留了为密集态准备的固定高度（选择器：{selector[:60]}）"))

    # ── R5：无法判定角色的内联版式属性（fail-closed，不静默放过） ──
    # 内联样式按**语义类名**判定角色；没有类名 ⇒ 守卫看不出它是条目网格 / 条目容器
    # 还是别的东西 ⇒ 报红并要求补类名，而不是猜一个结论。
    #
    # ⚠️ 管辖的属性必须与 R1 / R2 对齐，否则会出现两种坏结果：
    #   漏 —— 内联 `min-height:700px` 无类名 ⇒ 零告警（实测绕过，核验第二轮 E3）
    #   误 —— 把 `width` / `margin` 也算进来 ⇒ 满屏假阳性 ⇒ 守卫被无视（更糟）
    # ⇒ 判据 = 「若该元素是条目网格/条目容器，这条声明就会违反 R1/R2」。
    for src in inline_chunks:
        if src["has_class"]:
            continue
        tag = src["tag"]
        decl = src["css"]
        # ① 栅格列数：只有「写出来就违规」的取值才需要角色判定
        for value in css_prop(decl, "grid-template-columns"):
            if not grid_columns_violates(value):
                continue
            viol.append(Violation(
                "R5", rel, src["line"],
                f"内联样式声明了 `grid-template-columns: {value}` 但元素没有语义类名"
                f"（标签 <{tag}>）—— 守卫无法判定它是条目网格还是外壳 ⇒ "
                f"请给它一个类名（如 class=\"entries-grid\"）"))
        # ② 预留高度：min-height / min-block-size 的非 0 值
        for prop in ("min-height", "min-block-size"):
            for value in css_prop(decl, prop):
                if is_zero_length(value):
                    continue
                viol.append(Violation(
                    "R5", rel, src["line"],
                    f"内联样式声明了 `{prop}: {value}` 但元素没有语义类名"
                    f"（标签 <{tag}>）—— 守卫无法判定它是不是条目容器 ⇒ "
                    f"请给它一个类名（如 class=\"entries-list\"）"))

    # ── R6：JS 注入样式 ⇒ 静态守卫看不见它的内容 ⇒ 报红 ──
    # ⚠️ 只扫 **JS 区域**（<script> 块 / 内联 on* 事件属性），不扫全文 ——
    #    扫全文会把「文档正文里描述这些 API 的文字」误判成违规
    #    （守卫连用自己的语言解释自己都做不到）。
    for code, offset in js_regions(text):
        for pat, hint, why in R6_BLIND_PATTERNS:
            m = re.search(pat, code)
            if m:
                viol.append(Violation(
                    "R6", rel, text.count("\n", 0, offset + m.start()) + 1,
                    f"文件用 JS 注入样式（{hint}：{why}）—— 静态守卫看不见这些规则的内容 ⇒ "
                    f"请把样式写在 <style> 块或 .css 文件里"))

        # ── R6（单属性赋值）：`.style.<布局属性> = …` ──
        # ⚠️ 早先只覆盖 `cssText` / `textContent` ⇒ 驼峰属性赋值
        #    `.style.gridTemplateColumns = 'repeat(3,1fr)'` 完全绕过（实测，核验第二轮 B12）。
        # ⇒ 分两种情形处理：
        #    · 取值是**字面量** ⇒ 守卫读得到 ⇒ 按 R1/R2 的判据判定（合规就不报）
        #    · 取值**不是字面量**（变量 / 表达式 / 模板串）⇒ 守卫读不到 ⇒ 报红
        assigns = list(JS_STYLE_ASSIGN_RE.finditer(code))
        assigns += list(JS_STYLE_INDEX_ASSIGN_RE.finditer(code))
        for m in assigns:
            prop = camel_to_kebab(m.group("prop"))
            if prop not in JS_LAYOUT_PROPS:
                continue
            value = m.group("value").strip()
            line = text.count("\n", 0, offset + m.start()) + 1
            if is_css_literal(value):
                if prop == "grid-template-columns":
                    if not grid_columns_violates(value):
                        continue
                    reason = f"字面量 `{value}` 按 R1 判据就是违规的固定列数 / auto-fill"
                    rule = "R1"
                else:
                    if is_zero_length(value):
                        continue
                    reason = f"字面量 `{value}` 按 R2 判据就是违规的预留高度"
                    rule = "R2"
            else:
                reason = f"取值 `{value}` 不是字面量 ⇒ 守卫读不到它写了什么"
                rule = "R6"
            viol.append(Violation(
                "R6", rel, line,
                f"JS 里给布局属性 `.style.{prop}` 赋值（{reason}，按 {rule} 判据）—— "
                f"运行时注入的样式守卫判不了角色 ⇒ 请把样式写在 <style> 块或 .css 文件里"))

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
                "R1b", rel, 1,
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
