#!/usr/bin/env python3
"""**硬门判定表 ↔ 证据 JSON** 的同步守卫（第三十六轮新增）。

⚠️ **它守的是什么**：`docs/design/stage1-ui-hard-gates.md` 里那张
   「六条硬门 × 两个候选」的判定表
   ⇒ **必须能由证据 JSON 现算出来** ⇒ 否则那张表会腐烂成散文
   （而散文里的「通过」没有任何东西支撑）。

⚠️ **它还守着「候选有没有进 CI」这件事的文档副本**（第四十轮新增）：
   「仓里有没有候选的 CI job」是**机器算得出来的**（直接看 .github/workflows/）
   ⇒ 文档里那些「有没有 CI job」的说法都只是**副本** ⇒ 由
   `scan_ci_status_claims()` 逐处与机器现状**双向对账**
   （job 存在 ⇒ 不许再说「没有」；job 不存在 ⇒ 不许说「已闭合」）
   ⇒ ⚠️ **这条守卫自己的失明面已如实登记**（见
     `docs/design/stage1-ui-shells.md` §8 第 26 条）⇒ 不夸大。

⚠️ **判定口径（唯一出处 = 本文件的 `derive_status`）**：
   · 任一检查 `fail` ⇒ ⛔
   · **没有任何检查 `pass`** ⇒ ⬜（**没测到 ≠ 没有**）
   · 有 `pass` 且有 `not_measured` ⇒ ⚠️
   · 全部 `pass` ⇒ ✅

⚠️ 另外三条：
   · 文档里**不许复述实测数字**（数字的唯一出处是 JSON）
   · 文档里提到的每个 check id **必须**存在于 JSON
   · **反向断言**：JSON 里的每个 check id **必须**在文档里出现
     ⇒ 否则「导致『部分』的那条未测项」会没有锚点 ⇒ 读者无法回溯判定依据
     ⇒ （第三十六轮独立核验 Medium 实测：`G4-SLINT-CJK-BASELINE` 曾**全文 0 命中**）

⚠️ **第四类：散文口径对账**（第三十六轮**第七轮独立核验 Info** 要求机器化）：
   · 第五～七轮被判「过度声明」的地方**全是散文里的能力声明**过期
     ⇒ 只守判定表的**状态记号**（上面三条）**抓不住**它们；
   · 现在把「判据层**实测**覆盖到哪」（**执行**判据现算，**不是**读源码猜）
     与文档里的措辞**双向**对账：
     能力为真 ⇒ 文档**必须**写出来；能力为假 ⇒ 文档**不许**这么写（否则＝过度声明）；
   · 外加四条：关键口径句必须存在 / 过度声明黑名单 /
     「候选进 CI」必须在 §5 登记 / 「见 `N`」指针必须指向真实存在的那一节。

用法：
    python3 Scripts/check-ui-hard-gates-doc.py
    python3 Scripts/check-ui-hard-gates-doc.py --self-test
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC = os.path.join(ROOT, "docs", "design", "stage1-ui-hard-gates.md")

#: **放行判定 ADR**（ID-V3-0012）—— 它的判定表**同样**必须能由证据 JSON 现算出来。
#: ⚠️ 为什么要有这一道（第三十九轮独立核验 Medium 实测）：
#:   守卫原先**只**对账 `stage1-ui-hard-gates.md` 那**一份** ⇒ ADR 里的
#:   **复制品**没有任何守卫覆盖 ⇒ 重采证据后它会**静默腐烂**
#:   （两份实测说法互相矛盾，而没有任何守卫会红 —— 本仓铁律）。
ADR = os.path.join(ROOT, "docs", "design", "stage1-release-adr.md")
EVIDENCE_DIR = os.path.join(ROOT, "docs", "design", "stage1-ui-hard-gates-evidence")

#: 硬门编号（**与总纲 `5.3 的六条一一对应**；顺序 = 文档表格里的顺序）。
GATE_MARKS = ["①", "②", "③", "④", "⑤", "⑥"]
#: 判定 → 文档里的记号。
STATUS_MARK = {"pass": "✅", "partial": "⚠️", "fail": "⛔", "not_measured": "⬜"}

CANDIDATES = ("tauri", "slint")
#: gate id → 门编号（JSON 里的 `gate` 字段用的是 G1…G6）。
GATE_IDS = ["G1", "G2", "G3", "G4", "G5", "G6"]

# —— 散文口径对账（第三十六轮**第七轮独立核验 Info** 要求机器化）——
# ⚠️ **为什么要加这一层**：第五～七轮被判**过度声明**的地方**全是散文里的能力声明**过期
#   ⇒ 只守判定表的**状态记号**（①～⑤）**抓不住**它们
#   ⇒ 这里加「**判据实测能力** ↔ **文档措辞**」的对账。
# ⚠️ **能力由代码现算，不是读源码猜**：每条能力都用**执行判据**的方式实测
#   （`judge_slint_motion` / `sibling_slint_sources`）⇒ 判据退化 ⇒ 本守卫当场报红。
#: 反引号（写成 \x60 是为了不跟 Markdown 的行内代码打架）
BT = chr(96)
COLLECTOR = os.path.join(ROOT, "Scripts", "collect-ui-hard-gates.py")
SLINT_MAIN = os.path.join(
    ROOT, "apps", "ui-candidates", "clipmemory-ui-slint", "ui", "app.slint"
)

#: 能力 → 文档**必须**写出的措辞（能力为假 ⇒ 文档**不许**写 ⇒ 过度声明）。
#: ⚠️ **按章节**对账（第八轮独立核验 Low 实测）：措辞必须出现在**能力声明的权威处**
#:    （§3.1）⇒ 只看「全文有没有」的话，把 §3.1 自己改弱、而 §3 那处措辞还在 ⇒ **漏网**。
CAPABILITY_SECTION = "3.1"
CAPABILITY_CLAIMS = (
    {
        "id": "COVERS-SUBDIRECTORY",
        "capability": "covers_subdirectory",
        "phrase": "含子目录",
        "why": "第七轮独立核验 Medium 实测：只扫顶层 ⇒ 子目录里的动画看不见 ⇒ 判据假绿且可达。",
    },
    {
        "id": "REJECTS-SIBLING-ANIMATION",
        "capability": "rejects_sibling_animation",
        "phrase": "一律拒",
        "why": "第六轮独立核验第 7 类实测：别的 .slint 里的动画必须一律拒（保守规则）。",
    },
    {
        "id": "REJECTS-OUTSIDE-ANIMATION",
        "capability": "rejects_outside_animation",
        "phrase": "任意被动画属性",
        "why": "第五～六轮独立核验 Medium 实测：分支之外的动画照播；被动画属性不只 opacity。",
    },
)

#: §3.1 里**必须**出现的关键口径（**按章节**检查 ⇒ 只写在别处不算数）。
#: ⚠️ **为什么要单列**：这几句**没有能力位**（不是「判据实测覆盖到哪」），
#:    但它们**必须写在权威处** ⇒ 只做「全文存在性」的话，把 §3.1 里的删掉而别处还留着 ⇒ 漏网
#:    （第九轮独立核验 Low 实测）。
SECTION_REQUIRED = (
    ("覆盖范围", "§3.1 必须显式登记判据的覆盖范围（管到哪里、不管哪里）。"),
)

#: 文档**必须**写出的关键口径句（删掉任一句 ⇒ 守卫报红）。
PROSE_REQUIRED = (
    ("完备性不可由枚举证明", "收口口径：判据是文本级代理 ⇒ 完备性不可由枚举证明 ⇒ 收口靠流程。"),
    ("候选进 CI", "收口条件：「判据 + 编译器两道」成立的前提是候选真被编译 ⇒ 候选必须进 CI。"),
    ("覆盖范围", "必须显式登记判据的覆盖范围（管到哪里、不管哪里）。"),
    ("残余失明区", "必须显式登记残余失明区。"),
)

#: 过度声明黑名单（前几轮核验**实际抓到**的形状）⇒ 出现即报红。
PROSE_FORBIDDEN = (
    (
        re.compile(r"任何(?:新)?形态都骗不过它"),
        "过度声明：判据是文本级代理 ⇒ 任何新形态都可能骗过它。",
    ),
    (
        re.compile(r"完备性可由枚举证明"),
        "过度声明：完备性**不可**由枚举证明（第六轮 Medium 的教训）。",
    ),
    (
        re.compile(r"判据(?:层)?(?:与|和)编译器[\s*]*两?道[\s*]*⇒[\s*]*不可达"),
        "过度声明：「判据 + 编译器两道 ⇒ 不可达」已被第六轮实测推翻（合法形态编译器救不了）。",
    ),
    # ⚠️ **句式规则**（第八轮独立核验 Low 实测：字面量黑名单**换套说法就漏**）
    #   ⇒ 抓「**能识别/覆盖 全部形态**」这类**同义**过度声明。
    #   ⇒ 「动画(?!机制)」：不误伤 §6 那句「覆盖了全部动画机制」（那是**已实测**的结论）。
    (
        re.compile(
            r"(识别|覆盖|判定|抓住|抓到|兜住)[^。\n]{0,8}"
            r"(全部|所有|一切|任何)[^。\n]{0,12}(形态|情况|动画(?!机制))"
        ),
        "**句式级**过度声明：「能识别/覆盖 全部形态」⇒ 完备性不可由枚举证明。",
    ),
    (
        re.compile(
            r"(全部|所有|一切|任何)[^。\n]{0,12}"
            r"(形态|情况|动画(?!机制))[^。\n]{0,8}骗不过"
        ),
        "**句式级**过度声明：「任何形态都骗不过它」⇒ 完备性不可由枚举证明。",
    ),
)


def newest_evidence() -> str:
    if not os.path.isdir(EVIDENCE_DIR):
        return ""
    files = sorted(
        name for name in os.listdir(EVIDENCE_DIR) if name.endswith("-hard-gates.json")
    )
    if not files:
        return ""
    return os.path.join(EVIDENCE_DIR, files[-1])


def derive_status(checks: list[dict], gate: str, candidate: str) -> str:
    """**由证据现算判定**（唯一口径）。"""
    relevant = [
        c
        for c in checks
        if c.get("gate") == gate and c.get("candidate") == candidate
    ]
    if not relevant:
        return "not_measured"
    statuses = {c.get("status") for c in relevant}
    if "fail" in statuses:
        return "fail"
    if "pass" not in statuses:
        return "not_measured"
    if "not_measured" in statuses:
        return "partial"
    return "pass"


def parse_doc_table(doc_text: str) -> dict:
    """从文档的判定表里读出「门编号 → {候选: 记号}」。"""
    out: dict = {}
    for line in doc_text.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4:
            continue
        if cells[0] not in GATE_MARKS:
            continue
        marks = {}
        for candidate, cell in zip(CANDIDATES, cells[2:4]):
            for status, mark in STATUS_MARK.items():
                if mark in cell:
                    marks[candidate] = status
                    break
        out[cells[0]] = marks
    return out


def load_collector():
    """加载采集器模块（**执行**它的判据 ⇒ 覆盖范围由代码现算，不是读源码猜）。"""
    import importlib.util

    spec = importlib.util.spec_from_file_location("cm3_collect_ui_hard_gates", COLLECTOR)
    module = importlib.util.module_from_spec(spec)
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True  # ⚠️ 别在仓内留 __pycache__
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


def derive_capabilities(collector) -> dict:
    """**执行**判据 ⇒ 现算「判据层实际覆盖到哪」。

    ⚠️ **每条能力都用真实载荷实测**（不是读源码猜）：
       判据退化（回归）⇒ 这里的能力位会翻 ⇒ 文档里的过度声明当场被抓。
    """
    with open(SLINT_MAIN, encoding="utf-8") as handle:
        main_src = handle.read()
    caps: dict = {}

    # ① sibling 枚举**是否递归**（根因在**枚举层**：扫不到 ⇒ 动画看不见 ⇒ 假绿）
    work = tempfile.mkdtemp(prefix="cm3-prose-cap-")
    try:
        os.makedirs(os.path.join(work, "ui", "widgets"))
        with open(os.path.join(work, "ui", "app.slint"), "w", encoding="utf-8") as handle:
            handle.write(main_src)
        with open(
            os.path.join(work, "ui", "widgets", "extra.slint"), "w", encoding="utf-8"
        ) as handle:
            handle.write(collector.MOTION_SIBLING_FILE)
        found = collector.sibling_slint_sources(
            work, os.path.join(work, "ui", "app.slint")
        )
        caps["covers_subdirectory"] = "ui/widgets/extra.slint" in found
    finally:
        shutil.rmtree(work, ignore_errors=True)

    # ② 别的 .slint 里有动画 ⇒ 判据必须拒（**保守规则**）
    caps["rejects_sibling_animation"] = not collector.judge_slint_motion(
        main_src, {"extra.slint": collector.MOTION_SIBLING_FILE}
    )["passed"]

    # ③ 分支之外、**任意被动画属性**的动画 ⇒ 判据必须拒
    #    ⚠️ 锚点不唯一 ⇒ **能力不可实测** ⇒ 抛错（上层 fail-closed），
    #       **不**当成「能力为假」（那会误报成过度声明）。
    if main_src.count(collector.MOTION_OUTSIDE_ANCHOR) != 1:
        raise RuntimeError(
            "「分支之外的动画」锚点在 app.slint 里不唯一 ⇒ 覆盖能力无法实测"
        )
    outside = main_src.replace(
        collector.MOTION_OUTSIDE_ANCHOR,
        collector.MOTION_OUTSIDE_ANCHOR + "\n" + collector.motion_outside_block("background"),
    )
    caps["rejects_outside_animation"] = not collector.judge_slint_motion(outside, {})["passed"]

    # ④ 对照组：原样源码必须判通过
    #    （否则「判据把合法动画也拒了」⇒ 文档里关于判据的全部口径都不再有效）
    caps["control_passes"] = bool(collector.judge_slint_motion(main_src, {})["passed"])
    return caps


def collector_wiring_ok(source: str) -> tuple[bool, str]:
    """**接线断言**（AST 级）：采集器必须真的把 sibling 集合喂给判据。

    ⚠️ **为什么必须单独断言**：能力探针测的是 `sibling_slint_sources()` **这个函数**
       ⇒ 若采集器**不再调用**它、或不再把结果**传给判据**
       ⇒ 能力位仍为真 ⇒ **守卫自己假绿**（第七轮独立核验正是靠**端到端**
       才发现这一层：「不是只在自测里手动传参」）。
    """
    import ast

    tree = ast.parse(source)
    assigned: set = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            if getattr(node.value.func, "id", "") == "sibling_slint_sources":
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        assigned.add(target.id)
    fed = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "judge_slint_motion":
            for arg in node.args[1:]:
                if isinstance(arg, ast.Name) and arg.id in assigned:
                    fed = True
            for keyword in node.keywords:
                if (
                    keyword.arg == "sibling_sources"
                    and isinstance(keyword.value, ast.Name)
                    and keyword.value.id in assigned
                ):
                    fed = True
    if fed:
        return True, "sibling 集合已喂给判据"
    return False, "采集器**没有**把 sibling 集合喂给判据"


def section_map(doc_text: str) -> dict:
    """`## N.` / `### N.M` → 那一节的正文（到下一个同级或更高级标题为止）。

    ⚠️ **要收 `###` 子节**：能力声明的权威处是 **§3.1**（`###` 级）
    ⇒ 只收 `##` 的话，`sections["3.1"]` 取不到 ⇒ 按章节对账会**永远**报漂移。
    """
    out: dict = {}
    marks = list(re.finditer(r"^#{2,3}\s*(\d+(?:\.\d+)?)[.\s]", doc_text, re.M))
    for index, mark in enumerate(marks):
        start = mark.end()
        end = marks[index + 1].start() if index + 1 < len(marks) else len(doc_text)
        out[mark.group(1)] = doc_text[start:end]
    return out


#: 候选 CI job 的 **job id**（唯一口径）。
CANDIDATE_CI_JOB_ID = "ui-candidates"

#: 该 job 里必须**同时**出现的两件事（⇒ 删掉 job、或删掉其中任一步 ⇒ 判为「没有」）。
CANDIDATE_CI_JOB_MARKERS = ("cargo build --locked", "check-ui-candidates-parity.py")


def _workflow_job_block(text: str, job_id: str) -> str:
    """从 workflow 文本里抠出某个 job 的整块（**纯文本解析** ⇒ 不依赖 PyYAML）。

    ⚠️ **为什么要抠块而不是全文件搜子串**（第四十轮独立核验 High-1 实测）：
       全文件搜 ⇒ **删掉整个候选 job 之后仍然命中**（同一个文件里还有别的 job
       提到同样的脚本名）⇒ 闸门在**反向方向上是假的** ⇒ 文档里
       「说反了就报红」这句承诺不成立。
       ⇒ 现在只看**那个 job 自己的块** ⇒ 删掉它 ⇒ 立刻判为「没有」。
    """
    head = re.compile(r'^  "?' + re.escape(job_id) + r'"?:[ \t]*$')
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if head.match(line):
            start = index
            break
    if start is None:
        return ""
    out = []
    for line in lines[start + 1:]:
        if not line.strip():
            out.append(line)
            continue
        if not line.startswith(" "):
            break
        if re.match(r"^  [^ \t#]", line):
            break
        out.append(line)
    return chr(10).join(out)


def _workflow_job_run_lines(text: str, job_id: str) -> list[str]:
    """抠出某个 job 里**真正会被 shell 执行到的命令行**。

    ⚠️ **为什么必须剔掉注释**（第四十轮独立核验 M-2 实测）：
       原判据是「marker 字符串出现在这个 job 的**任何一行**」
       ⇒ 把两个步骤**注释掉**（行还在）也判为「有该 job」
       ⇒ 那个 job 在 CI 上**什么都不做而且必绿** ⇒ 闸门**假绿**。
       ⇒ 现在只看 **run: 的命令内容**：跳过注释行、跳过
       **name: / uses: / with: / if: / env: 这些元字段**。
       ⇒ 「注释里留着旧命令」这种编辑形态**不再**算「有这个 job」。
    """
    block = _workflow_job_block(text, job_id)
    if not block:
        return []
    out: list[str] = []
    run_indent = None
    for raw in block.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip())
        if run_indent is not None and indent <= run_indent:
            run_indent = None
        matched = re.match(r"^(-?\s*)run\s*:(.*)$", stripped)
        if matched:
            rest = matched.group(2).strip()
            if rest and rest not in ("|", ">", "|-", ">-", "|+", ">+"):
                out.append(rest)
            run_indent = indent
            continue
        if run_indent is not None:
            out.append(stripped)
    return out


def candidate_ci_job_exists(root: str = ROOT) -> bool:
    """仓里**有没有**候选的 CI job（⇒ 决定「候选进 CI」这道闸是否闭合）。

    ⚠️ **这是本仓关于「候选进 CI」这件事的**唯一**机器口径**：
       文档里那些「有没有 CI job」的说法都只是**副本** ⇒ 由
       scan_ci_status_claims() 逐处与本函数对账
       （第四十轮实测的病：CI job 加上了，**多处**副本仍在说「没有」
         ⇒ **没有任何守卫会红**）。

    ⚠️ **判定必须是 job 级的**（第四十轮独立核验 High-1 实测）：
       早先的实现是「整个 workflow 文件里搜任意 needle 子串」的 OR 集合 ⇒
       **删掉整个候选 job 之后仍然命中**（同文件里还有守卫 job 的
       collect-ui-hard-gates）⇒ 闸门在**反向方向上是假的**。
       ⇒ 现在要求：**存在一个 id 为 ui-candidates 的 job，且它的
       **run: 命令行**里同时出现「构建候选」与「跑同链路对比」**
       ⇒ 删掉 job / 改名 / 删掉任一步 / **把步骤注释掉** ⇒ 立刻判为「没有」
       （第四十轮独立核验 M-2 实测：只做「块内任意行子串匹配」时，
        注释掉的步骤仍会被算成「有该 job」⇒ 那个 job 在 CI 上什么都不做且必绿
        ⇒ 闸门假绿）。
    """
    wf_dir = os.path.join(root, ".github", "workflows")
    if not os.path.isdir(wf_dir):
        return False
    for name in sorted(os.listdir(wf_dir)):
        if not name.endswith((".yml", ".yaml")):
            continue
        try:
            with open(os.path.join(wf_dir, name), encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            continue
        run_lines = _workflow_job_run_lines(text, CANDIDATE_CI_JOB_ID)
        if not run_lines:
            continue
        # ⚠️ **只认 run: 里真正会被执行的命令行**（第四十轮独立核验 M-2 的修法）
        #   ⇒ 注释掉步骤 ≠ 步骤还在 ⇒ 判为「没有该 job」⇒ 不会假绿。
        command_text = chr(10).join(run_lines)
        if all(marker in command_text for marker in CANDIDATE_CI_JOB_MARKERS):
            return True
    return False


#: **「候选 / 守卫还没进 CI」**这类断言的**陈旧措辞**（**发现式**：全仓扫）。
#:
#: ⚠️ **只收高信号的措辞**（每条都带「CI job」上下文）⇒ 误报面小；
#:    措辞更泛的那批（见 STALE_CI_CLAIMS_LOCAL）**只查指定文件**。
STALE_CI_CLAIMS = (
    "没有自己的 CI job",
    "没有候选的 CI job",
    "没有 CI job",
    "尚未加那个 job",
    "本轮未加",
)

#: 措辞太泛 ⇒ **只**在 CI_STATUS_FILES 里查（全仓扫会误报别的意思）。
STALE_CI_CLAIMS_LOCAL = (
    "从未在 CI 里跑过",
    "从未在 CI 跑过",
    "一次都没在 CI 里跑过",
    "只靠本地构建",
    "尚未闭合",
    "目前只在本地跑过",
)

#: 带着「候选进 CI」这件事的文件（= 收窄扫描的域）。
CI_STATUS_FILES = (
    "AGENTS.md",
    "apps/ui-candidates/Cargo.toml",
    "docs/design/stage1-ui-hard-gates.md",
    "docs/design/stage0-support-matrix.md",
    "docs/design/stage1-ui-shells.md",
    "docs/design/stage1-release-adr.md",
)

#: 闭合标记。**唯一**被机器校验的地方是 §3.1；其余副本只**指向**它
#: （本仓铁律：同一事实多处复述 ⇒ 只有机器校验的那一处是契约值）。
CI_CLOSED_MARKER = "候选进 CI 已闭合"

#: 扫描域：哪些后缀算「文档副本」。
CI_SCAN_SUFFIXES = (".md", ".toml")

#: 扫描时跳过的目录（.workbuddy 是入库的 agent 记忆目录 ⇒ 散文不受管辖）。
CI_SCAN_SKIP_DIRS = frozenset({".git", "target", "node_modules", ".workbuddy"})

#: 被守文档（相对仓库根）—— 闭合标记的**唯一**权威处。
DOC_REL = os.path.relpath(DOC, ROOT).replace(os.sep, "/")

#: 「还没进 CI」的**断言形状**（正则 ⇒ 覆盖各种说法，**不靠固定词表**）。
#:
#: ⚠️ **为什么不用固定词表**（第四十轮独立核验 High-2 实测）：
#:    固定词表 ⇒ 「候选尚未有 CI job」「CI job 还没有加」「守卫没有进 CI」
#:    这类**同义改写**全部漏报（实测 5 个变体全漏）⇒ 副本腐烂照样没人发现。
#:    ⇒ 改成**形状匹配**：同一句内「否定词」与「CI 语境词」相邻（距离受限）。
#:
#: ⚠️ **距离受限是刻意的**：「候选不在主仓 workspace 覆盖范围内（但走自己的 CI job）」
#:    是**两件不同的事**同句 ⇒ 距离一远就不该判红。
_NL = chr(10)
#: **否定词**：**裸「没」也收**（第四十轮独立核验 H-1 实测：「两个候选**都没接进 CI**」
#:   里没有「没有 / 还没」这类词 ⇒ 旧表漏报）⇒ 但排除「没什么 / 没问题」这类
#:   **根本不是断言**的用法。
_STALE_NEG = (
    "(?:没有|未|还没|尚未|仍无|尚|待加|缺"
    "|没(?!什么|问题|关系|影响|必要|区别|关|用))"
)
#: **CI 语境词**：描述「参与 CI」这件事的**动作 / 名物**。
#:   「上 CI」「接 CI」「接入 CI」也收（同上实测的另两处漏报）。
_STALE_CI = (
    "(?:CI[ \t]*job|候选[ \t]*job|进[ \t]*CI|接到[ \t]*CI"
    "|接线进[ \t]*CI|接入[ \t]*CI|上[ \t]*CI|接[ \t]*CI"
    "|在[ \t]*CI[ \t]*里跑|在[ \t]*CI[ \t]*跑|没进[ \t]*CI)"
)
#: **CI 位置词**：「CI 里 / 中 / 上」⇒ 指**在 CI 里的那个位置**（≠「在 CI 里跑」）。
_CI_LOCATION = "CI[ \t]*(?:里|中|上|内|当中)"
#: ⚠️ **「不再」豁免在两条路径上对称**（第四十轮独立核验 Info-2 实测）：
#:    固定词表那条路径早就豁免「不再」⇒ 形状这条路径若不豁免
#:    ⇒「不再没有 CI job」这类**双重否定**被误当成陈旧断言。
STALE_CI_ASSERTION = re.compile(
    "(?<!不再)" + _STALE_NEG + "[^。；" + _NL + "]{0,20}" + _STALE_CI
    + "|"
    + _STALE_CI + "[^。；" + _NL + "]{0,20}" + "(?<!不再)" + _STALE_NEG
    + "|"
    + "(?<!不再)(?:不进|不在|没进)[^。；" + _NL + "]{0,6}CI"
)
#: **第二条规则（窄）**：句子里把候选**放在 CI 的位置**上说
#:   （⇒「CI 里还没有候选的位置」这类**主语带「的」**的说法）。
#:   ⚠️ **为什么单列**：主语规则刻意放过「候选**的** X」（那是**子项**，不是候选本身）
#:     ⇒ 而「CI 里还没有候选的位置」里的「候选的」指的是**位置**⇒ 得另有一条。
#:   ⚠️ **它为什么不会误伤真话**：「候选侧那几个数仍未在 CI 里校验」——
#:     那句里「CI 里」后面**没有**候选（主语在前）⇒ 这条窄规则**不成立**⇒ 放过。
_SLOT_SUBJECT = re.compile(_CI_LOCATION + "[^。；" + _NL + "]{0,12}候选")
STALE_CI_ASSERTION_LOCATION = re.compile(
    "(?<!不再)" + _CI_LOCATION + "[^。；" + _NL + "]{0,20}" + _STALE_NEG
    + "|"
    + "(?<!不再)" + _STALE_NEG + "[^。；" + _NL + "]{0,20}" + _CI_LOCATION
)


#: **主语**：只有「候选」或「这些守卫」相关的句子才归这条断言管。
#:
#: ⚠️ **为什么要有主语**（第四十轮独立核验 High-2 实测）：全仓试跑时，
#:    「退出码自测的 **Swift 部分暂未进 CI**」这类**别的**东西会被误伤
#:    ⇒ 断言必须**限定主语**，否则守卫就成了「到处报错」。
#: **主语正则**：必须是「候选 / 守卫**本身**」。
#:
#: ⚠️ **为什么「候选的 X」不算主语**（第四十轮独立核验 High-2 的误报实测）：
#:    「候选的 **fmt / clippy 不在 CI**」是**真话**（子项的 CI 覆盖 ≠ 候选 job 的存在）
#:    ⇒ 若把「候选的」也算主语 ⇒ 守卫会把**真话**判成腐烂 ⇒ 规则就废了。
#:    ⇒ 故：主语后面**不能紧跟「的」**（那说明说的是它的某个子项）。
_STALE_SUBJECT = re.compile(
    r"候选(?!\**的)|守卫(?!\**的)|CI[ \t]*job|候选[ \t]*job"
    r"|check-ui-hard-gates|collect-ui-hard-gates"
    r"|check-slint-motion-reachability|check-ui-token-uniqueness|parity"
)


#: **执行状态的说法**（「从未跑过」「还没执行过」「被观察跑过」）
#:   ⇒ 它们说的是「job 存在但**没跑过**」，**不是**「job 不存在」⇒ 属于**另一件事**。
#:
#: ⚠️ **为什么必须分开**（第四十轮实测）：形状规则只看「否定词 + CI 词」⇒
#:   「候选那两个流水线 job **从未**在 GitHub 上被观察跑过」这种**真话**
#:   （job 确实在 workflow 里，只是从没在 runner 上执行过）
#:   会被当成陈旧断言 ⇒ ⇒ **连自己写的诚实登记都会被守卫打回来**。
#:
#: ⚠️ **是「摘掉」而不是「整行放过」**（第四十轮牙齿电池实测）：
#:   整行放过 ⇒ 「这两个守卫**尚未接线进 CI**（候选也仍无自己的 CI job）
#:   ⇒ 全部只在本地**跑过**」这种**存在性断言**被一起放过 ⇒ 闸门漏网。
#:   ⇒ 现在只把**执行状态那半句**摘掉，剩下半句照样判红。
#:   ⚠️ **窗口遇到逗号 / 括号就停**（第四十轮第二轮独立核验 N-1 实测）：
#:     原来的窗口会把「候选没自己的 CI job，只在本地跑过。」整段吞掉
#:     ⇒ **存在性断言被一起放过**（说「没有 CI job」而不报红）
#:     ⇒ 现在**逗号与括号是硬边界** ⇒ 两件不同的事不会被合并成一件事。
#:   ⚠️ **常见连接词也是硬边界**（第三轮独立核验 P-1 实测）：
#:     「候选没有 CI job **也**没跑过。」这种**无标点**的写法
#:     ⇒ 整段会被摘掉 ⇒ 存在性断言漏网 ⇒ 连接词（而/但/却/且/则/也）一并挡住。
#:   ⚠️ **硬边界字符集**（第四十轮第四轮独立核验 P-1' 实测 ⇒ 逐个补齐）：
#:     标点（：—…/）与「都」原先**不在**边界里 ⇒ 「候选没有 CI job：只在本地跑过。」
#:     这类会被一起摘掉 ⇒ 存在性断言漏网 ⇒ 现在**全部**当硬边界。
_EXECUTION_PHRASE = re.compile(
    "(?:从未|未曾|还没|尚未|没|未)"
    "[^。；" + chr(10) + "，、（()而但却且则也都：—…/]{0,16}"
    "(?:跑过|执行过|被观察|运行过)"
)


def _stale_ci_assertion(line: str) -> bool:
    """这句是不是在断言「**还没进 CI**」（形状匹配 ⇒ 不依赖固定词表）。

    ⚠️ **划掉的历史记录不算**（本仓 §8 用 ~~…~~ 记已关闭项）
    ⇒ 那不是「现况断言」⇒ 不该报红。
    """
    if "~~" in line:
        return False
    text = _strip_quoted(line)
    # ⚠️ **先把「执行状态」那半句摘掉**（⇒ 剩下的存在性断言照样会被抓）
    text = _EXECUTION_PHRASE.sub("", text)
    slot = _SLOT_SUBJECT.search(text)
    if _STALE_SUBJECT.search(text) is None and slot is None:
        return False
    if STALE_CI_ASSERTION.search(text) is not None:
        return True
    # —— 第二条规则（窄）：只有在**真的把候选放在 CI 的位置上说**时才生效 ——
    if slot is not None and STALE_CI_ASSERTION_LOCATION.search(text) is not None:
        return True
    return False


def _iter_scan_files(root: str):
    """扫域内所有候选文档（**发现式** ⇒ 新增副本自动被覆盖）。"""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in CI_SCAN_SKIP_DIRS)
        for name in sorted(filenames):
            if name.endswith(CI_SCAN_SUFFIXES):
                yield os.path.join(dirpath, name)


def _read_lines(path: str):
    """读出来是行列表；**读不出来返回 None**（不许静默跳过 ⇒ fail-closed）。"""
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return None


#: **引文**（本仓用「…」引措辞）⇒ 引文里的触发短语是**引用**，不是断言。
_QUOTED = re.compile(r"「[^」]*」")


def _strip_quoted(line: str) -> str:
    """把「…」引文剥掉（⇒ 引文里的触发短语不算断言）。"""
    return _QUOTED.sub("", line)


def _hit_claim(line: str, claim: str) -> bool:
    """这句里有没有**正面的陈旧断言**。

    ⚠️ **否定式不算**（「不再只靠本地构建」是**正确**的说法 ⇒ 不该报红）
    ⇒ 只认正面断言；否定回顾断言「不再」直接豁免。

    ⚠️ **执行状态的说法也豁免**（第四十轮第二轮独立核验 N-5 实测）：
       「候选从未在 CI 里跑过」说的是「job 存在但**没跑过**」
       ⇒ 不是「job 不存在」⇒ 不该报红 ⇒ 与形状路径**保持一致**。
    """
    if _EXECUTION_PHRASE.search(line) is not None:
        return False
    return re.search(r"(?<!不再)" + re.escape(claim), line) is not None


def scan_ci_status_claims(root: str = ROOT, require_all_files: bool = False) -> list[str]:
    """**「候选有没有进 CI」这件事的副本 ↔ 机器算出来的现状**，逐处对账。

    ⚠️ **为什么要它**（第四十轮实测的病）：本仓铁律「同一事实多处复述 ⇒
       只有机器校验的那一处是契约值 ⇒ 其余复述处只指向它」。
       「仓里有没有候选的 CI job」**机器算得出来**（直接看 .github/workflows/）⇒
       文档里那些手写副本一旦与它不一致 ⇒ 副本腐烂**且没有任何守卫会红**
       （第四十轮真的腐烂了一次：CI job 加上了，**多处**副本还在说「没有」）。
       ⇒ 这里做**发现式**扫描：全仓找陈旧措辞，**逐行报出来**（带文件与行号）。

    ⚠️ **两个方向都查**：
       · job **存在** ⇒ 任何地方都不许再说「没有」；被守文档必须写闭合标记；
       · job **不存在** ⇒ 任何地方都不许说「已闭合」（否则是说反了）。
    """
    problems: list[str] = []
    job_exists = candidate_ci_job_exists(root)
    doc_rel = DOC_REL

    # —— ① 发现式：陈旧措辞（高信号）全仓扫 ——
    for path in _iter_scan_files(root):
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        lines = _read_lines(path)
        if lines is None:
            problems.append(rel + " 读不出来 ⇒ 不许静默跳过（fail-closed）")
            continue
        for lineno, line in enumerate(lines, start=1):
            # ⚠️ **划掉的历史记录不是现况断言**（本仓 §8 用 ~~…~~ 记已关闭项）⇒ 跳过
            if "~~" in line:
                continue
            plain = _strip_quoted(line)
            hit = next((c for c in STALE_CI_CLAIMS if _hit_claim(plain, c)), None)
            if hit is None and _stale_ci_assertion(line):
                hit = "（还在断言「还没进 CI」）"
            if hit and job_exists:
                problems.append(
                    rel + ":" + str(lineno) + " 仍写着「" + hit + "」"
                    " ⇒ 但机器算出仓里**已有**候选的 CI job ⇒ 副本已腐烂"
                )

    # —— ② 收窄扫描：措辞更泛的那批，只查指定文件 ——
    if job_exists:
        for rel in CI_STATUS_FILES:
            path = os.path.join(root, rel)
            if not os.path.isfile(path):
                if require_all_files:
                    problems.append(
                        "受管文件不存在：" + rel
                        + " ⇒ 副本清单与仓库失配 ⇒ 报红（不许 SKIP）"
                    )
                continue
            lines = _read_lines(path)
            if lines is None:
                problems.append(rel + " 读不出来 ⇒ 不许静默跳过（fail-closed）")
                continue
            for lineno, line in enumerate(lines, start=1):
                if "~~" in line:
                    continue
                plain = _strip_quoted(line)
                hit = next((c for c in STALE_CI_CLAIMS_LOCAL if _hit_claim(plain, c)), None)
                if hit:
                    problems.append(
                        rel + ":" + str(lineno) + " 仍写着「" + hit + "」"
                        " ⇒ 但机器算出仓里**已有**候选的 CI job ⇒ 副本已腐烂"
                    )

    # —— ③ 闭合标记：与现状必须一致 ——
    doc_path = os.path.join(root, doc_rel)
    if job_exists:
        lines = _read_lines(doc_path) if os.path.isfile(doc_path) else None
        if lines is None:
            problems.append(doc_rel + " 不存在或读不出来 ⇒ 不许静默跳过")
        elif CI_CLOSED_MARKER not in chr(10).join(lines):
            problems.append(
                doc_rel + " 里没有闭合标记「" + CI_CLOSED_MARKER + "」"
                " ⇒ 但机器算出仓里**已有**候选的 CI job ⇒ 文档与现状不一致"
            )
    else:
        for path in _iter_scan_files(root):
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            lines = _read_lines(path)
            if lines is None:
                problems.append(rel + " 读不出来 ⇒ 不许静默跳过（fail-closed）")
                continue
            for lineno, line in enumerate(lines, start=1):
                if CI_CLOSED_MARKER in line:
                    problems.append(
                        rel + ":" + str(lineno) + " 写着「" + CI_CLOSED_MARKER + "」"
                        " ⇒ 但机器算出仓里**没有**候选的 CI job ⇒ 文档说反了"
                    )
    return problems


def check_doc(
    doc_path: str, json_path: str, collector=None, collector_source=None
) -> list[str]:
    problems: list[str] = []
    if not os.path.isfile(doc_path):
        return [f"判定表文档不存在：{doc_path}"]
    if not os.path.isfile(json_path):
        return [f"证据 JSON 不存在：{json_path}"]
    doc_text = open(doc_path, encoding="utf-8").read()
    try:
        payload = json.load(open(json_path, encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        return [f"证据 JSON 读不出来：{err}"]

    checks = payload.get("checks", [])
    if not checks:
        return ["证据 JSON 里没有任何 check"]

    # —— ① 判定表必须能由 JSON 现算出来 ——
    table = parse_doc_table(doc_text)
    for mark, gate in zip(GATE_MARKS, GATE_IDS):
        if mark not in table:
            problems.append(f"判定表里没有 {mark} 这一行（门 {gate}）")
            continue
        for candidate in CANDIDATES:
            expected = derive_status(checks, gate, candidate)
            actual = table[mark].get(candidate)
            if actual is None:
                problems.append(f"{mark} 行里没有 {candidate} 的判定记号")
            elif actual != expected:
                problems.append(
                    f"{mark}（{gate}）的 {candidate} 判定是「{STATUS_MARK.get(actual, actual)}」"
                    f" ⇒ 证据 JSON 现算出来的是「{STATUS_MARK.get(expected, expected)}」"
                    "（判定表与证据不一致）"
                )

    # —— ② 文档里不许复述实测数字 ——
    for pattern, label in (
        (r"\d+\.\d+\s*ms", "实测延迟数字"),
        (r"P95\s*=\s*[\d.]+", "P95 数字"),
        (r"\d+\.\d+\s*%", "像素差比例"),
    ):
        hit = re.search(pattern, doc_text)
        if hit:
            problems.append(
                f"文档里出现了{label}（{hit.group(0)!r}）"
                " ⇒ 数字的唯一出处是证据 JSON，文档只写判定与证据位置"
            )

    # —— ③ 文档里提到的 check id 必须存在 ——
    known = {c.get("id") for c in checks}
    # ⚠️ **正则要求破折号后是大写字母**：
    #   否则「G1-2」（**门自己的名字**，不是 check id）也会被当成 check id ⇒ 误报。
    for mentioned in sorted(set(re.findall(r"\bG\d-[A-Z][A-Z0-9-]*\b", doc_text))):
        base = mentioned.rstrip("-")
        if base not in known and mentioned not in known:
            problems.append(f"文档提到不存在的 check id：{mentioned}")

    # —— ⑤ **反向断言**：JSON 里的每个 check id 都必须在文档里有锚点 ——
    for check_id in sorted({c.get("id") for c in checks if c.get("id")}):
        if check_id not in doc_text:
            problems.append(
                f"证据 JSON 里的 check id 在文档里**没有出现**：{check_id}"
                " ⇒ 判定表缺了它的锚点（读者无法回溯判定依据）"
            )

    # —— ④ 不得声称「全部通过」而证据里有 fail ——
    failures = [c for c in checks if c.get("status") == "fail"]
    if failures and "全部通过" in doc_text:
        problems.append(
            "证据 JSON 里有 fail，文档却出现「全部通过」的字样"
            f"（失败项：{[c.get('id') for c in failures]}）"
        )

    # —— ⑥ **散文口径对账**（第七轮 Info：只守状态记号 ⇒ 抓不住过度声明）——
    sections = section_map(doc_text)

    # ⑥-a 判据**实测能力** ↔ 文档**措辞**（双向：能力为假 ⇒ 文档不许这么写）
    try:
        if collector is None:
            collector = load_collector()
        caps = derive_capabilities(collector)
    except Exception as err:  # noqa: BLE001 —— fail-closed：测不了 ⇒ 报红，不放过
        caps = {}
        problems.append(
            f"判据能力**无法实测**（{type(err).__name__}: {err}）"
            " ⇒ 口径对账做不了 ⇒ 守卫 fail-closed"
        )
    if caps and not caps.get("control_passes"):
        problems.append(
            "判据把**原样（合法）**的候选源码也判成不通过"
            " ⇒ 文档里关于判据的全部口径都不再有效（先修判据，再谈文档）"
        )
    for claim in CAPABILITY_CLAIMS:
        capable = bool(caps.get(claim["capability"]))
        # ⚠️ **按章节**看（不是全文）：§3.1 才是能力声明的**权威处**
        #    ⇒ 只看全文的话，把 §3.1 改弱、§3 那处还在 ⇒ 漏网（第八轮 Low 实测）。
        present = claim["phrase"] in sections.get(CAPABILITY_SECTION, "")
        if capable and not present:
            problems.append(
                f"口径漂移：判据**实测具备**「{claim['id']}」能力，"
                f"但 §{CAPABILITY_SECTION}（能力声明的权威处）里没有「{claim['phrase']}」"
                f"⇒ {claim['why']}"
            )
        elif not capable and present:
            problems.append(
                f"**过度声明**：§{CAPABILITY_SECTION} 写了「{claim['phrase']}」，"
                f"但判据**实测不具备**「{claim['id']}」能力 ⇒ {claim['why']}"
            )

    # ⑥-a' **接线断言**：采集器必须真的把 sibling 集合喂给判据
    #    （能力探针测的是**那个函数** ⇒ 接线断了它仍为真 ⇒ 守卫自己假绿）
    source_text = collector_source
    if source_text is None:
        with open(COLLECTOR, encoding="utf-8") as handle:
            source_text = handle.read()
    wired, why = collector_wiring_ok(source_text)
    if not wired:
        problems.append(
            f"**接线断了**：{why}"
            " ⇒ 文档里「别的 .slint 里一律拒」的能力声明**不成立**"
            "（判据函数还在，但采集器不再把 sibling 集合喂给它）"
        )

    # ⑥-b 关键口径句必须存在（删掉任一句 ⇒ 收口论证就少一环）
    for phrase, why in PROSE_REQUIRED:
        if phrase not in doc_text:
            problems.append(f"文档里缺少关键口径「{phrase}」⇒ {why}")

    # ⑥-b' **按章节**的关键口径（§3.1 才是权威处 ⇒ 只写在别处不算数）
    for phrase, why in SECTION_REQUIRED:
        if phrase not in sections.get(CAPABILITY_SECTION, ""):
            problems.append(
                f"§{CAPABILITY_SECTION} 里缺少关键口径「{phrase}」⇒ {why}"
            )

    # ⑥-c 过度声明黑名单（前几轮核验**实际抓到**的形状）
    for pattern, why in PROSE_FORBIDDEN:
        hit = pattern.search(doc_text)
        if hit:
            problems.append(f"**过度声明**：文档出现「{hit.group(0)}」⇒ {why}")

    # ⑥-d 「候选进 CI」这道闸必须登记在 §5（第七轮 Low：自称「已登记」但指针落空）
    if not candidate_ci_job_exists():
        if "候选进 CI" not in doc_text:
            problems.append(
                "仓里**没有**候选的 CI job ⇒ 「候选进 CI」这道闸必须被登记成待关闭项"
                "（§5 的未测项与关闭条件表里要有一行）"
            )
        elif "候选进 CI" not in sections.get("5", ""):
            problems.append("「候选进 CI」没有登记在 §5 里 ⇒ 收口项不可追踪")

    # ⑥-e 指针落空：「见 `N`」必须指向真实存在的那一节
    for sentence in re.split(r"[。\n]", doc_text):
        ref = re.search(r"见\s*[\x60](\d+)[\x60]", sentence)
        if not ref:
            continue
        number = ref.group(1)
        if number not in sections:
            problems.append(f"指针落空：文档里的「见 {BT}{number}{BT}」指向的章节**不存在**")
            continue
        if "登记" in sentence and "CI" in sentence and "CI" not in sections[number]:
            problems.append(
                f"指针落空：自称「已登记」的收口项在 §{number} 里**找不到**"
                "（登记必须落在被指向的那一节里）"
            )

    return problems


def self_test() -> int:
    """**证明这个守卫有牙齿**（改坏一处 ⇒ 必须报出来）。"""
    evidence = newest_evidence()
    if not evidence or not os.path.isfile(DOC):
        print("SKIP: 没有判定表文档或证据 JSON ⇒ 自测跳过")
        return 0
    # ⚠️ **ADR 缺失 ⇒ 报红，不 SKIP**（第三十九轮独立核验 N-1 实测）：
    #   原先把 ADR 也放进 SKIP 条件 ⇒ ADR 被删时 `--self-test` **静默通过**（退出码 0）
    #   ⇒ 该命令单独跑**察觉不到** ADR 消失 ⇒ fail-closed：缺了就该红。
    if not os.path.isfile(ADR):
        print(f"FAIL: 放行判定 ADR 不存在：{ADR} ⇒ 自测必须能验它的对账 ⇒ 不许 SKIP")
        return 1

    work = tempfile.mkdtemp(prefix="cm3-hard-gates-doc-selftest-")
    try:
        doc_copy = os.path.join(work, "doc.md")
        json_copy = os.path.join(work, "evidence.json")
        shutil.copyfile(DOC, doc_copy)
        shutil.copyfile(evidence, json_copy)
        base = check_doc(doc_copy, json_copy)
        if base:
            print(f"FAIL: 未经改动的副本就有问题 ⇒ 守卫本身不对：{base}")
            return 1
        print("OK: 未改动的副本通过（基准）")

        adr_copy = os.path.join(work, "adr.md")
        shutil.copyfile(ADR, adr_copy)
        base_adr = check_adr_table(adr_copy, json_copy)
        if base_adr:
            print(f"FAIL: 未改动的 ADR 副本就有问题 ⇒ 守卫本身不对：{base_adr}")
            return 1
        print("OK: 未改动的 ADR 副本通过（基准）")

        cases = []
        negative_cases = []

        # ① 把某一行判定改成别的 ⇒ 必须报「与证据不一致」
        text = open(doc_copy, encoding="utf-8").read()
        lines = text.splitlines()
        picked = False
        for index, line in enumerate(lines):
            if not line.startswith("| ② |"):
                continue
            for mark in ("✅", "⚠️", "⛔", "⬜"):
                if mark in line:
                    other = "⛔" if mark != "⛔" else "✅"
                    lines[index] = line.replace(mark, other, 1)
                    picked = True
                    break
            if picked:
                break
        if not picked:
            print("SKIP: 判定表里找不到可改写的 ② 行")
            return 0
        open(doc_copy, "w", encoding="utf-8").write("\n".join(lines))
        cases.append(("把判定改成与证据不符", check_doc(doc_copy, json_copy)))

        # ② 加一个实测数字 ⇒ 必须报「文档不许复述数字」
        shutil.copyfile(DOC, doc_copy)
        text = open(doc_copy, encoding="utf-8").read()
        open(doc_copy, "w", encoding="utf-8").write(text + "\n实测延迟 1.234 ms\n")
        cases.append(("在文档里塞实测数字", check_doc(doc_copy, json_copy)))

        # ③ 提到不存在的 check id ⇒ 必须报
        shutil.copyfile(DOC, doc_copy)
        text = open(doc_copy, encoding="utf-8").read()
        open(doc_copy, "w", encoding="utf-8").write(text + "\nG9-DOES-NOT-EXIST\n")
        cases.append(("提到不存在的 check id", check_doc(doc_copy, json_copy)))

        # ④ **反向断言**：把文档里某个 check id 删掉 ⇒ 必须报「JSON 里的 id 在文档里没有出现」
        shutil.copyfile(DOC, doc_copy)
        text = open(doc_copy, encoding="utf-8").read()
        payload = json.load(open(evidence, encoding="utf-8"))
        victim = ""
        for item in payload.get("checks", []):
            cid = item.get("id")
            if cid and cid in text:
                victim = cid
                break
        if not victim:
            print("SKIP: 文档里找不到可删的 check id")
            return 0
        open(doc_copy, "w", encoding="utf-8").write(text.replace(victim, "G-REMOVED"))
        cases.append(("删掉文档里的 check id（反向断言）", check_doc(doc_copy, json_copy)))

        # ⑤ 删掉「含子目录」⇒ 必须报（判据**实测具备**该能力 ⇒ 文档必须写出来）
        shutil.copyfile(DOC, doc_copy)
        text = open(doc_copy, encoding="utf-8").read()
        open(doc_copy, "w", encoding="utf-8").write(text.replace("含子目录", "子目录"))
        cases.append(("删掉「含子目录」（能力声明漂移）", check_doc(doc_copy, json_copy)))

        # ⑥ 删掉「任意被动画属性」⇒ 必须报
        shutil.copyfile(DOC, doc_copy)
        text = open(doc_copy, encoding="utf-8").read()
        open(doc_copy, "w", encoding="utf-8").write(text.replace("任意被动画属性", "被动画属性"))
        cases.append(("删掉「任意被动画属性」（能力声明漂移）", check_doc(doc_copy, json_copy)))

        # ⑦ 删掉「完备性不可由枚举证明」⇒ 必须报（收口口径少一环）
        shutil.copyfile(DOC, doc_copy)
        text = open(doc_copy, encoding="utf-8").read()
        open(doc_copy, "w", encoding="utf-8").write(text.replace("完备性不可由枚举证明", "完备性很难证明"))
        cases.append(("删掉「完备性不可由枚举证明」（收口口径缺一环）", check_doc(doc_copy, json_copy)))

        # ⑧ 删掉「候选进 CI」⇒ 必须报（收口项不可追踪）
        shutil.copyfile(DOC, doc_copy)
        text = open(doc_copy, encoding="utf-8").read()
        open(doc_copy, "w", encoding="utf-8").write(text.replace("候选进 CI", "候选接 CI"))
        cases.append(("删掉「候选进 CI」（收口项不可追踪）", check_doc(doc_copy, json_copy)))

        # ⑨ 塞一句过度声明 ⇒ 必须报（黑名单）
        shutil.copyfile(DOC, doc_copy)
        text = open(doc_copy, encoding="utf-8").read()
        open(doc_copy, "w", encoding="utf-8").write(text + "\n任何形态都骗不过它。\n")
        cases.append(("塞一句过度声明（黑名单）", check_doc(doc_copy, json_copy)))

        # ⑩ 塞一个落空指针 ⇒ 必须报
        shutil.copyfile(DOC, doc_copy)
        text = open(doc_copy, encoding="utf-8").read()
        open(doc_copy, "w", encoding="utf-8").write(text + "\n见 " + BT + "9" + BT + "\n")
        cases.append(("塞一个落空指针（指向不存在的章节）", check_doc(doc_copy, json_copy)))

        # ⑪ **模拟 M-3 回归**（sibling 枚举退回**非递归**）
        #    ⇒ 判据**实测不具备**「覆盖子目录」能力，而文档仍写着「含子目录」
        #    ⇒ 必须报「**过度声明**」⇒ 这条证明本守卫**咬着代码**，不是只咬着字面量。
        patched = load_collector()
        original_fn = patched.sibling_slint_sources

        def non_recursive(candidate_root, main_file):
            """故意退回第七轮 Medium 的形状：**只扫顶层目录**。"""
            out = {}
            main_abs = os.path.abspath(main_file)
            ui_dir = os.path.join(candidate_root, "ui")
            if not os.path.isdir(ui_dir):
                return out
            for name in sorted(os.listdir(ui_dir)):
                if not name.endswith(".slint"):
                    continue
                path = os.path.join(ui_dir, name)
                if os.path.abspath(path) == main_abs:
                    continue
                with open(path, encoding="utf-8") as handle:
                    out[name] = handle.read()
            return out

        patched.sibling_slint_sources = non_recursive
        try:
            cases.append(
                (
                    "模拟 M-3 回归（枚举退回非递归）",
                    check_doc(DOC, json_copy, collector=patched),
                )
            )
        finally:
            patched.sibling_slint_sources = original_fn

        # ⑫ **模拟接线断裂**（采集器不再把 sibling 集合喂给判据）⇒ 必须报
        #    （能力探针测的是**那个函数** ⇒ 接线断了它仍为真 ⇒ 守卫自己假绿）
        with open(COLLECTOR, encoding="utf-8") as handle:
            real_source = handle.read()
        broken_source = real_source.replace(
            "judge_slint_motion(motion_source, sibling_sources)",
            "judge_slint_motion(motion_source, {})",
        )
        if broken_source == real_source:
            print("SKIP: 采集器里的接线调用形状变了 ⇒ 这条自测跳过")
        else:
            cases.append(
                (
                    "模拟接线断裂（sibling 集合不再喂给判据）",
                    check_doc(DOC, json_copy, collector_source=broken_source),
                )
            )

        # ⑬ **只改弱 §3.1**（§3 定位表行里的同一措辞**保留**）⇒ 必须报
        #    （第八轮独立核验 Low 实测：只看全文的话 ⇒ 这一条**漏网**）
        shutil.copyfile(DOC, doc_copy)
        text = open(doc_copy, encoding="utf-8").read()
        head, sep, tail = text.partition("### 3.1 ")
        if not sep:
            print("SKIP: 文档里找不到 §3.1 小节 ⇒ 这条自测跳过")
        else:
            open(doc_copy, "w", encoding="utf-8").write(
                head + sep + tail.replace("含子目录", "仅顶层")
            )
            cases.append(
                ("只改弱 §3.1（§3 的措辞保留）", check_doc(doc_copy, json_copy))
            )

        # ⑭ **换一套说法**的过度声明 ⇒ 必须报（句式规则）
        shutil.copyfile(DOC, doc_copy)
        text = open(doc_copy, encoding="utf-8").read()
        open(doc_copy, "w", encoding="utf-8").write(
            text + "\n这条判据能识别所有形态的动画。\n"
        )
        cases.append(
            ("换一套说法的过度声明（句式规则）", check_doc(doc_copy, json_copy))
        )

        # ⑮ **只删 §3.1 里的「覆盖范围」**（全文别处仍留着）⇒ 必须报
        #    （第九轮独立核验 Low 实测：只做全文存在性检查 ⇒ 这里会漏网）
        shutil.copyfile(DOC, doc_copy)
        text = open(doc_copy, encoding="utf-8").read()
        head, sep, tail = text.partition("### 3.1 ")
        if not sep:
            print("SKIP: 文档里找不到 §3.1 小节 ⇒ 这条自测跳过")
        else:
            # ⚠️ 只改 **§3.1 这一节**里的全部出现（别处留着）
            #    ⇒ 这样「全文存在性」检查仍会通过 ⇒ 被抓**只可能**来自**按章节**那一道。
            sec31, sep4, rest4 = tail.partition(chr(10) + "## 4. ")
            if not sep4:
                print("SKIP: 找不到 §4 边界 ⇒ 这条自测跳过")
            else:
                open(doc_copy, "w", encoding="utf-8").write(
                    head + sep + sec31.replace("覆盖范围", "管到哪儿")
                    + sep4 + rest4
                )
                cases.append(
                    ("只删 §3.1 里的「覆盖范围」（全文别处仍留着）",
                     check_doc(doc_copy, json_copy))
                )

        # ⑯ **放行判定 ADR 的判定表**改成与证据不符 ⇒ 必须报
        #    （第三十九轮独立核验 Medium 实测：守卫原先只对账**一份**文档
        #      ⇒ ADR 里的复制品是**无人看守**的 ⇒ 会静默腐烂）
        shutil.copyfile(ADR, adr_copy)
        text = open(adr_copy, encoding="utf-8").read()
        lines = text.splitlines()
        picked_adr = False
        for index, line in enumerate(lines):
            if not line.startswith("| ② |"):
                continue
            for mark in ("✅", "⚠️", "⛔", "⬜"):
                if mark in line:
                    other = "⛔" if mark != "⛔" else "✅"
                    lines[index] = line.replace(mark, other, 1)
                    picked_adr = True
                    break
            if picked_adr:
                break
        if not picked_adr:
            print("SKIP: ADR 里找不到可改写的 ② 行")
        else:
            open(adr_copy, "w", encoding="utf-8").write("\n".join(lines))
            cases.append(
                ("把 ADR 的判定改成与证据不符", check_adr_table(adr_copy, json_copy))
            )

        # ⑰ **ADR 漏掉一个未测项** ⇒ 必须报（阻塞项清单过期）
        shutil.copyfile(ADR, adr_copy)
        text = open(adr_copy, encoding="utf-8").read()
        open(adr_copy, "w", encoding="utf-8").write(text.replace("G3-SCREENREADER-RUN", ""))
        cases.append(
            ("ADR 漏掉一个未测项（阻塞项清单过期）",
             check_adr_table(adr_copy, json_copy))
        )

        # ⑱⑲⑳ **「候选进 CI」的状态副本 ↔ 机器现状**这条对账**必须有牙齿**
        #   （第四十轮实测的病：加了 CI job 之后，十三处副本仍在说「没有」
        #     ⇒ **没有任何守卫会红** ⇒ 这条对账就是本轮的牙齿本身）
        fake = os.path.join(work, "fake-root")
        os.makedirs(os.path.join(fake, ".github", "workflows"), exist_ok=True)
        os.makedirs(os.path.join(fake, "docs", "design"), exist_ok=True)
        with open(
            os.path.join(fake, ".github", "workflows", "stage0.yml"), "w", encoding="utf-8"
        ) as handle:
            # ⚠️ **假 workflow 必须带上那两个步骤标记**（第四十轮独立核验 High-1
            #    的修法把判定改成了 **job 级** ⇒ 只写 job 名会被判成「仓里没有该 job」）
            #    ⇒ 基准反而报红 ⇒ **基准就没有基准的意义了**（自测会直接中止）。
            handle.write(
                "jobs:" + chr(10)
                + "  ui-candidates:" + chr(10)
                + "    steps:" + chr(10)
                + "      - run: cargo build --locked" + chr(10)
                + "      - run: python3 Scripts/check-ui-candidates-parity.py" + chr(10)
            )
        fake_doc = os.path.join(fake, "docs", "design", "stage1-ui-hard-gates.md")
        fake_shells = os.path.join(fake, "docs", "design", "stage1-ui-shells.md")
        shutil.copyfile(DOC, fake_doc)
        shutil.copyfile(
            os.path.join(ROOT, "docs", "design", "stage1-ui-shells.md"), fake_shells
        )
        base_scan = scan_ci_status_claims(fake)
        if base_scan:
            print("FAIL: 伪造根目录的基准就有问题 ⇒ 对账逻辑不对：" + str(base_scan))
            return 1
        print("OK: 伪造根目录的基准通过（状态副本与现状一致）")

        # ⑱ 把陈旧措辞塞回一个副本 ⇒ 必须报
        text = open(fake_shells, encoding="utf-8").read()
        with open(fake_shells, "w", encoding="utf-8") as handle:
            handle.write(text + chr(10) + "候选没有自己的 CI job。" + chr(10))
        cases.append(
            ("状态副本说「没有 CI job」（而机器算出有）", scan_ci_status_claims(fake))
        )
        shutil.copyfile(os.path.join(ROOT, "docs", "design", "stage1-ui-shells.md"), fake_shells)

        # ⑲ 闭合标记被删（而机器算出有该 job）⇒ 必须报
        text = open(fake_doc, encoding="utf-8").read()
        with open(fake_doc, "w", encoding="utf-8") as handle:
            handle.write(text.replace(CI_CLOSED_MARKER, "候选进 CI（措辞被换掉）"))
        cases.append(
            ("闭合标记被删（而机器算出有该 job）", scan_ci_status_claims(fake))
        )
        shutil.copyfile(DOC, fake_doc)

        # ⑳ 仓里其实**没有**该 job，却写着已闭合 ⇒ 必须报（反向）
        fake_no_job = os.path.join(work, "fake-root-no-job")
        os.makedirs(os.path.join(fake_no_job, "docs", "design"), exist_ok=True)
        shutil.copyfile(
            DOC, os.path.join(fake_no_job, "docs", "design", "stage1-ui-hard-gates.md")
        )
        cases.append(
            (
                "仓里其实没有该 job，却写着已闭合（反向）",
                scan_ci_status_claims(fake_no_job),
            )
        )

        # ⑳ **只有守卫 job、没有候选 job** ⇒ 必须报红
        #   （第四十轮独立核验 High-1 实测：needle 是 OR 子串 ⇒ 删掉整个
        #     候选 job 之后仍命中守卫 job 的 collect-ui-hard-gates
        #     ⇒ 闸门在**反向方向上是假的** ⇒ 这条用例是它的牙齿）
        fake_guard_only = os.path.join(work, "fake-root-guard-only")
        os.makedirs(os.path.join(fake_guard_only, ".github", "workflows"), exist_ok=True)
        os.makedirs(os.path.join(fake_guard_only, "docs", "design"), exist_ok=True)
        with open(
            os.path.join(fake_guard_only, ".github", "workflows", "stage0.yml"),
            "w", encoding="utf-8",
        ) as handle:
            handle.write(
                "jobs:" + chr(10)
                + "  ui-hard-gates:" + chr(10)
                + "    steps:" + chr(10)
                + "      - run: python3 Scripts/collect-ui-hard-gates.py --self-test" + chr(10)
            )
        shutil.copyfile(
            DOC, os.path.join(fake_guard_only, "docs", "design", "stage1-ui-hard-gates.md")
        )
        cases.append(
            (
                "只有守卫 job、没有候选 job（反向）",
                scan_ci_status_claims(fake_guard_only),
            )
        )

        # ㉑ **同义改写**（固定词表抓不到的那种）⇒ 必须报红
        #   （第四十轮独立核验 High-2 实测：7 个同义改写里 5 个漏报
        #     ⇒ 固定词表是**无效**的 ⇒ 换成形状匹配）
        fake_paraphrase = os.path.join(work, "fake-root-paraphrase")
        os.makedirs(os.path.join(fake_paraphrase, ".github", "workflows"), exist_ok=True)
        os.makedirs(os.path.join(fake_paraphrase, "docs", "design"), exist_ok=True)
        with open(
            os.path.join(fake_paraphrase, ".github", "workflows", "stage0.yml"),
            "w", encoding="utf-8",
        ) as handle:
            handle.write(
                "jobs:" + chr(10)
                + "  ui-candidates:" + chr(10)
                + "    steps:" + chr(10)
                + "      - run: cargo build --locked" + chr(10)
                + "      - run: python3 Scripts/check-ui-candidates-parity.py" + chr(10)
            )
        shutil.copyfile(
            DOC, os.path.join(fake_paraphrase, "docs", "design", "stage1-ui-hard-gates.md")
        )
        with open(
            os.path.join(fake_paraphrase, "docs", "design", "brand-new.md"),
            "w", encoding="utf-8",
        ) as handle:
            handle.write("候选尚未有 CI job。" + chr(10))
        cases.append(
            (
                "同义改写（候选尚未有 CI job）",
                scan_ci_status_claims(fake_paraphrase),
            )
        )

        # —— 第四十轮独立核验 H-1 实测的漏报（裸「没」/「上 CI」/「接入 CI」/
        #    「主语带『的』的那一种」）⇒ 各固化成一条阳性用例（必须咬着）。
        for label, sentence in (
            ("裸「没」+ 进 CI（两个候选都没接进 CI）", "两个候选都没接进 CI。"),
            ("「上 CI」（候选还没上 CI）", "候选还没上 CI。"),
            ("「接入 CI」（候选尚未接入 CI）", "候选尚未接入 CI。"),
            ("主语带「的」（CI 里还没有候选的位置）", "CI 里还没有候选的位置。"),
        ):
            probe_path = os.path.join(fake, "docs", "design", "zz-probe.md")
            with open(probe_path, "w", encoding="utf-8") as handle:
                handle.write(sentence + chr(10))
            cases.append((label, scan_ci_status_claims(fake)))

        # —— **阴性对照**：**真话必须不被误报**（放宽规则时最容易踩的坑）
        #   ⇒ 「候选的 fmt / clippy 不在 CI」是**子项**（不是候选 job）
        #   ⇒ 「候选侧那几个数仍未在 CI 里校验」是**局部**（主语在前）
        #   ⇒ 两条都必须**原样放过** ⇒ 否则守卫就是「到处报错」。
        fake_neg = os.path.join(work, "fake-root-negative")
        os.makedirs(os.path.join(fake_neg, ".github", "workflows"), exist_ok=True)
        os.makedirs(os.path.join(fake_neg, "docs", "design"), exist_ok=True)
        with open(
            os.path.join(fake_neg, ".github", "workflows", "stage0.yml"), "w", encoding="utf-8"
        ) as handle:
            handle.write(
                "jobs:" + chr(10)
                + "  ui-candidates:" + chr(10)
                + "    steps:" + chr(10)
                + "      - run: cargo build --locked" + chr(10)
                + "      - run: python3 Scripts/check-ui-candidates-parity.py" + chr(10)
            )
        shutil.copyfile(
            DOC, os.path.join(fake_neg, "docs", "design", "stage1-ui-hard-gates.md")
        )
        with open(
            os.path.join(fake_neg, "docs", "design", "zz-true.md"), "w", encoding="utf-8"
        ) as handle:
            handle.write(
                "候选的 fmt / clippy 不在 CI。" + chr(10)
                + "候选侧那几个数仍未在 CI 里校验。" + chr(10)
            )
        # ⚠️ **这句必须放在受管文件里**（第三轮独立核验 P-2 实测）：
        #   受管文件会额外走**固定词表那条路径**（STALE_CI_CLAIMS_LOCAL）
        #   ⇒ 只在 docs/design/zz-*.md 里写，**走不到那条路径**
        #   ⇒ 那条路径上的执行状态豁免就**没有任何用例守着**。
        with open(os.path.join(fake_neg, "AGENTS.md"), "w", encoding="utf-8") as handle:
            handle.write(
                "候选从未在 CI 里跑过。" + chr(10)
                + "候选一次都没在 CI 里跑过。" + chr(10)
            )
        negative_cases.append(
            ("真话不被误报（子项 / 局部校验）", scan_ci_status_claims(fake_neg))
        )

        # —— **执行状态 vs 存在性**这条边界必须被钉住（第四十轮牙齿电池实测）：
        #   · 纯**执行状态**（「从没跑过」）⇒ **不是**「job 不存在」⇒ 放过
        #   · 同一句里**另有存在性断言** ⇒ 那半句**照样**要被抓
        #   ⇒ 否则「整行放过」这种实现会把存在性断言一起放过（闸门漏网）。
        fake_exec = os.path.join(work, "fake-root-execution")
        os.makedirs(os.path.join(fake_exec, ".github", "workflows"), exist_ok=True)
        os.makedirs(os.path.join(fake_exec, "docs", "design"), exist_ok=True)
        with open(
            os.path.join(fake_exec, ".github", "workflows", "stage0.yml"), "w", encoding="utf-8"
        ) as handle:
            handle.write(
                "jobs:" + chr(10)
                + "  ui-candidates:" + chr(10)
                + "    steps:" + chr(10)
                + "      - run: cargo build --locked" + chr(10)
                + "      - run: python3 Scripts/check-ui-candidates-parity.py" + chr(10)
            )
        shutil.copyfile(
            DOC, os.path.join(fake_exec, "docs", "design", "stage1-ui-hard-gates.md")
        )
        with open(
            os.path.join(fake_exec, "docs", "design", "zz-exec.md"), "w", encoding="utf-8"
        ) as handle:
            # ⚠️ **这句必须带 CI 语境词**（第二轮独立核验 N-2 实测：
            #   原来那句「候选那两个流水线 job 从未…跑过」里**根本没有 CI 语境词**
            #   ⇒ 摘除逻辑坏掉它也不变红 ⇒ 那条用例**空转**）。
            handle.write(
                "候选 " + BT + "CI job" + BT + " 从未在 GitHub 上被观察跑过。" + chr(10)
            )
        negative_cases.append(
            ("执行状态的说法不被误报（job 存在但没跑过）",
             scan_ci_status_claims(fake_exec))
        )

        # —— 「摘除式」与「整行放过」**必须可区分**（第二轮独立核验 N-2 实测：
        #   原来的用例区分不了 ⇒ 把实现改成整行放过也不会红）。
        #   合成样本：前半句是执行状态、后半句（逗号分隔）是存在性断言
        #   ⇒ 摘除式 ⇒ 只摘前半句 ⇒ 后半句照样被抓；
        #   整行放过 ⇒ 整句豁免 ⇒ 后半句被放过 ⇒ 用例变红 ⇒ **有牙齿**。
        with open(
            os.path.join(fake_exec, "docs", "design", "zz-exec.md"), "w", encoding="utf-8"
        ) as handle:
            handle.write(
                "候选从未跑过 CI，候选也没有自己的 CI job。" + chr(10)
            )
        cases.append(
            ("同一句里前半句是执行状态、后半句是存在性断言（后半句仍被抓）",
             scan_ci_status_claims(fake_exec))
        )

        # —— 存在性断言**落在摘除窗口内**时也必须被抓
        #   （第二轮独立核验 N-1 的复现句）⇒ 逗号是硬边界的直接证据。
        with open(
            os.path.join(fake_exec, "docs", "design", "zz-exec.md"), "w", encoding="utf-8"
        ) as handle:
            handle.write(
                "候选没自己的 CI job，只在本地跑过。" + chr(10)
            )
        cases.append(
            ("存在性断言落在摘除窗口内（逗号前）仍被抓",
             scan_ci_status_claims(fake_exec))
        )

        # —— 「不再」豁免（两条路径对称）必须被钉住
        #   （第二轮独立核验 N-3 实测：删掉那个前瞻，自测**不会红**）。
        with open(
            os.path.join(fake_exec, "docs", "design", "zz-exec.md"), "w", encoding="utf-8"
        ) as handle:
            handle.write("候选不再没有 CI job。" + chr(10))
        negative_cases.append(
            ("「不再」双重否定不被误报（豁免两条路径对称）",
             scan_ci_status_claims(fake_exec))
        )

        with open(
            os.path.join(fake_exec, "docs", "design", "zz-exec.md"), "w", encoding="utf-8"
        ) as handle:
            handle.write(
                "这两个守卫**尚未接线进 CI**（候选也仍无自己的 CI job）"
                + "⇒ 全部只在本地跑过。" + chr(10)
            )
        cases.append(
            ("同一句里既有执行状态又有存在性断言（存在性那半句仍被抓）",
             scan_ci_status_claims(fake_exec))
        )

        # —— **M-2**：把两个步骤**注释掉** ⇒ 那个 job 在 CI 上**什么都不做且必绿**
        #   ⇒ 必须判为「仓里没有该 job」（否则闸门在**反向方向上是假的**）。
        fake_commented = os.path.join(work, "fake-root-commented")
        os.makedirs(os.path.join(fake_commented, ".github", "workflows"), exist_ok=True)
        os.makedirs(os.path.join(fake_commented, "docs", "design"), exist_ok=True)
        with open(
            os.path.join(fake_commented, ".github", "workflows", "stage0.yml"),
            "w",
            encoding="utf-8",
        ) as handle:
            handle.write(
                "jobs:" + chr(10)
                + "  ui-candidates:" + chr(10)
                + "    steps:" + chr(10)
                + "      - run: |" + chr(10)
                + "          # cargo build --locked" + chr(10)
                + "      - run: |" + chr(10)
                + "          # python3 Scripts/check-ui-candidates-parity.py" + chr(10)
            )
        shutil.copyfile(
            DOC,
            os.path.join(fake_commented, "docs", "design", "stage1-ui-hard-gates.md"),
        )
        cases.append(
            (
                "两个步骤被注释掉（job 在 CI 上什么都不做）",
                scan_ci_status_claims(fake_commented),
            )
        )

        failed = False
        for label, problems in cases:
            if problems:
                print(f"OK: {label} ⇒ 被抓（{problems[0]}）")
            else:
                print(f"FAIL: {label} ⇒ **没被抓** ⇒ 守卫没有牙齿")
                failed = True
        for label, problems in negative_cases:
            if problems:
                print(f"FAIL: {label} ⇒ **被误报** ⇒ 守卫误伤：{problems[0]}")
                failed = True
            else:
                print(f"OK: {label} ⇒ 正确放过")
        return 1 if failed else 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


def check_adr_table(doc_path: str, json_path: str) -> list[str]:
    """**放行判定 ADR 的判定表**必须能由证据 JSON 现算出来。

    ⚠️ 与 `check_doc` 的分工（两者口径**必须一致**）：
    · `check_doc` 额外要求**每个 check id 都在文档里有锚点**（那是「证据索引表」的义务）
      ⇒ ADR 是**决策记录**，不必索引全部 check ⇒ 这里**不**套用那一条；
    · 但「判定记号必须能现算」「提到的 check id 必须存在」
      「**每个未测项都必须在 ADR 里有锚点**」这三条**必须**成立
      ⇒ 否则 ADR 会变成一份**无人看守的复制品**（第三十九轮独立核验 Medium）。
    """
    problems: list[str] = []
    if not os.path.isfile(doc_path):
        return [f"放行判定 ADR 不存在：{doc_path}"]
    if not os.path.isfile(json_path):
        return [f"证据 JSON 不存在：{json_path}"]
    doc_text = open(doc_path, encoding="utf-8").read()
    try:
        payload = json.load(open(json_path, encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        return [f"证据 JSON 读不出来：{err}"]
    checks = payload.get("checks", [])
    if not checks:
        return ["证据 JSON 里没有任何 check"]

    # —— ① 判定表必须能由 JSON 现算出来（与被守卫的那份**同一口径**）——
    table = parse_doc_table(doc_text)
    for mark, gate in zip(GATE_MARKS, GATE_IDS):
        if mark not in table:
            problems.append(f"ADR 判定表里没有 {mark} 这一行（门 {gate}）")
            continue
        for candidate in CANDIDATES:
            expected = derive_status(checks, gate, candidate)
            actual = table[mark].get(candidate)
            if actual is None:
                problems.append(f"ADR 判定表 {mark} 行里没有 {candidate} 的判定记号")
            elif actual != expected:
                problems.append(
                    f"ADR 判定表 {mark}（{gate}）的 {candidate} 判定是「{STATUS_MARK.get(actual, actual)}」"
                    f" ⇒ 证据 JSON 现算出来的是「{STATUS_MARK.get(expected, expected)}」"
                    "（ADR 与证据不一致）"
                )

    # —— ② ADR 里提到的 check id 必须存在（防打错字）——
    known = {c.get("id") for c in checks}
    for mentioned in sorted(set(re.findall(r"\bG\d-[A-Z][A-Z0-9-]*\b", doc_text))):
        base = mentioned.rstrip("-")
        if base not in known and mentioned not in known:
            problems.append(f"ADR 提到不存在的 check id：{mentioned}")

    # —— ③ **每个未测项都必须在 ADR 里有锚点** ⇒
    #    新增未测项时 ADR 强制复评（阻塞项清单不会静默过期）——
    for c in checks:
        if c.get("status") == "not_measured" and c.get("id") and c["id"] not in doc_text:
            problems.append(
                f"证据里 {c['id']} 是未测项，但 ADR 里没有它"
                "⇒ 阻塞项清单已过期（新增未测项 ⇒ 必须复评 ADR）"
            )

    # —— ④ ADR 不许复述实测数字（与被守卫的那份**同一口径**）——
    for pattern, label in (
        (r"\d+\.\d+\s*ms", "实测延迟数字"),
        (r"P95\s*=\s*[\d.]+", "P95 数字"),
        (r"\d+\.\d+\s*%", "像素差比例"),
    ):
        hit = re.search(pattern, doc_text)
        if hit:
            problems.append(
                f"ADR 里出现了{label}（{hit.group(0)!r}）"
                " ⇒ 数字的唯一出处是证据 JSON，ADR 只写判定与证据位置"
            )
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="硬门判定表 ↔ 证据 JSON 同步守卫")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--doc", default=DOC)
    parser.add_argument("--evidence", default="")
    args = parser.parse_args()

    if args.self_test:
        return self_test()

    evidence = args.evidence or newest_evidence()
    problems = check_doc(args.doc, evidence)
    # —— 放行判定 ADR 的判定表**也要**能现算对账（否则它是一份无人看守的复制品）——
    problems += check_adr_table(ADR, evidence)
    # —— 「候选有没有进 CI」的状态副本 ↔ 机器现状（发现式 ⇒ 新增副本自动被覆盖）——
    problems += scan_ci_status_claims(ROOT, require_all_files=True)
    if problems:
        for problem in problems:
            print(f"FAIL: {problem}")
        return 1
    print(f"OK: 判定表与证据一致（证据：{os.path.relpath(evidence, ROOT)}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
