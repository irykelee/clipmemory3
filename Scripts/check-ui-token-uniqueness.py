#!/usr/bin/env python3
"""**令牌唯一性守卫** —— 两个 UI 候选的源码里**不得**内联颜色。

⚠️ **为什么要有这条**：G1-7 定稿「令牌是 3.0 唯一的令牌来源，两个 UI 候选与主窗口样稿
   都必须引用它，**不得各自内联变量**」。
   ⇒ 一旦某个候选内联了颜色，**视觉差异就会假装成实现差异**
   （而 G1-2 要比的正是实现差异）⇒ 这条守卫把「令牌漂移」从**看不出来**变成**报红**。

⚠️ **规则口径**：
   · **禁止**：十六进制颜色（#rgb / #rgba / #rrggbb / #rrggbbaa）、rgb()/rgba()/hsl()/hsla() 字面量。
   · **允许**：transparent（CSS 关键字，**不是主题色**）、CSS 变量引用 var(--…)、
     URL/片段里的 #、Rust 属性 #[…]、HTML 的 id 选择器（且不是纯十六进制串）。
   · **扫描范围**：两个候选的**文本源码**（rs / slint / js / mjs / css / html / json）。
     图标等二进制**不扫**。
"""
from __future__ import annotations

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAND = os.path.join(ROOT, "apps", "ui-candidates")

SCAN_EXT = {".rs", ".slint", ".js", ".mjs", ".css", ".html", ".json"}
SCAN_ROOTS = ["clipmemory-ui-slint", "clipmemory-ui-tauri"]

HEX_RE = re.compile(r"#([0-9a-fA-F]{3,8})\b")
FUNC_RE = re.compile(r"\b(?:rgba?|hsla?)\s*\(", re.IGNORECASE)

SKIP_DIRS = {"target", "node_modules", ".git"}


def line_hits(line: str) -> list[str]:
    hits: list[str] = []
    for match in HEX_RE.finditer(line):
        if len(match.group(1)) in (3, 4, 6, 8):
            hits.append(f"十六进制颜色字面量 {match.group(0)}")
    for match in FUNC_RE.finditer(line):
        hits.append(f"颜色函数字面量 {match.group(0)}")
    return hits


def scan_text(text: str) -> list[tuple[int, str]]:
    hits: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("//"):
            # 单行注释（Rust 的 //、CSS/JS 的 //）不参与判定
            continue
        for why in line_hits(line):
            hits.append((number, why))
    return hits


def collect() -> list[tuple[str, int, str]]:
    findings: list[tuple[str, int, str]] = []
    for sub in SCAN_ROOTS:
        base = os.path.join(CAND, sub)
        if not os.path.isdir(base):
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for name in filenames:
                if os.path.splitext(name)[1] not in SCAN_EXT:
                    continue
                full = os.path.join(dirpath, name)
                try:
                    text = open(full, encoding="utf-8").read()
                except (OSError, UnicodeDecodeError):
                    continue
                for number, why in scan_text(text):
                    findings.append((os.path.relpath(full, ROOT), number, why))
    return findings


def self_test() -> int:
    """正向对照：合成样本 ⇒ 该报红的必须报红，不该报的必须放过。"""
    samples = [
        ("--accent-primary: #e85d36;", True),
        ("color: rgb(232, 93, 54);", True),
        ("background: transparent;", False),
        ("color: var(--content-primary);", False),
        ("#root { margin: 0; }", False),
        ("#[derive(Debug)]", False),
        ("--accent-primary: #abc;", True),
        ("// 注释里的 #e85d36 不算", False),
    ]
    failures = 0
    for line, should_hit in samples:
        # ⚠️ 走**真实判定路径**（scan_text），不是 line_hits
        #   ⇒ 自测验的是「守卫实际会怎么做」，而不是某个内部小函数
        found = bool(scan_text(line))
        if found != should_hit:
            print(f"FAIL: 自测样本判定错误 —— {line!r}（期望命中={should_hit}）")
            failures += 1
        else:
            print(f"OK: 自测样本 {line!r} ⇒ 命中={found}")
    return 1 if failures else 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()
    findings = collect()
    if findings:
        for path, number, why in findings:
            print(f"FAIL: {path}:{number} 内联了颜色 —— {why}")
        print("⇒ 令牌必须是唯一来源：颜色只能来自 design/tokens.css")
        return 1
    print("OK: 两个 UI 候选的源码里没有任何颜色字面量")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
