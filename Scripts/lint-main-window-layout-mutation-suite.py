#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主窗口版式守卫的**变异验证**（守卫自己也要有人盯着）。

每个变异都往**临时副本**里注入一个违规，然后跑守卫，断言它变红；
同时断言若干「不该报红」的假阳性用例保持绿。
基线必须绿。任何一项没被捕获 ⇒ 打印 FAIL 并以非 0 退出。

用法：
    python3 Scripts/lint-main-window-layout-mutation-suite.py

⚠️ 它只在临时目录里改副本，**不碰仓库文件**。
"""
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

SRC = pathlib.Path(__file__).resolve().parent.parent   # 仓库根
PREVIEW_REL = "docs/design/v3-main-window-preview/index.html"
FROZEN = "docs/design/clipmemory-v3-slot.html"

results = []


def make_copy(dst: pathlib.Path):
    for item in ("Scripts", "docs", "design", "spark-output", ".gitignore"):
        src = SRC / item
        if src.is_dir():
            shutil.copytree(src, dst / item)
        elif src.exists():
            shutil.copy2(src, dst / item)


def run_guard(root: pathlib.Path):
    r = subprocess.run([sys.executable, str(root / "Scripts/lint-main-window-layout.py")],
                       capture_output=True, text=True, cwd=str(root))
    return r.returncode, r.stdout + r.stderr


def case(name, expect_red=True, mutate=None):
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td) / "repo"
        root.mkdir()
        make_copy(root)
        if mutate:
            mutate(root)
        code, out = run_guard(root)
        red = code != 0
        ok = (red == expect_red)
        results.append((name, "RED" if red else "GREEN", "OK" if ok else "**FAIL**"))
        if not ok:
            print(f"\n=== {name} 期望 {'红' if expect_red else '绿'}，实得 {'红' if red else '绿'} ===")
            print(out[:2000])
        return out


def edit(rel, old, new, count=1):
    """count=-1 表示替换全部出现处。"""
    def _m(root):
        p = root / rel
        s = p.read_text(encoding="utf-8")
        assert old in s, f"变异目标不存在：{rel} :: {old[:60]}"
        n = s.count(old)
        p.write_text(s.replace(old, new) if count == -1 else s.replace(old, new, count),
                     encoding="utf-8")
        print(f"    [变异] {rel}: 替换 {old[:34]!r} × {n if count == -1 else min(count, n)}")
    return _m


def write(rel, content):
    def _m(root):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return _m


# ── 基线 ────────────────────────────────────────────────────
case("基线（无注入）", expect_red=False)

# ── 静态判据 R1 ─────────────────────────────────────────────
case("R1 固定列数 repeat(3,…)", mutate=edit(PREVIEW_REL,
    "repeat(auto-fit, minmax(190px, 1fr))", "repeat(3, minmax(190px, 1fr))"))
case("R1 auto-fill 代替 auto-fit", mutate=edit(PREVIEW_REL,
    "repeat(auto-fit,", "repeat(auto-fill,"))
case("R1 显式多轨 1fr 1fr", mutate=edit(PREVIEW_REL,
    "repeat(auto-fit, minmax(190px, 1fr))", "1fr 1fr"))
case("R1 .css 文件里的固定列数", mutate=write("docs/design/evil.css",
    ".entries-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); }\n"))
case("R1 内联 style= 的固定列数", mutate=edit(PREVIEW_REL,
    '<div id="stage"></div>',
    '<div id="stage"></div>\n<div class="entries-grid" style="grid-template-columns: repeat(3, minmax(0,1fr));"></div>'))

# ── 静态判据 R2 ─────────────────────────────────────────────
case("R2 条目容器 min-height", mutate=edit(PREVIEW_REL,
    ".entries-list { display: grid; gap: 2px; }",
    ".entries-list { display: grid; gap: 2px; min-height: 700px; }"))
case("R2 条目容器 min-block-size", mutate=edit(PREVIEW_REL,
    ".entries-list { display: grid; gap: 2px; }",
    ".entries-list { display: grid; gap: 2px; min-block-size: 700px; }"))
case("R2 .main 上的 min-height", mutate=edit(PREVIEW_REL,
    ".main { min-width: 0;", ".main { min-width: 0; min-height: 700px;"))
case("R2 .css 文件里的 min-height", mutate=write("docs/design/evil2.css",
    ".entries-list { display: grid; min-height: 700px; }\n"))


# ── 内联样式的**引号 / 大小写 / 无引号**变体（每一种都是绕过） ──
case("内联 style 单引号", mutate=edit(PREVIEW_REL,
    '<div id="stage"></div>',
    '''<div id="stage"></div>
<div class="entries-grid" style='grid-template-columns: repeat(3, minmax(0,1fr));'></div>
'''))
case("内联 STYLE 大写", mutate=edit(PREVIEW_REL,
    '<div id="stage"></div>',
    '''<div id="stage"></div>
<div class="entries-grid" STYLE="grid-template-columns: repeat(3, minmax(0,1fr));"></div>
'''))
case("内联 class 单引号", mutate=edit(PREVIEW_REL,
    '<div id="stage"></div>',
    '''<div id="stage"></div>
<div class='entries-grid' style='grid-template-columns: repeat(3, minmax(0,1fr));'></div>
'''))
case("内联 style 无引号", mutate=edit(PREVIEW_REL,
    '<div id="stage"></div>',
    '''<div id="stage"></div>
<div class="entries-grid" style=grid-template-columns:repeat(3,minmax(0,1fr));></div>
'''))
case("内联 CLASS 大写", mutate=edit(PREVIEW_REL,
    '<div id="stage"></div>',
    '''<div id="stage"></div>
<div CLASS="entries-grid" style="grid-template-columns: repeat(3, minmax(0,1fr));"></div>
'''))
case("R6 JS 注入样式", mutate=edit(PREVIEW_REL,
    '<div id="stage"></div>',
    '''<div id="stage"></div>
<script>var st=document.createElement("style");st.textContent=".entries-grid{grid-template-columns:repeat(3,1fr)}";document.head.appendChild(st);</script>
'''))
# ── 静态判据 R3 ─────────────────────────────────────────────
case("R3 删掉全部 data-mode=gallery", mutate=edit(PREVIEW_REL,
    'data-mode="gallery"', 'data-mode="GALLERYX"', count=-1))

# ── 静态判据 R4（marker） ───────────────────────────────────
case("R4 删掉 g1-8:main-window 标记", mutate=edit(PREVIEW_REL,
    "<!-- g1-8:main-window -->\n", ""))

# ── 静态判据 R5（内联无类名） ───────────────────────────────
case("R5 内联栅格无语义类名", mutate=edit(PREVIEW_REL,
    '<div id="stage"></div>',
    '<div id="stage"></div>\n<div style="grid-template-columns: repeat(3, minmax(0,1fr));"></div>'))

# ── 冻结清单 ────────────────────────────────────────────────
case("冻结文件内容漂移", mutate=edit(FROZEN, "min-height: 700px", "min-height: 640px"))


def manifest_mutate(fn):
    def _m(root):
        mp = root / "Scripts/frozen-design-candidates.json"
        m = json.loads(mp.read_text(encoding="utf-8"))
        fn(m, root)
        mp.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return _m


def _add_stale(m, root):
    p = root / "docs/design/v3-compare/index.html"
    m["entries"].append({
        "path": "docs/design/v3-compare/index.html",
        "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        "reason": "故意登记不违规的文件", "decided_by": "TEST", "frozen_at": "2026-11-15"})


case("清单条目失效（登记了不违规的文件）", mutate=manifest_mutate(_add_stale))


def _drop_entry(m, root):
    m["entries"] = [e for e in m["entries"] if e["path"] != FROZEN]


case("清单漏登记（删掉一个仍违规的文件）", mutate=manifest_mutate(_drop_entry))


def _missing_field(m, root):
    m["entries"][0].pop("reason", None)


case("清单条目缺必填字段", mutate=manifest_mutate(_missing_field))

# ── 假阳性：这些都不该报红 ─────────────────────────────────
case("假阳性 min-height: 0（允许收缩）", expect_red=False,
     mutate=edit(PREVIEW_REL, ".entries-list { display: grid; gap: 2px; }",
                 ".entries-list { display: grid; gap: 2px; min-height: 0; }"))
case("假阳性 min-height: 0 !important", expect_red=False,
     mutate=edit(PREVIEW_REL, ".entries-list { display: grid; gap: 2px; }",
                 ".entries-list { display: grid; gap: 2px; min-height: 0 !important; }"))
case("假阳性 卡片内部 .card-body 的 min-height", expect_red=False,
     mutate=edit(PREVIEW_REL, ".card-body { flex: 1; min-height: 96px;",
                 ".card-body { flex: 1; min-height: 140px;"))
case("假阳性 设计展示用三列栅格 .logo-grid", expect_red=False,
     mutate=write("docs/design/design-grid.html",
                  "<style>.logo-grid { display: grid; grid-template-columns: repeat(3, 1fr); }</style>\n"))

# ── 汇总 ────────────────────────────────────────────────────
print()
print(f"{'变异':<44} {'实得':<6} {'判定'}")
print("-" * 62)
for name, got, verdict in results:
    print(f"{name:<44} {got:<6} {verdict}")
fails = [r for r in results if r[2] != "OK"]
print("-" * 62)
print(f"共 {len(results)} 项，失败 {len(fails)} 项")
sys.exit(1 if fails else 0)
