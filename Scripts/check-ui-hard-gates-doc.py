#!/usr/bin/env python3
"""**硬门判定表 ↔ 证据 JSON** 的同步守卫（第三十六轮新增）。

⚠️ **它守的是什么**：`docs/design/stage1-ui-hard-gates.md` 里那张
   「六条硬门 × 两个候选」的判定表
   ⇒ **必须能由证据 JSON 现算出来** ⇒ 否则那张表会腐烂成散文
   （而散文里的「通过」没有任何东西支撑）。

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


def candidate_ci_job_exists() -> bool:
    """仓里**有没有**候选的 CI job（⇒ 决定「候选进 CI」这道闸是否闭合）。"""
    wf_dir = os.path.join(ROOT, ".github", "workflows")
    if not os.path.isdir(wf_dir):
        return False
    needles = (
        "ui-candidates",
        "collect-ui-hard-gates",
        "check-slint-motion-reachability",
        "clipmemory-ui-slint",
        "clipmemory-ui-tauri",
    )
    for name in sorted(os.listdir(wf_dir)):
        if not name.endswith((".yml", ".yaml")):
            continue
        try:
            with open(os.path.join(wf_dir, name), encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            continue
        if any(needle in text for needle in needles):
            return True
    return False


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

        failed = False
        for label, problems in cases:
            if problems:
                print(f"OK: {label} ⇒ 被抓（{problems[0]}）")
            else:
                print(f"FAIL: {label} ⇒ **没被抓** ⇒ 守卫没有牙齿")
                failed = True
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
    if problems:
        for problem in problems:
            print(f"FAIL: {problem}")
        return 1
    print(f"OK: 判定表与证据一致（证据：{os.path.relpath(evidence, ROOT)}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
