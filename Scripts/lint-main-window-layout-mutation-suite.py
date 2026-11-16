#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主窗口版式守卫的**变异验证**（守卫自己也要有人盯着）。

每个变异都往**临时副本**里注入一个违规，然后跑守卫，断言它变红
**并且命中预期的规则号**；同时断言若干「不该报红」的假阳性用例保持绿。
基线必须绿。任何一项没被捕获 ⇒ 打印 FAIL 并以非 0 退出。

用法：
    python3 Scripts/lint-main-window-layout-mutation-suite.py

⚠️ 它只在临时目录里改副本，**不碰仓库文件**。

断言口径（别改这条，容易写成假绿）：
  · `expect_rules` 给的是规则号集合，断言「**全部命中**」。
    只断言「变红」是不够的 —— 守卫可能因为别的规则变红（红是红了，但归因错了）。
    「至少命中其一」也太弱 ⇒ 一律用「全部命中」。
  · `expect_error` 给的是**错误文案片段**，断言「**错误：段内**」必须含它。
    只断言「有错误」同样太弱（报的是另一种错误也算过）⇒ 归因必须对。
    ⚠️ 匹配范围是「错误：」那一段，不是整段输出（否则文案出现在别处也会算通过）。
  · 两条断言**各自独立**判定，且**禁止同时声明** `expect_rules` 与 `expect_error`
    （早先用 elif 链时，后者会被前者**静默吞掉** ⇒ 假绿陷阱）。
  · `expect_red=False` 的用例是**假阳性断言**：任何一条违规 / 错误都不许出现。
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


def hit_rules(out: str) -> set[str]:
    """从守卫输出里抽出实际命中的规则号。"""
    return set(re.findall(r"✗\s+(R\d+b?)\s", out))


def error_section(out: str) -> str:
    """抽出守卫输出里的「错误：」段（不含后面的收尾行）。

    ⚠️ 必须在**这一段内**匹配，不能对整段输出做 `in` ——
    否则文案恰好出现在别处也会被判成通过。
    ⚠️ 锚点必须是**行首**的「错误：」—— 早先用 `out.find("错误：")` 取首个出现位置，
    于是**文件名里带「错误：」**就会把违规段也包进「错误段」⇒ 错误文案断言能被违规文案顶替。
    ⇒ 用行首锚点（文件清单行都以「  · 」开头，违规段是「违规：」）。
    ⚠️ 锚点再收紧到「`错误：N 条`」整行 —— 独立核验第六轮 Minor ③：
    CSS 取值里的换行会造出「行首 `错误：…`」⇒ 违规文案能把错误段顶掉。
    ⇒ 双保险：**守卫侧**把违规文案压成一行（`_one_line`），**套件侧**收紧锚点。
    """
    m = re.search(r"(?m)^错误：\d+ 条$", out)
    if not m:
        return ""
    tail = out[m.start():]
    j = tail.find("\n主窗口版式守卫：")
    return tail[:j] if j > 0 else tail


def _load_guard_module():
    """直接 import 守卫模块（用于对守卫内部函数做单元自检）。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "g18_guard", str(SRC / "Scripts/lint-main-window-layout.py"))
    mod = importlib.util.module_from_spec(spec)
    # ⚠️ 必须先登记进 sys.modules —— dataclass 解析注解时会回查
    #    `sys.modules[cls.__module__]`（Python 3.14 实测：不登记 ⇒ AttributeError）
    sys.modules["g18_guard"] = mod
    spec.loader.exec_module(mod)
    return mod


def selfcheck(name, ok, detail=""):
    """对套件自身的辅助函数做**直接单元自检**（不走注入流程）。

    为什么需要：`error_section()` 的锚点如果被文件名里的「错误：」顶替，
    那么「违规段」的文案也会被当成「错误段」的文案 ⇒ 错误文案断言被顶替 ⇒ 假绿。
    这类问题**从外部注入看不出来**（因为注入用例要同时满足「诱饵文件存在」与
    「期望文案只出现在违规段」—— 后者会让正确实现也失败）⇒ 必须直接测这个函数。
    """
    results.append((name, "SELFCHK", "OK" if ok else "**FAIL**", "selftest"))
    if not ok:
        print(f"\n=== {name} —— {detail} ===")
    return ok


def case(name, expect_red=True, mutate=None, expect_rules=None, expect_error=None,
         kind="inject"):
    """expect_rules      —— 规则号集合，**必须全部命中**（归因错 = 红了也不算数）
       expect_error     —— 「错误：」段里**必须包含**的文案片段（不给 = 不检查错误通道）
       kind             —— baseline / inject / fp（只影响计数口径）

    ⚠️ 断言**各自独立**判定，不是 elif 链。
       早先用 elif 时，「同时声明 expect_rules 与 expect_error」的用例会**静默吞掉**
       错误文案断言 ⇒ 套件照样绿 ⇒ 假绿陷阱。现在直接禁止两者同时声明。
    """
    if expect_rules and expect_error:
        raise AssertionError(
            f"用例 {name!r} 同时声明了 expect_rules 与 expect_error —— 口径二选一，"
            f"否则其中一条断言会被静默跳过")
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td) / "repo"
        root.mkdir()
        make_copy(root)
        if mutate:
            mutate(root)
        code, out = run_guard(root)
        red = code != 0
        rules = hit_rules(out)
        err_sec = error_section(out)

        ok = (red == expect_red)
        why = ""
        if not ok:
            why = f"期望{'红' if expect_red else '绿'}，实得{'红' if red else '绿'}"
        # ① 规则号：必须**全部**命中
        if ok and expect_rules and red:
            missing = sorted(set(expect_rules) - rules)
            if missing:
                ok = False
                why = (f"期望命中规则 {sorted(expect_rules)}（**全部**），"
                       f"实得 {sorted(rules) or '（无）'}，缺 {missing}")
        # ② 错误文案：必须出现在「错误：」段里
        if ok and expect_error is not None:
            if not err_sec:
                ok = False
                why = f"期望走「错误：」通道且含 {expect_error!r}，但输出里没有"
            elif expect_error not in err_sec:
                ok = False
                why = (f"「错误：」段在，但不含 {expect_error!r} ⇒ 归因不对"
                       f"（段内：{err_sec.strip()[:160]}）")
        # ③ 假阳性：任何一条违规 / 错误都不许出现
        if ok and not expect_red and err_sec:
            ok = False
            why = "假阳性用例却报了「错误：」"

        results.append((name, "RED" if red else "GREEN", "OK" if ok else "**FAIL**", kind))
        if not ok:
            print(f"\n=== {name} —— {why} ===")
            print(out[:2500])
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


STAGE = '<div id="stage"></div>'

# ── 基线 ────────────────────────────────────────────────────
case("基线（无注入）", expect_red=False, kind="baseline")

# ── 静态判据 R1 ─────────────────────────────────────────────
case("R1 固定列数 repeat(3,…)", expect_rules={"R1"}, mutate=edit(PREVIEW_REL,
    "repeat(auto-fit, minmax(190px, 1fr))", "repeat(3, minmax(190px, 1fr))"))
case("R1 auto-fill 代替 auto-fit", expect_rules={"R1"}, mutate=edit(PREVIEW_REL,
    "repeat(auto-fit,", "repeat(auto-fill,"))
case("R1 显式多轨 1fr 1fr", expect_rules={"R1"}, mutate=edit(PREVIEW_REL,
    "repeat(auto-fit, minmax(190px, 1fr))", "1fr 1fr"))
case("R1 .css 文件里的固定列数", expect_rules={"R1"}, mutate=write("docs/design/evil.css",
    ".entries-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); }\n"))
case("R1 内联 style= 的固定列数", expect_rules={"R1"}, mutate=edit(PREVIEW_REL, STAGE,
    STAGE + '\n<div class="entries-grid" style="grid-template-columns: repeat(3, minmax(0,1fr));"></div>'))

# ── 静态判据 R2 ─────────────────────────────────────────────
case("R2 条目容器 min-height", expect_rules={"R2"}, mutate=edit(PREVIEW_REL,
    ".entries-list { display: grid; gap: 2px; }",
    ".entries-list { display: grid; gap: 2px; min-height: 700px; }"))
case("R2 条目容器 min-block-size", expect_rules={"R2"}, mutate=edit(PREVIEW_REL,
    ".entries-list { display: grid; gap: 2px; }",
    ".entries-list { display: grid; gap: 2px; min-block-size: 700px; }"))
case("R2 .main 上的 min-height", expect_rules={"R2"}, mutate=edit(PREVIEW_REL,
    ".main { min-width: 0;", ".main { min-width: 0; min-height: 700px;"))
case("R2 .css 文件里的 min-height", expect_rules={"R2"}, mutate=write("docs/design/evil2.css",
    ".entries-list { display: grid; min-height: 700px; }\n"))

# ── 内联样式的**引号 / 大小写 / 无引号**变体（每一种都是绕过） ──
case("内联 style 单引号", expect_rules={"R1"}, mutate=edit(PREVIEW_REL, STAGE,
    STAGE + '''
<div class="entries-grid" style='grid-template-columns: repeat(3, minmax(0,1fr));'></div>
'''))
case("内联 STYLE 大写", expect_rules={"R1"}, mutate=edit(PREVIEW_REL, STAGE,
    STAGE + '''
<div class="entries-grid" STYLE="grid-template-columns: repeat(3, minmax(0,1fr));"></div>
'''))
case("内联 class 单引号", expect_rules={"R1"}, mutate=edit(PREVIEW_REL, STAGE,
    STAGE + '''
<div class='entries-grid' style='grid-template-columns: repeat(3, minmax(0,1fr));'></div>
'''))
case("内联 style 无引号", expect_rules={"R1"}, mutate=edit(PREVIEW_REL, STAGE,
    STAGE + '''
<div class="entries-grid" style=grid-template-columns:repeat(3,minmax(0,1fr));></div>
'''))
case("内联 CLASS 大写", expect_rules={"R1"}, mutate=edit(PREVIEW_REL, STAGE,
    STAGE + '''
<div CLASS="entries-grid" style="grid-template-columns: repeat(3, minmax(0,1fr));"></div>
'''))

# ── 第二轮核验发现的 4 个绕过（必须逐个钉住） ────────────────
# E1：style 写在 class **之前** ⇒ 早先的实现只抓 style= 之前的属性段
#     ⇒ 类名丢失 ⇒ 守卫判不了角色 ⇒ 静默放过。
case("E1 内联 style 写在 class 之前（属性顺序绕过）", expect_rules={"R2"},
     mutate=edit(PREVIEW_REL, STAGE,
     STAGE + '\n<div style="min-height:700px" class="entries-list"></div>'))
# E3：内联**无类名** + min-height ⇒ 早先 R5 只管 grid-template-columns ⇒ 零告警。
case("E3 内联无类名 + min-height:700px", expect_rules={"R5"},
     mutate=edit(PREVIEW_REL, STAGE,
     STAGE + '\n<div style="min-height:700px"></div>'))
# E4：内联**无类名** + 属性名**大写** + repeat(3,…) ⇒ 早先 R5 的属性名比较是大小写敏感的。
case("E4 内联无类名 + 大写属性名 + repeat(3,…)", expect_rules={"R5"},
     mutate=edit(PREVIEW_REL, STAGE,
     STAGE + '\n<div style="GRID-TEMPLATE-COLUMNS: repeat(3, minmax(0,1fr));"></div>'))
# B12：JS 驼峰属性赋值 ⇒ 早先 R6 只覆盖 cssText / textContent ⇒ 完全绕过。
case("B12 JS 驼峰赋值 .style.gridTemplateColumns", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
     STAGE + '''
<script>var g = document.querySelector(".entries-grid");
g.style.gridTemplateColumns = "repeat(3, minmax(0,1fr))";</script>
'''))

# ── R6：JS 注入样式的其他出口 ───────────────────────────────
case("R6 JS 注入样式（createElement style）", expect_rules={"R6"}, mutate=edit(PREVIEW_REL, STAGE,
    STAGE + '''
<script>var st=document.createElement("style");st.textContent=".entries-grid{grid-template-columns:repeat(3,1fr)}";document.head.appendChild(st);</script>
'''))
case("R6 JS .style.minHeight 赋值（字面量）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
     STAGE + '\n<script>var g=document.querySelector(".entries-list");g.style.minHeight="700px";</script>'))
case("R6 JS .style.minHeight 赋值（变量 ⇒ 守卫读不到）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
     STAGE + '\n<script>var g=document.querySelector(".entries-list");g.style.minHeight=h+"px";</script>'))
case("R6 JS setAttribute('style', …)", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
     STAGE + '\n<script>g.setAttribute("style","min-height:700px");</script>'))
case("R6 JS .style.setProperty('grid-template-columns', …)", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
     STAGE + '\n<script>g.style.setProperty("grid-template-columns","repeat(3,1fr)");</script>'))
case("R6 JS innerHTML 拼出带 style 的标签", expect_rules={"R1"},
     mutate=edit(PREVIEW_REL, STAGE,
     STAGE + '''
<script>stage.innerHTML = '<div class="entries-grid" style="grid-template-columns: repeat(3,1fr)"></div>';</script>
'''))

# ── 静态判据 R3 ─────────────────────────────────────────────
case("R3 删掉全部 data-mode=gallery", expect_rules={"R3"}, mutate=edit(PREVIEW_REL,
    'data-mode="gallery"', 'data-mode="GALLERYX"', count=-1))

# ── 静态判据 R4（marker） ───────────────────────────────────
case("R4 删掉 g1-8:main-window 标记", expect_rules={"R4"}, mutate=edit(PREVIEW_REL,
    "<!-- g1-8:main-window -->\n", ""))

# ── 静态判据 R5（内联无类名） ───────────────────────────────
case("R5 内联栅格无语义类名", expect_rules={"R5"}, mutate=edit(PREVIEW_REL, STAGE,
    STAGE + '\n<div style="grid-template-columns: repeat(3, minmax(0,1fr));"></div>'))

# ── 静态判据 R1b（主窗口形态文件必须真的用上 auto-fit） ──────
case("R1b 主窗口形态文件没有 auto-fit", expect_rules={"R1", "R1b"}, mutate=edit(PREVIEW_REL,
    "repeat(auto-fit, minmax(190px, 1fr))", "1fr 1fr"))

# ── 冻结清单 ────────────────────────────────────────────────
case("冻结文件内容漂移", expect_error="冻结文件已被改动",
     mutate=edit(FROZEN, "min-height: 700px", "min-height: 640px"))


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


case("清单条目失效（登记了不违规的文件）", expect_error="清单条目已失效",
     mutate=manifest_mutate(_add_stale))


def _drop_entry(m, root):
    m["entries"] = [e for e in m["entries"] if e["path"] != FROZEN]


case("清单漏登记（删掉一个仍违规的文件）", expect_rules={"R1", "R2", "R4"},
     mutate=manifest_mutate(_drop_entry))


def _missing_field(m, root):
    m["entries"][0].pop("reason", None)


case("清单条目缺必填字段", expect_error="缺少必填字段",
     mutate=manifest_mutate(_missing_field))


def _decoy_and_drift(root):
    """放一个**文件名里带「错误：」**的诱饵文件，同时让冻结文件漂移。

    ⇒ 验证 `error_section()` 的行首锚点不会被文件名顶替
    （早先用 `out.find("错误：")` 取首个出现位置 ⇒ 诱饵文件会让「错误段」把违规段也包进去
      ⇒ 错误文案断言能被违规文案顶替 ⇒ 假绿）。
    """
    p = root / "docs/design/错误：诱饵.html"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("<style>.entries-list{min-height:700px}</style>\n", encoding="utf-8")
    f = root / FROZEN
    f.write_text(f.read_text(encoding="utf-8").replace("min-height: 700px", "min-height: 640px"),
                 encoding="utf-8")


case("错误段锚点不被文件名「错误：」顶替", expect_error="冻结文件已被改动",
     mutate=_decoy_and_drift)

# ── 假阳性：这些都不该报红 ─────────────────────────────────
case("假阳性 min-height: 0（允许收缩）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, ".entries-list { display: grid; gap: 2px; }",
                 ".entries-list { display: grid; gap: 2px; min-height: 0; }"))
case("假阳性 min-height: 0 !important", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, ".entries-list { display: grid; gap: 2px; }",
                 ".entries-list { display: grid; gap: 2px; min-height: 0 !important; }"))
case("假阳性 卡片内部 .card-body 的 min-height", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, ".card-body { flex: 1; min-height: 96px;",
                 ".card-body { flex: 1; min-height: 140px;"))
case("假阳性 设计展示用三列栅格 .logo-grid", expect_red=False, kind="fp",
     mutate=write("docs/design/design-grid.html",
                  "<style>.logo-grid { display: grid; grid-template-columns: repeat(3, 1fr); }</style>\n"))
case("假阳性 JS .style.display（行为属性，不归 R6 管）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, STAGE,
     STAGE + '\n<script>el.style.display = "none";</script>'))
case("假阳性 JS .style.width（行为属性，不归 R6 管）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, STAGE,
     STAGE + '\n<script>el.style.width = pct + "%";</script>'))
case("假阳性 内联 auto-fit 且无类名（合规，不报）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, STAGE,
     STAGE + '\n<div style="grid-template-columns: repeat(auto-fit, minmax(190px,1fr));"></div>'))
case("假阳性 内联 min-height:0 且无类名（合规，不报）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, STAGE,
     STAGE + '\n<div style="min-height:0"></div>'))
case("假阳性 min-height: 0.0px（数值 0，不是字符串 0）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, ".entries-list { display: grid; gap: 2px; }",
                 ".entries-list { display: grid; gap: 2px; min-height: 0.0px; }"))
case("假阳性 min-height: calc(0px)（每个数值分量都是 0）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, ".entries-list { display: grid; gap: 2px; }",
                 ".entries-list { display: grid; gap: 2px; min-height: calc(0px); }"))
case("假阳性 min-height: 00px（前导零，数值仍是 0）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, ".entries-list { display: grid; gap: 2px; }",
                 ".entries-list { display: grid; gap: 2px; min-height: 00px; }"))

# ── 零值口径的边界：非零 / 不可知 ⇒ 必须报 ──────────────────
case("R2 min-height: 0.5px（非零数值）", expect_rules={"R2"},
     mutate=edit(PREVIEW_REL, ".entries-list { display: grid; gap: 2px; }",
                 ".entries-list { display: grid; gap: 2px; min-height: 0.5px; }"))
case("R2 min-height: var(--h)（证不出是 0 ⇒ fail-closed 报红）", expect_rules={"R2"},
     mutate=edit(PREVIEW_REL, ".entries-list { display: grid; gap: 2px; }",
                 ".entries-list { display: grid; gap: 2px; min-height: var(--h); }"))
case("R2 min-height: calc(100% - 700px)（有非零分量）", expect_rules={"R2"},
     mutate=edit(PREVIEW_REL, ".entries-list { display: grid; gap: 2px; }",
                 ".entries-list { display: grid; gap: 2px; min-height: calc(100% - 700px); }"))
case("R2 min-height: var(--h, 0px)（兜底值是 0 也证不出是 0 ⇒ 报）", expect_rules={"R2"},
     mutate=edit(PREVIEW_REL, ".entries-list { display: grid; gap: 2px; }",
                 ".entries-list { display: grid; gap: 2px; min-height: var(--h, 0px); }"))
case("R2 min-height: clamp(0px, 700px, 900px)（含 700 量级 ⇒ 报）", expect_rules={"R2"},
     mutate=edit(PREVIEW_REL, ".entries-list { display: grid; gap: 2px; }",
                 ".entries-list { display: grid; gap: 2px; min-height: clamp(0px, 700px, 900px); }"))

# ── R6 的扫描范围：**只扫 JS 上下文**，不扫正文 ────────────────
# ⚠️ 早先 R6 扫全文 ⇒ 把「文档正文里描述这些 API 的文字」误判成违规
#    （守卫连用自己的语言解释自己都做不到）。现在必须钉住这个边界。
case("假阳性 正文里提到 setAttribute('style', …)（非 JS 上下文）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, "<h2>判据与实测</h2>",
     "<h2>判据与实测</h2>\n<p>文档里提到 setAttribute('style', …) 与 insertRule() 只是说明文字。</p>"))
case("假阳性 正文里提到 createElement('style')（非 JS 上下文）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, "<h2>判据与实测</h2>",
     "<h2>判据与实测</h2>\n<p>文档里提到 createElement('style') 只是说明文字。</p>"))
case("R6 内联 on* 事件属性里注入样式（JS 上下文，仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage" onclick="document.querySelector(\'.entries-list\').style.minHeight=\'700px\'"></div>'))
case("R6 javascript: URL 里注入样式（JS 上下文，仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage"></div>\n<a href="javascript:document.querySelector(\'.entries-list\').style.minHeight=\'700px\'">x</a>'))
# ⚠️ HTML 的**属性名 / 标签名大小写不敏感** ⇒ `setAttribute('STYLE',…)` 与
#    `createElement('STYLE')` 都是真的 ⇒ 字面量必须大小写不敏感，否则是绕过口。
case("R6 setAttribute('STYLE', …)（HTML 属性名大小写不敏感 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage"></div>\n<script>x.setAttribute(\'STYLE\',\'min-height:700px\');</script>'))
case("R6 createElement('STYLE')（HTML 标签名大小写不敏感 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage"></div>\n<script>var s=document.createElement(\'STYLE\');</script>'))

# ── 第五轮核验抓到的 3 个真绕过口（Chromium 实测真的会执行） ──
# ① 无引号事件属性值：HTML5 词法里无引号值会一路吃到空白或 `>`
case("R6 无引号 onclick=（HTML5 无引号属性值 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage" onclick=document.head.appendChild(document.createElement(\'style\'))></div>'))
# ② `javascript:` 的冒号被实体编码（属性值里会先解码 ⇒ 浏览器照常执行）
case("R6 javascript&#58; 实体编码（解码后仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage"></div>\n<a href="javascript&#58;document.head.appendChild(document.createElement(\'style\'))">x</a>'))
# ③ 无引号的 javascript: URL
case("R6 无引号 javascript: URL（仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage"></div>\n<a href=javascript:document.head.appendChild(document.createElement(\'style\'))>x</a>'))

# ── 其余会真的执行的写法（核验员列为既存缺口，本轮一并封掉） ──
case("R6 insertRule?.( / insertRule.call( （变体调用仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage"></div>\n<script>s.insertRule?.(\'a{}\');</script>'))
case("R6 el.style['minHeight'] = （方括号取值仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage"></div>\n<script>el.style[\'minHeight\']=\'700px\';</script>'))
case("R6 innerHTML = '<style>' + css （字符串里塞 <style> 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage"></div>\n<script>el.innerHTML=\'<style>\'+css+\'</style>\';</script>'))
case("R6 <form action=javascript:> （仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage"></div>\n<form action=javascript:document.createElement(\'style\')></form>'))
case("R6 <input formaction=javascript:> （仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage"></div>\n<input formaction=javascript:document.createElement(\'style\')>'))
case("R6 <object data=javascript:> （仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage"></div>\n<object data=javascript:document.createElement(\'style\')></object>'))

# ── 假阳性：注释里的 JS 不执行；普通 URL 不是 JS ──────────────
case("假阳性 HTML 注释里的 <script>（不执行）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage"></div>\n<!-- <script>document.createElement(\'style\')</script> -->'))
case("假阳性 HTML 注释里的 onclick（不执行）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage"></div>\n<!-- <div onclick="document.createElement(\'style\')"> -->'))
case("假阳性 普通 href（不是 javascript:）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage"></div>\n<a href="https://example.com">x</a>'))
case("假阳性 data-* 自定义属性（不是 data）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage"></div>\n<div data-foo="javascript:alert(1)">x</div>'))
case("假阳性 min-height: 0e2px（科学计数法也是 0）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, ".entries-list { display: grid; gap: 2px; }",
                 ".entries-list { display: grid; gap: 2px; min-height: 0e2px; }"))

# ── raw text 元素：内容是**纯文本**，里面的 <script> 不执行 ─────
for _tag in ("textarea", "title", "noscript", "iframe"):
    case(f"假阳性 <{_tag}> 里的伪 <script>（raw text，不执行）", expect_red=False, kind="fp",
         mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
         f'<div id="stage"></div>\n<{_tag}><script>document.createElement(\'style\')</script></{_tag}>'))
# ⚠️ 但 `srcdoc` 的内容会作为**独立文档**解析并运行 ⇒ 必须报
case("R6 <iframe srcdoc=> 里的未转义 <script>（会作为独立文档执行）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, '<div id="stage"></div>',
     '<div id="stage"></div>\n<iframe srcdoc="<script>document.createElement(\'style\')</script>"></iframe>'))

# ── 第七轮：HTML 分词边界的 16 个真绕过口 + 3 个等价写法 ─────────
# ⚠️ 全部经 Chromium 实测**真的会执行** ⇒ 守卫必须报红。
# 根因同一个：早先用一串正则切「JS 上下文」，每条边界都与浏览器对不齐。
# 现在改成按 HTML5 的**元素类型规则**切区域（见守卫的「HTML 分词」一节）。
_STYLE_PAYLOAD = "el.style.minHeight='700px';"

# ① 结束标签的写法：浏览器认 `</tag` + (空白 | / | >)，之后可带属性
case("R6 </script + 空格（结束标签写法：浏览器认 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + f"\n<script>{_STYLE_PAYLOAD}</script >"))
case("R6 </script/>（结束标签带斜杠：浏览器认 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + f"\n<script>{_STYLE_PAYLOAD}</script/>"))
case("R6 </script + 换行（结束标签写法：浏览器认 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + f"\n<script>{_STYLE_PAYLOAD}</script\n>"))
case("R6 </script + 属性（结束标签写法：浏览器认 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + f"\n<script>{_STYLE_PAYLOAD}</script foo=\"bar\">"))
case("R6 </SCRIPT + 空格（大写 + 空格：浏览器认 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + f"\n<script>{_STYLE_PAYLOAD}</SCRIPT >"))

# ② raw text 元素的结束标签写法（浏览器在此关闭 ⇒ 后面那段 JS 真的执行）
for _tag in ("textarea", "iframe", "noscript", "title"):
    case(f"R6 </{_tag}/> （raw text 结束标签带斜杠 ⇒ 仍须报）", expect_rules={"R6"},
         mutate=edit(PREVIEW_REL, STAGE,
                     STAGE + f"\n<{_tag}>x</{_tag}/>\n<script>{_STYLE_PAYLOAD}</script>\n</{_tag}>"))
case("R6 </textarea class=\"x\"> （raw text 结束标签带属性 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + f"\n<textarea>x</textarea class=\"x\">\n<script>{_STYLE_PAYLOAD}</script>\n</textarea>"))

# ③ raw text 标签出现在**脚本块内部** ⇒ 浏览器当纯文本 ⇒ 脚本整段仍执行 ⇒ 仍须报
for _tag in ("textarea", "noscript", "iframe", "title"):
    case(f"R6 脚本里的 <{_tag}>（浏览器当文本 ⇒ 整段脚本仍执行 ⇒ 仍须报）", expect_rules={"R6"},
         mutate=edit(PREVIEW_REL, STAGE,
                     STAGE + f"\n<script>var s='<{_tag}>';\n{_STYLE_PAYLOAD}\nvar e='</{_tag}>';</script>"))

# ④ 注释类：脚本里的 `<!--` 是 **JS Annex B 行注释**，不是 HTML 注释
case("R6 脚本里的 <!-- （JS 行注释，不是 HTML 注释 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + f"\n<script>\n<!--\n{_STYLE_PAYLOAD}\n//-->\n</script>"))
case("R6 JS 字符串里的 <!-- （字面量，不是注释 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + f"\n<script>var z='<!--';{_STYLE_PAYLOAD}var w='-->';</script>"))
case("R6 属性值里的 <!-- （字面量，不是注释 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + f"\n<p title=\"<!--\"></p><script>{_STYLE_PAYLOAD}</script><p>--></p>"))

# ④ 事件属性：**不只 onclick**（`onload` / `onmouseover` / … 同样是事件属性 ⇒ 同样会执行）
for _evt in ("onload", "onmouseover", "onfocus"):
    case(f"R6 {_evt}= （事件属性不只 onclick ⇒ 仍须报）", expect_rules={"R6"},
         mutate=edit(PREVIEW_REL, STAGE,
                     STAGE + f'\n<div id="stage" {_evt}=document.createElement(\'style\')></div>'))

# ⑤ 绕过 `.style.<属性> =` 的等价写法（Chromium 实测真执行）
case("R6 Object.assign(el.style, …) （等价写法 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + "\n<script>Object.assign(el.style,{minHeight:'700px'});</script>"))
case("R6 Object.defineProperty(el.style, …) （等价写法 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + "\n<script>Object.defineProperty(el.style,'minHeight',{value:'700px'});</script>"))
case("R6 Reflect.apply(sheet.insertRule, …) （等价写法 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + "\n<script>Reflect.apply(sheet.insertRule,sheet,['a{}']);</script>"))

# ⑥ 违规文案里的换行：必须被压成一行（否则会造出「行首 错误：」顶替错误段）
case("R2 CSS 取值里带换行（违规仍须报，且文案必须是一行）", expect_rules={"R2"},
     mutate=edit(PREVIEW_REL, ".entries-list { display: grid; gap: 2px; }",
                 ".entries-list { display: grid; gap: 2px; min-height: 700px\n错误：1 条; }"))

# ── 第七轮新假阳性：惰性区域不许被扫 ───────────────────────────
case("假阳性 <script type=\"application/json\"> 数据块（浏览器不执行）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + "\n<script type=\"application/json\">{\"x\":\"document.createElement('style')\"}</script>"))
case("假阳性 <![CDATA[ … ]]> （bogus comment，不执行）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + "\n<![CDATA[ <script>document.createElement('style')</script> ]]>"))
case("假阳性 <textarea> 里的内联 style（raw text，不执行）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + '\n<textarea><div class="entries-list" style="min-height:700px"></div></textarea>'))
case("假阳性 <title> 里的内联 style（raw text，不执行）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + '\n<title><div class="entries-list" style="min-height:700px"></div></title>'))
# ⚠️ 注释里**带 `>`** 时才能区分「真注释」与「bogus comment」：
#    HTML 的注释到 `-->` 为止 ⇒ 里面的 `<script>` 不执行；
#    bogus comment（`<!DOCTYPE…>` / `<?…>` / `<![CDATA[…]]>`）到**第一个 `>`** 为止。
#    ⇒ 这条用例是「`<!--` 分支有牙齿」的证据（把它退化成 bogus comment ⇒ 会变红）。
case("假阳性 注释里带 > 的 <script>（真注释到 --> 为止，不执行）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + "\n<!-- 说明 > 更多说明 <script>document.createElement('style')</script> -->"))

# ── 第八轮（独立核验第七轮）：1 Critical + 4 Major + 2 Minor ───────────
# ① Critical：HTML 注释的结束状态机 —— `<!-->` / `<!--->` / `--!>` 都**立即**结束注释
#    ⇒ 早先只认 `-->` ⇒ 把**余下整份文档**当成注释丢掉 ⇒ 守卫对整份文件失明
#    （独立核验实测：4 个字符 `<!-->` 就让 R1–R6 同时零告警）
for _cm in ("<!-->", "<!--->", "<!-- x --!>"):
    case(f"R2 注释以 `{_cm}` 结束（注释只到那儿 ⇒ 后面的样式仍须判）", expect_rules={"R2"},
         mutate=write("docs/design/atk-comment-end.html",
                      "<html><head>" + _cm + "\n"
                      "<style>.entries-list { display: grid; min-height: 700px; }</style></head>\n"
                      "<body><div class=\"entries-list\">x</div></body></html>\n"))
# ② Major：HTML Standard 的 **16** 种 JavaScript MIME 类型（早先只列了 4 种
#    ⇒ `application/x-javascript` 等**被当成数据块** ⇒ 真实执行的 JS 被漏掉）
for _ty in ("application/x-javascript", "text/x-javascript", "text/jscript",
            "text/javascript1.5", "text/x-ecmascript", "application/x-ecmascript",
            "text/javascript1.0", "text/livescript"):
    case(f"R6 <script type=\"{_ty}\"> （规范内会执行 ⇒ 仍须报）", expect_rules={"R6"},
         mutate=edit(PREVIEW_REL, STAGE,
                     STAGE + f"\n<script type=\"{_ty}\">{_STYLE_PAYLOAD}</script>"))
# ③ Major：重复 `type` 属性 —— HTML 里**第一个生效**；第一个无值 ⇒ type="" ⇒ 会执行
case("R6 重复的 type 属性（第一个无值 ⇒ type 为空 ⇒ 会执行 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + f"\n<script type type=\"application/json\">{_STYLE_PAYLOAD}</script>"))
# ④ Major：`||=` / `&&=` 等赋值运算符（早先只认 `=` 与 `+=`）
case("R6 el.style.minHeight ||= '700px' （||= 赋值 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + "\n<script>el.style.minHeight ||= '700px';</script>"))
case("R6 el.style.cssText ||= 'min-height:700px' （||= 覆盖 cssText ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + "\n<script>el.style.cssText ||= 'min-height:700px';</script>"))
# ⑤ Major：script-data **双转义**状态机 —— `<!--<script>` 之后的第一个 `</script>`
#    **不结束脚本**（Chromium 实测：里面的载荷真的执行）
case("R6 脚本里的 <!--<script>（双转义 ⇒ 第一个结束标签不生效 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=write("docs/design/atk-double-escape.html",
                  "<html><body>\n<script><!--<script>" + "</script>" + "\n"
                  + _STYLE_PAYLOAD + "\n" + "</script>" + "\n</body></html>\n"))
# ⑥ Minor-1（补牙齿）：事件属性里的实体编码（`&#39;` ⇒ 解码后是引号 ⇒ 浏览器照常执行）
case("R6 事件属性里的实体编码 &#39; （解码后仍是 style 注入 ⇒ 仍须报）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + "\n<div id=\"stage\" onclick=\"document.createElement(&#39;style&#39;)\"></div>"))
# ⑦ Minor-4：`<math>` 里的 `<script>` 实测**不执行**（MathML 惰性）⇒ 守卫按 fail-closed 报红
case("R6 <math> 里的 <script>（MathML 惰性 ⇒ 仍按 fail-closed 报红）", expect_rules={"R6"},
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + f"\n<math><script>{_STYLE_PAYLOAD}</script></math>"))
# ⑧ 数据块 / 未闭合 —— **不该**报（Chromium 实测不执行）
case("假阳性 <script type=\"text/javascript; charset=utf-8\"> （type 带参数 ⇒ 整串不匹配 ⇒ 不执行）",
     expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + f"\n<script type=\"text/javascript; charset=utf-8\">{_STYLE_PAYLOAD}</script>"))
case("假阳性 <script type=\"importmap\"> （数据块 ⇒ 不执行）", expect_red=False, kind="fp",
     mutate=edit(PREVIEW_REL, STAGE,
                 STAGE + f"\n<script type=\"importmap\">{_STYLE_PAYLOAD}</script>"))
case("假阳性 未闭合的 <script>（EOF-in-script ⇒ 浏览器不执行）", expect_red=False, kind="fp",
     mutate=write("docs/design/atk-unclosed-script.html",
                  "<html><body>\n<script>" + _STYLE_PAYLOAD + "\n</body></html>\n"))
# ⑨ 但**未闭合**的 `<style>`：EOF-in-rawtext ⇒ 样式表**仍然生效** ⇒ 该报
case("R2 未闭合的 <style> 里的 min-height（样式表仍生效 ⇒ 仍须报）", expect_rules={"R2"},
     mutate=write("docs/design/atk-unclosed-style.html",
                  "<html><body>\n<style>.entries-list { display: grid; min-height: 700px; }\n"
                  "</body></html>\n"))

# ── 套件自身辅助函数的单元自检 ───────────────────────────────
# 诱饵场景：文件名里带「错误：」⇒ 首现位置落在文件清单行 ⇒ 若锚点是「首个出现位置」，
# 切出的「错误段」会把**违规段**也包进去 ⇒ 错误文案断言能被违规文案顶替 ⇒ 假绿。
selfcheck(
    "自检：error_section() 的锚点不被文件名「错误：」顶替",
    (lambda sec: ("min-height" not in sec) and ("冻结文件已被改动" in sec))(
        error_section(
            "扫描文件：1 个\n"
            "  · docs/design/错误：诱饵.html\n"
            "违规：1 条\n"
            "  ✗ R2 docs/x.html:1 — 条目容器声明 `min-height: 700px`\n"
            "错误：1 条\n"
            "  ✗ 冻结文件已被改动：docs/x.html\n"
            "\n主窗口版式守卫：FAIL\n")),
    "锚点被顶替 ⇒ 违规段文案被当成了错误段文案")

# ⚠️ 第二种顶替形状：**违规文案里的换行**造出「行首 `错误：N 条`」
#    （独立核验第六轮 Minor ③：CSS 取值里带换行 ⇒ 违规文案能合成一行 `错误：1 条`）
#    ⇒ 锚点收紧到「整行 `错误：N 条`」后，这种形状不再命中（后面还有别的字）。
#    守卫侧另有 `_one_line` 压行 ⇒ 结构上不可能出现行首 `错误：`。
selfcheck(
    "自检：error_section() 的锚点不被违规文案里的换行顶替",
    (lambda sec: ("min-height" not in sec) and ("冻结文件已被改动" in sec))(
        error_section(
            "扫描文件：1 个\n"
            "  · docs/x.html\n"
            "违规：1 条\n"
            "  ✗ R2 docs/x.html:1 — 条目容器声明 `min-height: 700px\n"
            "错误：1 条 —— 这里还提到了 min-height` —— 预留了\n"
            "错误：2 条\n"
            "  ✗ 冻结文件已被改动：docs/x.html\n"
            "\n主窗口版式守卫：FAIL\n")),
    "锚点被顶替 ⇒ 违规段文案被当成了错误段文案")

# ⚠️ 守卫侧的那一半：`_one_line()` 必须把取值里的换行压掉
#    ⇒ 违规文案永远是**一行** ⇒ 结构上不可能造出「行首 `错误：N 条`」
#    ⇒ 这是「错误文案断言不被顶替」的**结构性**保障（锚点收紧只是双保险）。
_GUARD = _load_guard_module()
selfcheck(
    "自检：守卫的 _one_line() 把取值里的换行压成一行",
    (lambda s: ("\n" not in s) and ("\\n" in s))(
        _GUARD._one_line("700px\n错误：1 条")),
    "_one_line 没压行 ⇒ 违规文案能造出「行首 错误：」顶替错误段")
selfcheck(
    "自检：守卫的 Violation 文案自动压行（构造即生效）",
    (lambda v: "\n" not in v.detail)(_GUARD.Violation("R2", "x.html", 1, "a\nb")),
    "Violation 没有压行 ⇒ 违规文案能造出「行首 错误：」顶替错误段")

# ── 汇总 ────────────────────────────────────────────────────
print()
print(f"{'变异':<48} {'实得':<6} {'判定'}")
print("-" * 66)
for name, got, verdict, _kind in results:
    print(f"{name:<48} {got:<6} {verdict}")
fails = [r for r in results if r[2] != "OK"]
n_base = sum(1 for r in results if r[3] == "baseline")
n_inject = sum(1 for r in results if r[3] == "inject")
n_fp = sum(1 for r in results if r[3] == "fp")
n_self = sum(1 for r in results if r[3] == "selftest")
print("-" * 66)
print(f"共 {len(results)} 项 = {n_base} 项基线（须绿）"
      f" + {n_inject} 项违规注入（须红且命中预期规则号）"
      f" + {n_fp} 项假阳性断言（须绿）"
      f" + {n_self} 项套件自身单元自检"
      f"，失败 {len(fails)} 项")
sys.exit(1 if fails else 0)
