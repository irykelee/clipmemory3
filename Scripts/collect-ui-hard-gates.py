#!/usr/bin/env python3
"""**G1-2 硬门证据采集**（总纲 `5.3 六条硬门 × 两个候选）。

⚠️ **这个脚本只做两件事**：
   ① **实测**（跑候选、跑浏览器、量像素）⇒ 把结果写进一份 **JSON 证据**；
   ② **判定**（对可判定的项给 通过 / 不通过；对本机判不了的给 **未测**）。

⚠️ **「未测」≠「通过」**（本项目的硬规矩）：
   本脚本**不会**把没测到的项算成通过 ⇒ 证据 JSON 里每一项都带 `status` 与 `why`。
   ⇒ 文档里的判定表**直接引用**这份 JSON ⇒ 数字只有**一处**（机器产出），
   文档**不复述**数字（避免「两份实测说法互相矛盾」）。

⚠️ **判定口径写在代码里**（不是散文）：每一条 check 都有 `id` 与 `status`。

用法：
    python3 Scripts/collect-ui-hard-gates.py \
        --slint-bin <path> --tauri-bin <path> \
        --out docs/design/stage1-ui-hard-gates-evidence/<date>-hard-gates.json

    # 视觉回归基线第一次跑会**生成**基线；之后再跑就是**比对**。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAND = os.path.join(ROOT, "apps", "ui-candidates")
EVIDENCE_DIR = os.path.join(ROOT, "docs", "design", "stage1-ui-hard-gates-evidence")
BASELINE_DIR = os.path.join(EVIDENCE_DIR, "baseline")

# —— 总纲 `11 的预算（**唯一写死在这里的数字** ⇒ 文档只引用它）——
SEARCH_P95_BUDGET_MS = 50.0
SELECTION_P95_BUDGET_MS = 50.0

# 视觉回归的像素差阈值（**相对基线的差异像素占比**）
# ⚠️ **默认 0（逐像素相同才算过）**：
#   实测：加了一个焦点光标 ⇒ 差异 0.0061% ⇒ 在 0.5% 阈值下**被放过**
#   ⇒ 阈值太松 ⇒ 基线**抓不住**真实变化 ⇒ 基线就白做了。
#   ⇒ 现在：**任何像素不同都算失败** ⇒ 「基线要更新」必须是一个**显式动作**
#   （§--update-baseline§），而不是被阈值悄悄放过。
VISUAL_DIFF_RATIO = 0.0
# 字号缩放的判定：放大后「有墨迹的行数」必须变多（**动态字体的可测后果**）
FONT_SCALE_MIN_ROW_GROWTH = 1.0
#: 「**显式**更新视觉基线」模式（只生成基线、**不做判定**）。
#: ⚠️ 原来用「阈值置负」当开关 ⇒ ① compare_png 里那个分支**永远不可达**（不可达代码）
#:   ② 更新模式下写进 JSON 的 budgets.visual_diff_ratio 变成**负数**（假记录）
#: ⇒ 现在改成**独立的显式开关** ⇒ 阈值恒为真值、比对分支恒可达。
UPDATE_BASELINE = False


class Runner:
    def __init__(self) -> None:
        self.checks: list[dict] = []

    # ⚠️ **/ 之后是仅位置参数** ⇒ 证据字典里的 §status§ / §why§ 键**不会**与形参撞名
    #   （第一版就是撞名 ⇒ TypeError；这是「证据键」与「API 形参」两套命名空间的隔离）
    def record(self, check_id: str, gate: str, candidate: str, status: str, why: str, /, **extra) -> None:
        item = {"id": check_id, "gate": gate, "candidate": candidate, "status": status, "why": why}
        item.update(extra)
        self.checks.append(item)

    def ok(self, check_id, gate, candidate, why, /, **extra) -> None:
        self.record(check_id, gate, candidate, "pass", why, **extra)

    def fail(self, check_id, gate, candidate, why, /, **extra) -> None:
        self.record(check_id, gate, candidate, "fail", why, **extra)

    def not_measured(self, check_id, gate, candidate, why, /, **extra) -> None:
        self.record(check_id, gate, candidate, "not_measured", why, **extra)

    def failures(self) -> list[dict]:
        return [c for c in self.checks if c["status"] == "fail"]


def run(cmd: list[str], timeout: int = 120, cwd: str | None = None) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd
        )
    except subprocess.TimeoutExpired:
        return 124, "", "超时"
    except FileNotFoundError as err:
        return 127, "", str(err)
    return proc.returncode, proc.stdout, proc.stderr


def json_line(text: str) -> dict:
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("{"):
            return json.loads(line)
    raise ValueError("没有找到 JSON 行：" + text[:200])


# ── 视觉回归基线 ───────────────────────────────────────────────────────────


def compare_png(new_path: str, baseline_path: str) -> dict:
    """像素差（**有判别力**：真改了就会报差异）。

    ⚠️ **第三十六轮独立核验 High-1 / High-2 实测修法**：
      · 缺 Pillow ⇒ `not_measured`（**不是** pass）
      · **基线不存在 ⇒ `not_measured`**（**绝不静默重建基线**）
        ⇒ 否则「基线被删」这个回归信号会被「顺手造一份基线」的动作吃掉 ⇒ 永远绿
        ⇒ 生成基线必须是**显式动作**（`--update-baseline`）。
    """
    try:
        from PIL import Image, ImageChops
    except ImportError:
        return {"status": "not_measured", "why": "没有 PIL（装 pillow 才能做像素差）"}
    if not os.path.isfile(baseline_path):
        return {
            "status": "not_measured",
            "why": "视觉回归基线不存在（首次运行或被删）⇒ 本次未做判定"
            "；生成基线要走**显式**动作 --update-baseline",
        }
    new = Image.open(new_path).convert("RGB")
    base = Image.open(baseline_path).convert("RGB")
    if new.size != base.size:
        return {
            "status": "fail",
            "why": f"尺寸变了：基线 {base.size} vs 现在 {new.size}",
        }
    diff = ImageChops.difference(new, base)
    bbox = diff.getbbox()
    changed = 0
    total = new.size[0] * new.size[1]
    gray = diff.convert("L")
    # ⚠️ **用 tobytes**（getdata 在 Pillow 14 里被移除）
    for value in gray.tobytes():
        if value > 8:
            changed += 1
    ratio = changed / total if total else 0.0
    passed = ratio <= VISUAL_DIFF_RATIO
    result = {
        "status": "pass" if passed else "fail",
        "changed_pixels": changed,
        "total_pixels": total,
        "changed_ratio": round(ratio, 6),
        "threshold": VISUAL_DIFF_RATIO,
        "bbox": bbox,
    }
    if not passed:
        result["why"] = (
            f"差异像素 {changed} 个（占比 {ratio:.4%}）> 阈值 {VISUAL_DIFF_RATIO:.4%}"
            "⇒ 视觉回归基线**变了**（若是有意的 UI 改动，用 --update-baseline 显式更新）"
        )
    else:
        result["why"] = f"差异像素 {changed} 个（占比 {ratio:.4%}）≤ 阈值 {VISUAL_DIFF_RATIO:.4%}"
    return result


def strip_slint_comments(source: str) -> str:
    """**去掉 Slint 源码里的注释**（行注释 + 块注释）。

    ⚠️ **为什么必须去注释**（第三十六轮独立核验 Low 实测）：
       源码级判据若直接搜原文 ⇒ **注释里写一句就能满足它**
       （本仓 app.slint 的注释里就写着 animate opacity
       ⇒ 删掉真正的动画块、只留注释，判据仍判通过 ⇒ **判据失灵**）
       ⇒ 判据必须只看**真正的代码**。
    ⚠️ **字符串字面量的内容保留**（那是代码的一部分）⇒ 扫描时整段跳过。
    """
    quote = chr(34)
    slash = chr(92)
    out: list[str] = []
    i = 0
    n = len(source)
    while i < n:
        ch = source[i]
        if ch == quote:
            out.append(ch)
            i += 1
            while i < n:
                out.append(source[i])
                if source[i] == slash and i + 1 < n:
                    out.append(source[i + 1])
                    i += 2
                    continue
                if source[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        if ch == "/" and i + 1 < n and source[i + 1] == "/":
            while i < n and source[i] != chr(10):
                out.append(" ")
                i += 1
            continue
        if ch == "/" and i + 1 < n and source[i + 1] == "*":
            out.append("  ")
            i += 2
            while i + 1 < n and not (source[i] == "*" and source[i + 1] == "/"):
                out.append(chr(10) if source[i] == chr(10) else " ")
                i += 1
            out.append("  ")
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def blank_string_literals(source: str) -> str:
    """**把字符串字面量的内容抹成空格**（保留引号与整体长度）。

    ⚠️ **为什么要抹**（第三十六轮第三轮核验 L-1 实测）：
      源码级判据若用「子串匹配」⇒ **字符串里的字样与真代码里的字样完全等价**
      （写一句 `text: "animate opacity";` 就能冒充真的动画声明 ⇒ 判据被骗过）
      ⇒ 判据必须只看**真正的代码**：注释与字符串内容**都不算**。
    ⚠️ **必须先剥注释再抹字符串**：否则注释里的引号会让字符串边界错乱。
    """
    quote = chr(34)
    slash = chr(92)
    out = list(source)
    i = 0
    n = len(source)
    while i < n:
        if source[i] != quote:
            i += 1
            continue
        i += 1
        while i < n:
            if source[i] == slash and i + 1 < n:
                out[i] = " "
                out[i + 1] = " "
                i += 2
                continue
            if source[i] == quote:
                break
            out[i] = chr(10) if source[i] == chr(10) else " "
            i += 1
        i += 1
    return "".join(out)


def _squash(text: str) -> str:
    """**去掉全部空白**（只用来判断「这段文本里有没有那句话」）。"""
    return "".join(text.split())


def _brace_regions(text: str) -> list[tuple[int, int]]:
    """所有**配平**的花括号区域（开括号位置, 闭括号位置）——**跳过字符串字面量**。"""
    quote = chr(34)
    regions: list[tuple[int, int]] = []
    stack: list[int] = []
    i = 0
    n = len(text)
    in_str = False
    while i < n:
        ch = text[i]
        if in_str:
            if ch == quote:
                in_str = False
            i += 1
            continue
        if ch == quote:
            in_str = True
            i += 1
            continue
        if ch == "{":
            stack.append(i)
        elif ch == "}" and stack:
            regions.append((stack.pop(), i))
        i += 1
    return regions


#: 判据要用的两个「分支声明」（源码里就是这个写法 ⇒ 用它做锚点）。
MOTION_STATIC_DECL = "visible:root.preview-open&&root.reduce-motion;"
MOTION_ANIMATED_DECL = "visible:root.preview-open&&!root.reduce-motion;"
#: 判「这是不是一条 animate 声明」用的正则（作用在**空白已压成单空格**的文本上）。
#: ⚠️ **必须匹配任意被动画属性**（第六轮独立核验 Medium 实测）：
#:    写成 `animate\s+opacity` ⇒ 只认 opacity ⇒ 分支外的 `animate background`
#:    （**合法** Slint ⇒ 编译器收得下）**骗过判据** ⇒ 假绿且**可达**。
MOTION_ANIMATE_RE = re.compile(r"animate\s+[A-Za-z_][A-Za-z0-9_-]*")

#: ⚠️ **「动画落在两个预览分支之外」用的锚点 + 载荷模板**
#:   （第三十六轮**第五轮独立核验 Medium** 实测补进来：
#:    那一类**完全合法**的 Slint 能骗过旧判据 ⇒ 编译器救不了 ⇒ 必须判据自己兜住；
#:    **第六轮独立核验 Medium** 又把被动画属性换成 background ⇒ 同样可达
#:    ⇒ 模板里用 {PROP} 放**被动画的属性名** ⇒ 两种都归这条规则管）
#:   · 锚点：容器级可访问性标签行（app.slint 里**唯一**）
#:   · 载荷：给容器加一个 states + animate（**合法** Slint ⇒ 编译器收得下）
MOTION_OUTSIDE_ANCHOR = 'accessible-label: "召回结果";'
MOTION_OUTSIDE_BLOCK_TEMPLATE = (
    "                        states ["
    + chr(10)
    + "                            shown when root.preview-open : {"
    + chr(10)
    + "                                opacity: 0.5;"
    + chr(10)
    + "                                background: red;"
    + chr(10)
    + "                                in {"
    + chr(10)
    + "                                    animate {PROP} { duration: 240ms; }"
    + chr(10)
    + "                                }"
    + chr(10)
    + "                            }"
    + chr(10)
    + "                        ]"
)


def motion_outside_block(prop: str = "opacity") -> str:
    """构造「分支之外的动画」载荷（**合法** Slint；prop = 被动画的属性名）。"""
    return MOTION_OUTSIDE_BLOCK_TEMPLATE.replace("{PROP}", prop)


#: 「动画在**另一个 .slint 文件**里」的载荷（第六轮独立核验第 7 类实测）。
MOTION_SIBLING_FILE = (
    "export component ExtraMotion inherits Rectangle {"
    + chr(10)
    + "    background: red;"
    + chr(10)
    + "    opacity: 1;"
    + chr(10)
    + "    states [ shown when true : { opacity: 0.5;"
    + chr(10)
    + "        in { animate opacity { duration: 240ms; } } } ]"
    + chr(10)
    + "}"
    + chr(10)
)


def _region_with(text: str, regions: list[tuple[int, int]], decl: str):
    """**最内层**含有该声明的区域（= 那个元素自己的块）。"""
    best = None
    for start, end in regions:
        if decl not in _squash(text[start:end]):
            continue
        if best is None or (end - start) < (best[1] - best[0]):
            best = (start, end)
    return best


def sibling_slint_sources(candidate_root: str, main_file: str) -> dict[str, str]:
    """**递归**找出候选 crate 里除主文件外的全部 `.slint`（**含子目录**）。

    ⚠️ **为什么要递归**（第三十六轮**第七轮独立核验 Medium** 实测）：
       只扫**顶层**目录 ⇒ 子目录（如 `ui/widgets/extra.slint`）里的动画**看不见**
       ⇒ 判据**假绿**且**可达**（Slint 编译器**收得下** ⇒ 救不了）
       ⇒ 所以必须**递归**扫整个候选 crate。
    ⚠️ **范围**：**候选 crate 内**的全部 `.slint`；crate 之外的共享组件不在判据覆盖内
       （**已登记**：见判定表文档 §3.1 的「覆盖范围」）。
    """
    out: dict[str, str] = {}
    main_abs = os.path.abspath(main_file)
    for dirpath, _dirnames, filenames in os.walk(candidate_root):
        for name in sorted(filenames):
            if not name.endswith(".slint"):
                continue
            path = os.path.join(dirpath, name)
            if os.path.abspath(path) == main_abs:
                continue
            try:
                with open(path, encoding="utf-8") as handle:
                    out[os.path.relpath(path, candidate_root)] = handle.read()
            except OSError:
                continue
    return out


def _animate_occurrences(norm: str) -> list[tuple[int, int]]:
    """**全文**里 `animate <属性>` 声明的出现位置。

    ⚠️ **为什么要全文扫**（第三十六轮第五轮独立核验 Medium 实测）：
       原判据只定位**两个预览分支** ⇒ 分支**之外**的动画它**根本看不见**
       ⇒ 而那段动画**照播**（触发条件与 reduce-motion 无关）
       ⇒ 判据会**假绿**（第五轮实测：合法 Slint ⇒ 判据 passed=true + 编译 rc=0）
       ⇒ 现在必须知道**全文**共有几处动画，且它们**都**落在动画分支内。
    """
    return [(m.start(), m.end()) for m in MOTION_ANIMATE_RE.finditer(norm)]


def _position_inside_in_block(text: str, index: int) -> bool:
    """这个位置是否**在 `in { }` 里面**（Slint 1.12：动画只能写在 in 块里）。

    ⚠️ **必须去空白后再认关键字**：norm 里写的是 `in {`
       ⇒ 直接 `endswith("in")` **认不出**（它以空格结尾）
       ⇒ 这里先 `"".join(...split())` 压成 `in{` 再判。
    """
    stack: list[int] = []
    for pos, ch in enumerate(text[:index]):
        if ch == "{":
            stack.append(pos)
        elif ch == "}" and stack:
            stack.pop()
    if not stack:
        return False
    head = "".join(text[: stack[-1]].split())
    if not head.endswith("in"):
        return False
    prefix = head[:-2]
    if prefix == "":
        return True
    last = prefix[-1]
    return not (last.isalnum() or last == "_")


def judge_slint_motion(source: str, sibling_sources: dict[str, str] | None = None) -> dict:
    """**判 Slint 侧的「减少动态效果」**（**源码级判据**）。

    判定内容（四条都要成立）：
      · 静态分支存在（preview-open 且 reduce-motion）且**里面没有**动画声明；
      · 动画分支存在（preview-open 且**非** reduce-motion）；
      · 动画分支里**确实有** animate 声明，且它写在 in { } 里（Slint 1.12 的要求）；
      · **全文**（**任意被动画属性**）的每一处动画都在动画分支里、且都写在 in { } 里
        （**分支之外的动画它照播**）；
      · **候选 crate 内其它 .slint 文件**里**没有**动画（采集器**递归**扫整个 crate
        后**一并**交给判据 ⇒ **含子目录**）⇒ **保守**：只要有动画就**一律拒**
        （**不区分**是否真被 import ⇒ 宁可拒、不可放过）。

    ⚠️ **为什么要按「块」判**：源码级判据若只搜整份文件 ⇒
       **注释里写一句**、或者把动画写进**静态分支**，都能骗过它
       （第三十六轮独立核验 Low 实测）⇒ 现在先**去注释**、再**抹字符串字面量**、再**按块**定位。
    ⚠️ **为什么要扫全文**（第三十六轮**第五轮独立核验 Medium** 实测）：
       只看那两个预览分支 ⇒ 分支**之外**的动画**根本看不见**，而它**照播**
       （触发条件与 reduce-motion 无关）⇒ 判据会**假绿**
       ⇒ 现在要求「**全文**的每一处动画都落在动画分支里、且都写在 in { } 里」。
    ⚠️ **残余失明区（如实登记）**：判据层仍有形态能骗过它
       （标识符冒充 / 缺内层块 / 单引号 / 换行分开 / 反引号）
       ⇒ 但它们在 Slint 1.12.1 的编译器下**全部编不过** ⇒ **不可达**
       ⇒ 实测与逐条诊断见判定表文档 docs/design/stage1-ui-hard-gates.md §3.1。
    ⚠️ **完备性不可由枚举证明**（第六轮独立核验 Medium 实测的教训）：
       这条判据是**文本级代理** ⇒ 任何「新形态」都可能被它放过
       ⇒ **真正的收口是流程**（每次改动都跑判据 + 候选能编译）⇒ 候选必须进 CI。
    """
    # ⚠️ **顺序有讲究**：先剥注释（否则注释里的引号会乱字符串边界）
    #   ⇒ 再抹字符串内容（否则字符串里的字样能冒充代码）
    code = blank_string_literals(strip_slint_comments(source))
    norm = " ".join(code.split())
    regions = _brace_regions(norm)
    static_region = _region_with(norm, regions, MOTION_STATIC_DECL)
    animated_region = _region_with(norm, regions, MOTION_ANIMATED_DECL)
    static_body = _squash(norm[static_region[0] : static_region[1]]) if static_region else ""
    animated_body = _squash(norm[animated_region[0] : animated_region[1]]) if animated_region else ""

    def _inside(region, start, end):
        return region is not None and region[0] <= start and end <= region[1]

    # ⚠️ **全文**的动画出现点（第五轮 Medium 的修法核心 ⇒ 分支之外的动画必须被抓；
    #    正则已放宽到**任意被动画属性** ⇒ 第六轮 Medium 的 animate background 也归它管）
    occurrences = _animate_occurrences(norm)
    in_static = [pair for pair in occurrences if _inside(static_region, *pair)]
    in_animated = [pair for pair in occurrences if _inside(animated_region, *pair)]
    outside = [pair for pair in occurrences if not _inside(animated_region, *pair)]
    not_in_in_block = [
        start for start, _ in occurrences if not _position_inside_in_block(norm, start)
    ]
    # ⚠️ **多文件布局**（第六轮独立核验第 7 类 + 第七轮 Medium 实测）：
    #   判据只**直接解析主文件** app.slint ⇒ 别的 .slint 里的动画它**不会自己去找**
    #   ⇒ 那里面也必须「没有动画」⇒ **保守规则**：sibling 里只要有动画 ⇒ 判不通过
    #     （不区分是否真被 import ⇒ 宁可拒，不可放过）
    #   ⇒ sibling 集合由采集器喂进来（`sibling_slint_sources`：**递归**扫整个候选 crate
    #     ⇒ **含子目录**；只扫顶层 ⇒ 子目录里的动画看不见 ⇒ 假绿且可达）
    sibling_animations = 0
    for _name, _text in (sibling_sources or {}).items():
        sibling_code = blank_string_literals(strip_slint_comments(_text))
        sibling_norm = " ".join(sibling_code.split())
        sibling_animations += len(_animate_occurrences(sibling_norm))
    static_clean = static_region is not None and not in_static
    animated_real = (
        animated_region is not None
        and bool(in_animated)
        and not outside
        and not not_in_in_block
        and sibling_animations == 0
    )
    return {
        "passed": bool(static_clean and animated_real),
        "static_branch": static_region is not None,
        "animated_branch": animated_region is not None,
        "static_has_animate": bool(in_static),
        "animated_has_animate": bool(in_animated),
        "animate_count": len(occurrences),
        "animate_outside_branch": len(outside),
        "animate_not_in_in_block": len(not_in_in_block),
        "sibling_animations": sibling_animations,
    }


def self_test_motion() -> int:
    """**证明「减少动态效果」这条判据有牙齿**（改坏源码 ⇒ 判定必须从通过翻成不通过）。

    ⚠️ **为什么要自测**：这条判据是**源码级**的 ⇒ 最容易被「注释里写一句」骗过
       ⇒ 光跑一遍真实源码**证明不了**它会拒绝假货。
    """
    path = os.path.join(CAND, "clipmemory-ui-slint", "ui", "app.slint")
    try:
        original = open(path, encoding="utf-8").read()
    except OSError as err:
        print("SKIP: 读不到 " + path + "：" + str(err))
        return 0
    cases = []
    cases.append(("原样源码应判为通过", judge_slint_motion(original)["passed"], True))
    without = original.replace("animate opacity { duration: 120ms; }", "")
    cases.append(
        ("删掉真动画块（只留注释里的字样）必须不通过",
         judge_slint_motion(without)["passed"],
         False),
    )
    polluted = original.replace(
        "visible: root.preview-open && root.reduce-motion;",
        "visible: root.preview-open && root.reduce-motion; animate opacity { duration: 120ms; }",
    )
    cases.append(("把动画塞进静态分支必须不通过", judge_slint_motion(polluted)["passed"], False))
    ungated = original.replace(
        "visible: root.preview-open && !root.reduce-motion;",
        "visible: root.preview-open && root.reduce-motion;",
    )
    cases.append(
        ("动画分支不再被 reduce-motion 关掉必须不通过",
         judge_slint_motion(ungated)["passed"],
         False),
    )
    # ⚠️ **第 5 条（第三十六轮第三轮核验 L-1 实测补进来）**：
    #   **字符串字面量**冒充动画声明 ⇒ 子串匹配会被骗过 ⇒ 必须判不通过。
    literal = original.replace(
        "animate opacity { duration: 120ms; }",
        "text: \"animate opacity\";",
    )
    cases.append(
        ("用字符串字面量冒充 animate 必须不通过",
         judge_slint_motion(literal)["passed"],
         False),
    )
    # ⚠️ **第 6 条（第三十六轮**第五轮独立核验 Medium** 实测补进来）**：
    #   **完全合法**的 Slint：把另一个动画放到两个预览分支**之外**
    #   ⇒ 旧判据只盯那两个分支 ⇒ **看不见**它 ⇒ 会**假绿**（编译器也救不了：它收得下）
    #   ⇒ 现在判据必须**全文**扫 ⇒ 判不通过。
    if original.count(MOTION_OUTSIDE_ANCHOR) != 1:
        print("SKIP: 「分支之外的动画」锚点在 app.slint 里不唯一 ⇒ 这条自测跳过")
    else:
        outside = original.replace(
            MOTION_OUTSIDE_ANCHOR,
            MOTION_OUTSIDE_ANCHOR + chr(10) + motion_outside_block("opacity"),
        )
        cases.append(
            ("把动画放到两个预览分支之外（合法 Slint）必须不通过",
             judge_slint_motion(outside)["passed"],
             False),
        )
        # ⚠️ **第 7 条（第三十六轮**第六轮独立核验 Medium** 实测补进来）**：
        #   同上，但**被动画的属性不是 opacity**（animate background）
        #   ⇒ 旧收紧只认 animate opacity ⇒ **看不见** ⇒ 假绿且**可达**（编译器收得下）
        #   ⇒ 现在正则匹配**任意**被动画属性 ⇒ 判不通过。
        outside_bg = original.replace(
            MOTION_OUTSIDE_ANCHOR,
            MOTION_OUTSIDE_ANCHOR + chr(10) + motion_outside_block("background"),
        )
        cases.append(
            ("把 animate background 放到两个预览分支之外必须不通过",
             judge_slint_motion(outside_bg)["passed"],
             False),
        )
    # ⚠️ **第 8 条（第三十六轮**第六轮独立核验第 7 类** 实测补进来）**：
    #   动画在**另一个 .slint 文件**里（import 进来的）⇒ 判据只读 app.slint 一个文件
    #   ⇒ 旧判据**看不见** ⇒ 假绿且**可达** ⇒ 现在**保守拒**
    #     （**候选 crate 内其它 .slint（含子目录）**里有动画 ⇒ 不通过）。
    cases.append(
        ("动画放在另一个 .slint 文件里必须不通过",
         judge_slint_motion(original, {"extra.slint": MOTION_SIBLING_FILE})["passed"],
         False),
    )
    # ⚠️ **第 9 条（第三十六轮**第七轮独立核验 Medium** 实测补进来）**：
    #   **子目录**里的 .slint 也必须被找到（原先只扫顶层 ⇒ 子目录里的动画**看不见** ⇒ 假绿）
    tmp_root = tempfile.mkdtemp(prefix="cm3-motion-selftest-")
    try:
        os.makedirs(os.path.join(tmp_root, "ui", "widgets"))
        with open(os.path.join(tmp_root, "ui", "app.slint"), "w", encoding="utf-8") as handle:
            handle.write(original)
        with open(
            os.path.join(tmp_root, "ui", "widgets", "extra.slint"), "w", encoding="utf-8"
        ) as handle:
            handle.write(MOTION_SIBLING_FILE)
        found = sibling_slint_sources(
            tmp_root, os.path.join(tmp_root, "ui", "app.slint")
        )
        cases.append(
            ("子目录里的 .slint 也必须被找到（否则它的动画看不见）",
             "ui/widgets/extra.slint" in found and bool(found["ui/widgets/extra.slint"].strip()),
             True),
        )
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)
    failed = False
    for label, got, want in cases:
        ok = got == want
        print(("OK: " if ok else "FAIL: ") + label + "（实测=" + str(got) + " 期望=" + str(want) + "）")
        failed = failed or not ok
    return 1 if failed else 0

def record_visual(runner: Runner, check_id: str, gate: str, candidate: str, result: dict) -> None:
    """**视觉判定的状态映射**（**唯一出口**）。

    ⚠️ **第三十六轮独立核验 High-1 实测**：原先这里是
      `if status == "fail": fail else: ok` ⇒ `not_measured` 被记成 `pass`
      ⇒ 「没测到」被算成「通过」⇒ **假绿**（而外层守卫看不见：JSON 说 pass ⇒ 现算出 pass）。
    ⇒ 现在三分支各走各的登记方法：**fail / not_measured / pass 不混**。
    """
    status = result.get("status", "not_measured")
    detail = {k: v for k, v in result.items() if k not in ("why", "status")}
    why = result.get("why", "")
    if status == "fail":
        runner.fail(check_id, gate, candidate, why, **detail)
    elif status == "pass":
        runner.ok(check_id, gate, candidate, why, **detail)
    else:
        runner.not_measured(check_id, gate, candidate, why, **detail)


def ink_rows(png_path: str) -> int:
    """**有墨迹的行数**（用来判定「动态字体真的把字变大了」）。"""
    try:
        from PIL import Image
    except ImportError:
        return -1
    image = Image.open(png_path).convert("L")
    width, height = image.size
    pixels = image.load()
    rows = 0
    for y in range(height):
        for x in range(width):
            if pixels[x, y] < 140:
                rows += 1
                break
    return rows


def ppm_to_png(ppm_path: str, png_path: str) -> bool:
    try:
        from PIL import Image
    except ImportError:
        return False
    if not os.path.isfile(ppm_path):
        return False
    Image.open(ppm_path).convert("RGB").save(png_path)
    return True


def find_chromium() -> str:
    """**找一个能用的 Chromium**（playwright 自带的版本可能与本机已装的不匹配）。

    ⚠️ **为什么要自己找**：playwright 按版本号找浏览器
      （例：装的是 1.64.1 ⇒ 要 chromium-1255，而本机装的是 chromium-1248）
      ⇒ 版本对不上就报「Executable doesn't exist」
      ⇒ **找不到就明说「未测」**，不去偷偷下载（下载会改用户机器）。
    """
    import glob

    roots = [
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH", ""),
        os.path.expanduser("~/Library/Caches/ms-playwright"),
        os.path.expanduser("~/.workbuddy/browsers/ms-playwright"),
    ]
    patterns = [
        "chromium-*/chrome-mac*/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
        "chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium",
        "chromium_headless_shell-*/chrome-headless-shell-mac-*/chrome-headless-shell",
    ]
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for pattern in patterns:
            hits = sorted(glob.glob(os.path.join(root, pattern)))
            if hits:
                return hits[-1]
    return ""


#: **浏览器的启动参数**（可被环境变量覆盖）。
#: ⚠️ **为什么需要 `--single-process --no-zygote`**（第三十六轮实测）：
#:   在**受限沙箱**里，Chromium 默认的多进程 + Mach 端口 rendezvous
#:   会被系统拒绝（`bootstrap_check_in … Permission denied (1100)`
#:   ⇒ 浏览器**根本起不来** ⇒ 浏览器相关的检查只能记「未测」）。
#:   ⇒ 单进程模式**不需要注册 Mach 端口** ⇒ 在这种环境里也能跑通（实测 DOM 正确输出）。
#: ⚠️ 这**只影响能否启动**，不影响被测的前端行为（渲染树 / IME / 键盘 / 截图都是真跑）。
CHROMIUM_ARGS: list[str] = [
    "--no-sandbox",
    "--disable-gpu",
    "--single-process",
    "--no-zygote",
]


def chromium_launch_kwargs() -> tuple[dict, str]:
    """**启动 Chromium 的参数**（可执行文件 + 启动参数 + **渲染器种类**）。

    ⚠️ **可执行文件优先用 headless shell**：它在受限环境里更不容易踩到
      app bundle 的 Mach 注册限制 ⇒ 起不来的概率更低。
    ⚠️ **必须回报「渲染器种类」**：不同渲染器（Chrome for Testing vs headless shell）
      **画出来的像素不完全一样** ⇒ 视觉基线**不能跨渲染器比**
      ⇒ 基线按渲染器分文件存 ⇒ 跨渲染器比较是**不可能的**，不是「失败」。
    """
    import glob

    override = os.environ.get("CM3_CHROMIUM_BIN", "").strip()
    if override and os.path.isfile(override):
        return {"executable_path": override, "args": list(CHROMIUM_ARGS)}, "chromium"
    roots = [
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH", ""),
        os.path.expanduser("~/Library/Caches/ms-playwright"),
        os.path.expanduser("~/.workbuddy/browsers/ms-playwright"),
    ]
    shell_pattern = "chromium_headless_shell-*/chrome-headless-shell-mac-*/chrome-headless-shell"
    app_patterns = [
        "chromium-*/chrome-mac*/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
        "chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium",
    ]
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        hits = sorted(glob.glob(os.path.join(root, shell_pattern)))
        if hits:
            return (
                {"executable_path": hits[-1], "args": list(CHROMIUM_ARGS)},
                "headless-shell",
            )
    executable = find_chromium()
    if executable:
        return {"executable_path": executable, "args": list(CHROMIUM_ARGS)}, "chromium"
    return {"args": list(CHROMIUM_ARGS)}, "chromium"

# ── Tauri 候选的浏览器自动化（Chromium）──────────────────────────────────


def chromium_probe(tauri_bin: str, work_dir: str, runner: Runner) -> dict:
    """**真实浏览器里跑候选的前端** ⇒ UI 自动化 + IME + 可访问性 + 截图。

    ⚠️ **为什么用 HTTP 而不是 file://**：Chromium 禁止 file:// 的 module 导入。
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        runner.not_measured(
            "G4-TAURI-AUTO",
            "G4",
            "tauri",
            "没有 playwright（装 playwright + chromium 才能做浏览器自动化）",
        )
        return {}

    ui_dir = os.path.join(CAND, "clipmemory-ui-tauri", "ui")
    served = os.path.join(work_dir, "tauri-ui")
    shutil.copytree(ui_dir, served)

    # —— 候选自己的状态（**用候选二进制产出** ⇒ 前端看到的就是候选真会看到的）——
    rc, view_json, err = run([tauri_bin, "--dump-json", "--corpus", "200"])
    if rc != 0:
        runner.fail("G4-TAURI-AUTO", "G4", "tauri", f"候选 --dump-json 退出码 {rc}：{err.strip()}")
        return {}
    rc, tokens_out, err = run([tauri_bin, "--tokens", "--theme", "light"])
    if rc != 0:
        runner.fail("G4-TAURI-AUTO", "G4", "tauri", f"候选 --tokens 退出码 {rc}：{err.strip()}")
        return {}
    token_css = ":root {\n"
    for line in tokens_out.splitlines():
        if "=" in line:
            name, _, value = line.partition("=")
            token_css += f"  {name.strip()}: {value.strip()};\n"
    token_css += "}\n"

    stub = {
        "view": view_json.strip(),
        "tokens_css": token_css,
        "meta": {"theme": "light", "fontScale": 1.0, "reduceMotion": False},
        "calls": [],
    }
    preview_html = """<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><title>CM3 preview</title>
<link rel="stylesheet" href="app.css"></head>
<body><div id="root"></div>
<script>
window.__CM3_STUB_DATA__ = __STUB_JSON__;
window.__CM3_STUB__ = {calls: []};
window.__TAURI__ = {
  core: {
    invoke: (command, args) => {
      const stub = window.__CM3_STUB_DATA__;
      if (command === "get_view") { return Promise.resolve(stub.view); }
      if (command === "tokens_css") { return Promise.resolve(stub.tokens_css); }
      if (command === "render_meta") { return Promise.resolve(stub.meta); }
      window.__CM3_STUB__.calls.push({command: command, args: args || null});
      return Promise.resolve(stub.view);
    }
  }
};
const s = document.createElement("script");
s.type = "module";
s.src = "app.js";
document.body.appendChild(s);
</script>
</body></html>
""".replace("__STUB_JSON__", json.dumps(stub, ensure_ascii=False))
    with open(os.path.join(served, "preview.html"), "w", encoding="utf-8") as handle:
        handle.write(preview_html)

    # ⚠️ **用 Playwright 的请求拦截当静态服务器**
    #   （真起 http.server 在本机会被沙箱挡掉 ⇒ 连接超时）
    #   ⇒ 不依赖网络、不依赖端口、也不会被防火墙拦。
    # ⚠️ **MIME 类型必须对**（Chromium 拒绝用 text/plain 加载 module 脚本）
    MIME = {
        ".html": "text/html; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".mjs": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".json": "application/json; charset=utf-8",
    }

    def serve(route):
        name = route.request.url.split("/")[-1] or "index.html"
        target = os.path.join(served, name)
        if os.path.isfile(target):
            ext = os.path.splitext(name)[1].lower()
            route.fulfill(
                status=200,
                body=open(target, "rb").read(),
                content_type=MIME.get(ext, "application/octet-stream"),
            )
        else:
            route.fulfill(status=404, body="not found")

    try:
        with sync_playwright() as pw:
            launch_kwargs, browser_kind = chromium_launch_kwargs()
            try:
                browser = pw.chromium.launch(**launch_kwargs)
            except Exception as err:  # noqa: BLE001 ⇒ 拿不到浏览器就明说「未测」
                # ⚠️ **再试一次默认路径**（playwright 自带的那个可能可用）
                try:
                    browser = pw.chromium.launch(args=list(CHROMIUM_ARGS))
                    browser_kind = "chromium"
                except Exception as err2:  # noqa: BLE001
                    runner.not_measured(
                        "G4-TAURI-AUTO",
                        "G4",
                        "tauri",
                        f"起不来 Chromium：{err2}",
                    )
                    return {}
            browser_info = {
                "kind": browser_kind,
                "executable_path": launch_kwargs.get("executable_path", "")
                or "（playwright 默认）",
                "args": list(CHROMIUM_ARGS),
            }
            page = browser.new_page(viewport={"width": 720, "height": 320})
            page.route("**/*", serve)
            page.goto("http://cm3.local/preview.html")
            page.wait_for_selector('[data-role="strip"]', timeout=15000)
            # ⚠️ **等前端彻底静下来**（boot() 是异步的 ⇒ 监听挂上之前不该发事件）
            page.wait_for_timeout(400)

            # —— 截图（视觉回归的像素来源）——
            shot = os.path.join(work_dir, "tauri-gui.png")
            page.screenshot(path=shot)

            # —— 可访问性语义（**渲染树里真的有没有**）——
            aria = page.evaluate(
                """() => {
                  const strip = document.querySelector('[data-role="strip"]');
                  const row = document.querySelector('[data-role="row"]');
                  const input = document.querySelector('[data-role="query"]');
                  return {
                    strip_role: strip ? strip.getAttribute("role") : null,
                    strip_label: strip ? strip.getAttribute("aria-label") : null,
                    row_role: row ? row.getAttribute("role") : null,
                    row_selected: row ? row.getAttribute("aria-selected") : null,
                    row_label: row ? row.getAttribute("aria-label") : null,
                    input_tag: input ? input.tagName : null,
                    input_label: input ? input.getAttribute("aria-label") : null,
                    row_count: document.querySelectorAll('[data-role="row"]').length,
                  };
                }"""
            )

            # —— **真 IME 组合态**（中文）——
            page.evaluate(
                """() => {
                  const input = document.querySelector('[data-role="query"]');
                  input.focus();
                  input.dispatchEvent(new CompositionEvent("compositionstart", {data: "", bubbles: true}));
                  input.value = "日本";
                  input.dispatchEvent(new CompositionEvent("compositionend", {data: "日本", bubbles: true}));
                }"""
            )
            page.wait_for_timeout(300)
            ime_calls = page.evaluate("() => window.__CM3_STUB__.calls")

            # —— **减少动态效果**（**运行期实测**：读计算样式）——
            motion = page.evaluate(
                """() => {
                  const preview = document.querySelector('[data-role="preview"]');
                  const before = getComputedStyle(preview).transitionDuration;
                  document.documentElement.dataset.reduceMotion = "1";
                  const after = getComputedStyle(preview).transitionDuration;
                  document.documentElement.dataset.reduceMotion = "0";
                  return {before: before, after: after};
                }"""
            )

            # —— **真键盘**（Escape / 方向键）——
            page.evaluate(
                """() => {
                  const input = document.querySelector('[data-role="query"]');
                  input.focus();
                  input.dispatchEvent(new KeyboardEvent("keydown", {key: "ArrowRight", bubbles: true}));
                }"""
            )
            page.wait_for_timeout(300)
            key_calls = page.evaluate("() => window.__CM3_STUB__.calls")

            browser.close()
    except Exception as err:  # noqa: BLE001 —— 浏览器探针崩了也要**留下未测记录**，不能整轮崩掉
        runner.not_measured("G4-TAURI-AUTO", "G4", "tauri", f"浏览器探针异常：{err}")
        return {}
    finally:
        pass

    # ⚠️ **G4-TAURI-AUTO 必须在**每条路径**上都出现**（成功 / 缺依赖 / 异常）
    #   ⇒ 否则「浏览器自动化到底跑没跑」在 JSON 里**没有记录**（第三十六轮核验 Medium 实测）。
    runner.ok(
        "G4-TAURI-AUTO",
        "G4",
        "tauri",
        "真浏览器里跑通了候选的前端（可访问性 / IME / 键盘 / 截图）",
    )

    ime_query = None
    for call in ime_calls:
        if call["command"] == "set_query" and call["args"]:
            ime_query = call["args"].get("text")
    key_names = [
        call["args"].get("name")
        for call in key_calls
        if call["command"] == "apply_event" and call["args"]
    ]
    return {
        "screenshot": shot,
        "browser": browser_info,
        "aria": aria,
        "ime_query": ime_query,
        "key_events": key_names,
        "motion": motion,
    }


# ── 主流程 ─────────────────────────────────────────────────────────────────


def collect_slint(slint_bin: str, runner: Runner, work_dir: str) -> dict:
    out: dict = {}

    # —— 硬门 2：10K 语料的检索 / 键盘 / 物化行数 ——
    rc, bench_out, err = run([slint_bin, "--bench"])
    if rc != 0:
        runner.fail("G2-SLINT-BENCH", "G2", "slint", f"--bench 退出码 {rc}：{err.strip()}")
        return out
    report = json_line(bench_out)
    out["bench"] = report
    if report["materialized_rows"] <= report["window_limit"] and report["materialized_rows"] < report["corpus_size"]:
        runner.ok(
            "G2-SLINT-VIRTUAL",
            "G2",
            "slint",
            f"10K 语料只物化 {report['materialized_rows']} 行（窗口大小）",
            materialized_rows=report["materialized_rows"],
            total_visible=report["total_visible"],
        )
    else:
        runner.fail(
            "G2-SLINT-VIRTUAL",
            "G2",
            "slint",
            f"物化行数 {report['materialized_rows']} 不是窗口大小（虚拟化没发生）",
        )
    if report["search_p95_ms"] <= SEARCH_P95_BUDGET_MS:
        runner.ok(
            "G2-SLINT-SEARCH",
            "G2",
            "slint",
            f"检索 P95 {report['search_p95_ms']:.3f} ms ≤ 预算 {SEARCH_P95_BUDGET_MS} ms",
            p95_ms=report["search_p95_ms"],
        )
    else:
        runner.fail(
            "G2-SLINT-SEARCH",
            "G2",
            "slint",
            f"检索 P95 {report['search_p95_ms']:.3f} ms > 预算 {SEARCH_P95_BUDGET_MS} ms",
        )
    if report["selection_p95_ms"] <= SELECTION_P95_BUDGET_MS:
        runner.ok(
            "G2-SLINT-SELECT",
            "G2",
            "slint",
            f"键盘选中 P95 {report['selection_p95_ms']:.3f} ms ≤ 预算 {SELECTION_P95_BUDGET_MS} ms",
            p95_ms=report["selection_p95_ms"],
        )
    else:
        runner.fail(
            "G2-SLINT-SELECT",
            "G2",
            "slint",
            f"键盘选中 P95 {report['selection_p95_ms']:.3f} ms > 预算 {SELECTION_P95_BUDGET_MS} ms",
        )

    # —— 硬门 5：锁定态 ——
    rc, locked_out, err = run([slint_bin, "--dump", "--locked"])
    if rc != 0:
        runner.fail("G5-SLINT-LOCK", "G5", "slint", f"--dump --locked 退出码 {rc}")
    else:
        checks = {
            "count=-": "count=-" in locked_out,
            "locked=1": "locked=1" in locked_out,
            "no rows": "row " not in locked_out,
            "no plaintext": "语料" not in locked_out and "sentinel" not in locked_out,
            "empty status": "status=\n" in locked_out,
        }
        bad = [k for k, v in checks.items() if not v]
        if bad:
            runner.fail("G5-SLINT-LOCK", "G5", "slint", f"锁定态判据不满足：{bad}")
        else:
            runner.ok("G5-SLINT-LOCK", "G5", "slint", "锁定态：无条目、无计数、无明文")

    # —— 硬门 6：深浅色 / 动态字体 / 减少动效 ——
    rc, light_out, _ = run([slint_bin, "--tokens", "--theme", "light"])
    rc2, dark_out, _ = run([slint_bin, "--tokens", "--theme", "dark"])
    if rc == 0 and rc2 == 0:
        light = dict(line.split("=", 1) for line in light_out.splitlines() if "=" in line)
        dark = dict(line.split("=", 1) for line in dark_out.splitlines() if "=" in line)
        differing = [k for k in light if light[k] != dark.get(k)]
        if differing:
            runner.ok(
                "G6-SLINT-THEME",
                "G6",
                "slint",
                f"深浅两套令牌在 {len(differing)} 个角色上取值不同",
                differing_roles=len(differing),
            )
        else:
            runner.fail("G6-SLINT-THEME", "G6", "slint", "深浅两套令牌完全相同（深色没生效）")
    else:
        runner.fail("G6-SLINT-THEME", "G6", "slint", "--tokens 退出码不对")

    # —— 动态字体：放大字号 ⇒ 墨迹行数变多（**可测后果**）——
    frames = {}
    for scale in ("1.0", "1.6"):
        ppm = os.path.join(work_dir, f"slint-scale-{scale}.ppm")
        rc, _, err = run([slint_bin, "--render-frame", ppm, "--corpus", "60", "--font-scale", scale])
        if rc != 0:
            runner.fail("G6-SLINT-FONTSCALE", "G6", "slint", f"--render-frame 退出码 {rc}：{err.strip()}")
            break
        png = os.path.join(work_dir, f"slint-scale-{scale}.png")
        if not ppm_to_png(ppm, png):
            runner.not_measured("G6-SLINT-FONTSCALE", "G6", "slint", "没有 PIL（无法转 PNG）")
            break
        frames[scale] = png
    if len(frames) == 2:
        rows_small = ink_rows(frames["1.0"])
        rows_big = ink_rows(frames["1.6"])
        out["font_scale_ink_rows"] = {"1.0": rows_small, "1.6": rows_big}
        if rows_big > rows_small * FONT_SCALE_MIN_ROW_GROWTH:
            runner.ok(
                "G6-SLINT-FONTSCALE",
                "G6",
                "slint",
                f"字号 1.0→1.6：有墨迹的行数 {rows_small}→{rows_big}（字确实变大了）",
            )
        else:
            runner.fail(
                "G6-SLINT-FONTSCALE",
                "G6",
                "slint",
                f"字号放大后墨迹行数没变（{rows_small}→{rows_big}）⇒ 字号缩放没生效",
            )

    # —— 硬门 4：视觉回归基线（**离屏渲染** ⇒ 不依赖图形会话）——
    ppm = os.path.join(work_dir, "slint-frame.ppm")
    rc, _, err = run([slint_bin, "--render-frame", ppm, "--corpus", "60"])
    if rc != 0:
        runner.fail("G4-SLINT-VISUAL", "G4", "slint", f"--render-frame 退出码 {rc}：{err.strip()}")
    else:
        png = os.path.join(work_dir, "slint-frame.png")
        if not ppm_to_png(ppm, png):
            runner.not_measured("G4-SLINT-VISUAL", "G4", "slint", "没有 PIL（无法转 PNG）")
        else:
            baseline = os.path.join(BASELINE_DIR, "slint-offscreen.png")
            if UPDATE_BASELINE:
                # ⚠️ **显式更新基线**：本次**不做判定**（更新 ≠ 判定）
                # ⚠️ 只有**真的要写基线**时才建目录 ⇒ 正常模式**不在仓内留下空目录**。
                os.makedirs(BASELINE_DIR, exist_ok=True)
                shutil.copyfile(png, baseline)
                result = {
                    "status": "not_measured",
                    "why": "本次是**显式更新基线**（--update-baseline）⇒ 未做判定",
                }
            else:
                result = compare_png(png, baseline)
            record_visual(runner, "G4-SLINT-VISUAL", "G4", "slint", result)
            out["visual"] = result

    # —— 硬门 6：**减少动态效果**（**源码级判据**，见 §why）——
    slint_ui = os.path.join(CAND, "clipmemory-ui-slint", "ui", "app.slint")
    motion_source = None
    try:
        motion_source = open(slint_ui, encoding="utf-8").read()
    except OSError as err:
        runner.fail("G6-SLINT-MOTION", "G6", "slint", f"读不到 {slint_ui}：{err}")
    if motion_source is not None:
        # ⚠️ **多文件布局**（第六轮独立核验第 7 类 + 第七轮 Medium 实测）：
        #   判据只**直接解析主文件** ⇒ 别的 .slint 里的动画它不会自己去找
        #   ⇒ 把候选 crate 内**其它全部** .slint（**递归** ⇒ 含子目录）一并交给判据
        #   ⇒ 判据对它们用**保守规则**（有动画就拒）⇒ 不区分是否真被 import。
        sibling_sources = sibling_slint_sources(
            os.path.join(CAND, "clipmemory-ui-slint"), slint_ui
        )
        verdict = judge_slint_motion(motion_source, sibling_sources)
        if verdict["passed"]:
            runner.ok(
                "G6-SLINT-MOTION",
                "G6",
                "slint",
                "预览面板分静态/动画两个分支：减少动态效果时**不画带动画的那个**"
                "（**源码级判据**：先**去注释**、再**抹字符串字面量**、再**按元素块**定位；"
                "动画必须写在 in { } 里 —— Slint 的动画时长无法确定性计时，故不按帧差判定；"
                "**全文**（**任意被动画属性**）的每一处动画都必须落在动画分支里"
                "（分支之外的动画它照播 ⇒ 判不通过）；候选 crate 内的**其它全部** .slint"
                "（**含子目录**）里也**不许有动画**（判据只直接解析主文件 ⇒ 别的 .slint 里的"
                "动画它不会自己去找 ⇒ 保守拒）；"
                "**残余失明区**：判据层仍有形态能骗过（详见判定表文档 §3.1），"
                "它们在 Slint 1.12.1 的编译器下**编不过** ⇒ 不可达；"
                "但判据是**文本级代理** ⇒ 完备性**不可由枚举证明** ⇒ 收口靠**流程**"
                "（每次改动都跑判据 + 候选能编译 ⇒ 候选必须进 CI））",
            )
        else:
            runner.fail(
                "G6-SLINT-MOTION",
                "G6",
                "slint",
                "减少动态效果没有真实的拦截对象"
                f'（静态分支存在={verdict["static_branch"]} '
                f'静态分支无动画={not verdict["static_has_animate"]} '
                f'动画分支存在={verdict["animated_branch"]} '
                f'动画分支有动画={verdict["animated_has_animate"]} '
                f'全文动画处数={verdict["animate_count"]} '
                f'分支之外={verdict["animate_outside_branch"]} '
                f'不在 in 块里={verdict["animate_not_in_in_block"]} '
                f'候选 crate 内其它 .slint（含子目录）里的动画={verdict["sibling_animations"]}）',
            )
    # —— 硬门 4：**键盘自动化**（真事件派发 ⇒ 测的是 .slint 接线本身）——
    rc, auto_out, err = run([slint_bin, "--auto-keys"])
    if rc != 0:
        runner.fail("G4-SLINT-AUTO", "G4", "slint", f"--auto-keys 退出码 {rc}：{err.strip()}")
    else:
        selected_rows = [
            line for line in auto_out.splitlines() if "selected=1" in line and line.startswith("row ")
        ]
        headless_selected = [
            line
            for line in run([slint_bin, "--dump"])[1].splitlines()
            if "selected=1" in line and line.startswith("row ")
        ]
        if not selected_rows:
            runner.fail("G4-SLINT-AUTO", "G4", "slint", "自动按键后没有任何行被选中")
        elif selected_rows == headless_selected:
            runner.fail(
                "G4-SLINT-AUTO",
                "G4",
                "slint",
                "自动按键后选中行与无头基准相同 ⇒ 按键**没有**走到状态机",
            )
        else:
            runner.ok(
                "G4-SLINT-AUTO",
                "G4",
                "slint",
                "真事件派发的方向键改变了选中行（.slint 接线 → bridge → 状态机）",
                selected_row=selected_rows[0].strip(),
            )

    # —— 硬门 4：**基线的覆盖范围**（离屏渲染器不带系统字体 ⇒ CJK 不在基线里）——
    runner.not_measured(
        "G4-SLINT-CJK-BASELINE",
        "G4",
        "slint",
        "Slint 1.12.1 的离屏渲染器默认只有内嵌位图字体（系统字体是可选特性）"
        "⇒ 离屏基线**不含中日韩字形** ⇒ CJK 回归抓不到"
        "（关闭条件：接上系统字体，或改用真窗口截图做基线）",
    )

    # —— 硬门 3：键盘契约（**同一份标准序列**）——
    rc, canonical, err = run([slint_bin, "--dump"])
    if rc != 0:
        runner.fail("G3-SLINT-KEYS", "G3", "slint", f"--dump 退出码 {rc}")
    else:
        needed = ["focus=search", "locked=0", "row 2 id=1", "selected=1"]
        missing = [n for n in needed if n not in canonical]
        if missing:
            runner.fail("G3-SLINT-KEYS", "G3", "slint", f"标准序列的终态不对：缺 {missing}")
        else:
            runner.ok("G3-SLINT-KEYS", "G3", "slint", "标准键盘序列的终态符合契约（选中第 1 项）")

    return out


def collect_tauri(tauri_bin: str, runner: Runner, work_dir: str) -> dict:
    out: dict = {}

    rc, bench_out, err = run([tauri_bin, "--bench"])
    if rc != 0:
        runner.fail("G2-TAURI-BENCH", "G2", "tauri", f"--bench 退出码 {rc}：{err.strip()}")
        return out
    report = json_line(bench_out)
    out["bench"] = report
    if report["materialized_rows"] <= report["window_limit"] and report["materialized_rows"] < report["corpus_size"]:
        runner.ok(
            "G2-TAURI-VIRTUAL",
            "G2",
            "tauri",
            f"10K 语料只物化 {report['materialized_rows']} 行（窗口大小）",
            materialized_rows=report["materialized_rows"],
            total_visible=report["total_visible"],
        )
    else:
        runner.fail("G2-TAURI-VIRTUAL", "G2", "tauri", f"物化行数 {report['materialized_rows']} 不是窗口大小")
    if report["search_p95_ms"] <= SEARCH_P95_BUDGET_MS:
        runner.ok("G2-TAURI-SEARCH", "G2", "tauri", f"检索 P95 {report['search_p95_ms']:.3f} ms ≤ 预算 {SEARCH_P95_BUDGET_MS} ms", p95_ms=report["search_p95_ms"])
    else:
        runner.fail("G2-TAURI-SEARCH", "G2", "tauri", f"检索 P95 {report['search_p95_ms']:.3f} ms > 预算 {SEARCH_P95_BUDGET_MS} ms")
    if report["selection_p95_ms"] <= SELECTION_P95_BUDGET_MS:
        runner.ok("G2-TAURI-SELECT", "G2", "tauri", f"键盘选中 P95 {report['selection_p95_ms']:.3f} ms ≤ 预算 {SELECTION_P95_BUDGET_MS} ms", p95_ms=report["selection_p95_ms"])
    else:
        runner.fail("G2-TAURI-SELECT", "G2", "tauri", f"键盘选中 P95 {report['selection_p95_ms']:.3f} ms > 预算 {SELECTION_P95_BUDGET_MS} ms")

    rc, locked_out, err = run([tauri_bin, "--dump", "--locked"])
    if rc != 0:
        runner.fail("G5-TAURI-LOCK", "G5", "tauri", f"--dump --locked 退出码 {rc}")
    else:
        checks = {
            "count=-": "count=-" in locked_out,
            "locked=1": "locked=1" in locked_out,
            "no rows": "row " not in locked_out,
            "no plaintext": "语料" not in locked_out and "sentinel" not in locked_out,
            "empty status": "status=\n" in locked_out,
        }
        bad = [k for k, v in checks.items() if not v]
        if bad:
            runner.fail("G5-TAURI-LOCK", "G5", "tauri", f"锁定态判据不满足：{bad}")
        else:
            runner.ok("G5-TAURI-LOCK", "G5", "tauri", "锁定态：无条目、无计数、无明文")

    rc, light_out, _ = run([tauri_bin, "--tokens", "--theme", "light"])
    rc2, dark_out, _ = run([tauri_bin, "--tokens", "--theme", "dark"])
    if rc == 0 and rc2 == 0:
        light = dict(line.split("=", 1) for line in light_out.splitlines() if "=" in line)
        dark = dict(line.split("=", 1) for line in dark_out.splitlines() if "=" in line)
        differing = [k for k in light if light[k] != dark.get(k)]
        if differing:
            runner.ok("G6-TAURI-THEME", "G6", "tauri", f"深浅两套令牌在 {len(differing)} 个角色上取值不同", differing_roles=len(differing))
        else:
            runner.fail("G6-TAURI-THEME", "G6", "tauri", "深浅两套令牌完全相同（深色没生效）")
    else:
        runner.fail("G6-TAURI-THEME", "G6", "tauri", "--tokens 退出码不对")

    rc, canonical, err = run([tauri_bin, "--dump"])
    if rc != 0:
        runner.fail("G3-TAURI-KEYS", "G3", "tauri", f"--dump 退出码 {rc}")
    else:
        needed = ["focus=search", "locked=0", "row 2 id=1", "selected=1"]
        missing = [n for n in needed if n not in canonical]
        if missing:
            runner.fail("G3-TAURI-KEYS", "G3", "tauri", f"标准序列的终态不对：缺 {missing}")
        else:
            runner.ok("G3-TAURI-KEYS", "G3", "tauri", "标准键盘序列的终态符合契约（选中第 1 项）")

    # —— 硬门 3 / 4：浏览器自动化（IME + 可访问性 + 截图）——
    probe = chromium_probe(tauri_bin, work_dir, runner)
    if probe:
        out["browser"] = {k: v for k, v in probe.items() if k != "screenshot"}
        aria = probe.get("aria", {})
        if aria.get("strip_role") == "listbox" and aria.get("row_role") == "option":
            runner.ok(
                "G3-TAURI-ARIA",
                "G3",
                "tauri",
                f"渲染树里有 listbox/option 语义（行数 {aria.get('row_count')}）",
                aria=aria,
            )
        else:
            runner.fail("G3-TAURI-ARIA", "G3", "tauri", f"渲染树缺少可访问性语义：{aria}")
        if probe.get("ime_query") == "日本":
            runner.ok("G3-TAURI-IME", "G3", "tauri", "真浏览器里组合结束（compositionend）把「日本」送进了搜索")
        else:
            runner.fail("G3-TAURI-IME", "G3", "tauri", f"IME 组合态没把文字送进搜索（拿到 {probe.get('ime_query')!r}）")
        if "Right" in (probe.get("key_events") or []):
            runner.ok("G3-TAURI-KEYAUTO", "G3", "tauri", "真浏览器里的方向键走到了 bridge（apply_event Right）")
        else:
            runner.fail("G3-TAURI-KEYAUTO", "G3", "tauri", f"真浏览器里的方向键没走到 bridge：{probe.get('key_events')}")

        motion = probe.get("motion") or {}
        if motion.get("before") and motion.get("after") and motion["before"] != motion["after"]:
            runner.ok(
                "G6-TAURI-MOTION",
                "G6",
                "tauri",
                f"预览面板的过渡时长 {motion['before']} → {motion['after']}（减少动态效果时为 0）",
                before=motion["before"],
                after=motion["after"],
            )
        else:
            runner.fail(
                "G6-TAURI-MOTION",
                "G6",
                "tauri",
                f"减少动态效果没改掉过渡时长：{motion}",
            )

        shot = probe.get("screenshot")
        if shot and os.path.isfile(shot):
            # ⚠️ **基线按渲染器分文件**：不同渲染器画出来的像素不完全一样
            #   ⇒ 跨渲染器比较是**没有意义**的 ⇒ 各存各的基线。
            renderer_kind = (probe.get("browser") or {}).get("kind", "chromium")
            baseline = os.path.join(BASELINE_DIR, f"tauri-{renderer_kind}.png")
            if UPDATE_BASELINE:
                # ⚠️ **显式更新基线**：本次**不做判定**（更新 ≠ 判定）
                # ⚠️ 只有**真的要写基线**时才建目录 ⇒ 正常模式**不在仓内留下空目录**。
                os.makedirs(BASELINE_DIR, exist_ok=True)
                shutil.copyfile(shot, baseline)
                result = {
                    "status": "not_measured",
                    "why": "本次是**显式更新基线**（--update-baseline）⇒ 未做判定",
                }
            else:
                result = compare_png(shot, baseline)
            record_visual(runner, "G4-TAURI-VISUAL", "G4", "tauri", result)
            out["visual"] = result
    else:
        # ⚠️ **第三十六轮独立核验 Medium 实测**：浏览器探针整段缺失时，
        #   依赖它的 5 条 check 会**从 JSON 里消失**（而不是记成 not_measured）
        #   ⇒ 缺口被**藏起来** ⇒ 「29 条 check」看起来完整，其实缺了 5 条。
        # ⇒ 现在：**依赖它的每一条都显式记成 not_measured**（缺口不再隐形）。
        for check_id, gate, reason in (
            ("G3-TAURI-ARIA", "G3", "浏览器自动化没跑起来 ⇒ 无障碍语义未测"),
            ("G3-TAURI-IME", "G3", "浏览器自动化没跑起来 ⇒ IME 组合态未测"),
            ("G3-TAURI-KEYAUTO", "G3", "浏览器自动化没跑起来 ⇒ 真实键盘未测"),
            ("G6-TAURI-MOTION", "G6", "浏览器自动化没跑起来 ⇒ 减少动态效果未测"),
            ("G4-TAURI-VISUAL", "G4", "浏览器自动化没跑起来 ⇒ 视觉回归未测"),
        ):
            runner.not_measured(check_id, gate, "tauri", reason)

    return out


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: str) -> str:
    try:
        with open(path, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()
    except OSError:
        return ""


def _capture(cmd: list[str], timeout: int = 120) -> tuple[int, str]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return proc.returncode, proc.stdout
    except (OSError, subprocess.SubprocessError):
        return 127, ""


def _first_line(cmd: list[str], timeout: int = 30) -> str:
    rc, out = _capture(cmd, timeout=timeout)
    lines = [line for line in out.splitlines() if line.strip()]
    return lines[0].strip() if rc == 0 and lines else ""


def _pkg_version(name: str) -> str:
    try:
        from importlib.metadata import version

        return version(name)
    except Exception:  # noqa: BLE001 —— 取不到就如实记空，不猜
        return ""


def _tree_fingerprint(bases: list[str]) -> dict:
    """**源码树指纹**（逐文件 sha256 + 聚合 sha256）。

    ⚠️ **为什么要有它**（第三十六轮独立核验 Low 实测）：
      debug 构建**不是逐字节可复现的** ⇒ 重新编译后二进制的 sha256 就变了
      ⇒ 只记二进制哈希 ⇒ 无法判断「这份证据对应的是不是当前这份源码」
      ⇒ **源码树指纹**才是跨重建稳定的对账锚点。
    ⚠️ **两个候选都算进 bridge 的源码**（它是 path 依赖 ⇒ 二进制也依赖它）。
    """
    entries: list[tuple[str, str]] = []
    for base in bases:
        if os.path.isfile(base):
            entries.append((os.path.relpath(base, ROOT), _sha256_file(base)))
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in ("target", "gen", ".git"))
            for name in sorted(filenames):
                full = os.path.join(dirpath, name)
                if not os.path.isfile(full):
                    continue
                entries.append((os.path.relpath(full, ROOT), _sha256_file(full)))
    entries.sort()
    blob = "".join(rel + ":" + sha + chr(10) for rel, sha in entries)
    return {
        "note": "二进制 sha256 钉住的是**本次采集用的那个产物**（debug 构建不可逐字节复现）"
        "⇒ 跨重建对账请用这里的 aggregate_sha256（源码树）",
        "files": [{"path": rel, "sha256": sha} for rel, sha in entries],
        "aggregate_sha256": _sha256_bytes(blob.encode("utf-8")),
    }

def collect_provenance(
    slint_bin: str, tauri_bin: str, corpus_size: int, browser_used: dict | None = None
) -> dict:
    """**溯源块**（总纲 `14`：git / OS / 工具链 / profile / 语料 hash / 原始输出）。

    ⚠️ **为什么必须有它**：证据文件如果不说清「是哪个 commit、哪个二进制、
    哪份语料、哪套工具链产出的」⇒ 「可复现」就只是一句话 ⇒ 换台机器
    照着文档跑，得到的数字与这份证据**无从对账**。
    ⚠️ **语料 hash 用「全量规范化文本」的 sha256**（不是语料字节的哈希）：
    语料住在 Rust 的 bridge 里（bridge 零外部依赖 ⇒ 用不了 sha2），
    而**两个候选各自的规范化文本是同一份语料的同一投影**
    ⇒ 它的 sha256 **同时**钉住「语料内容」与「两候选确实用的是同一份语料」。
    """
    def git(*args: str) -> str:
        rc, out = _capture(["git", "-C", ROOT, *args])
        return out.strip() if rc == 0 else ""

    def git_raw(*args: str) -> str:
        """**原样**捕获 git 的 stdout（**不 strip**）。

        ⚠️ **为什么单独一个**：`git()` 会 `.strip()` ⇒ **首行的行首空格被吃掉**
           ⇒ 存进 JSON 的那段文本**不是** git 的原文 ⇒ 「原文可现算复核」这句话就不成立。
           ⇒ 这里原样捕获 ⇒ `status_sha256` **就是** `sha256(git status --porcelain=v1 -uall)`。
        """
        rc, out = _capture(["git", "-C", ROOT, *args])
        return out if rc == 0 else ""

    status = git_raw("status", "--porcelain=v1", "-uall")
    git_block = {
        "head": git("rev-parse", "HEAD"),
        "dirty": bool(status.strip()),
        "dirty_files": len([line for line in status.splitlines() if line.strip()]),
        "status_sha256": _sha256_bytes(status.encode("utf-8")),
        "status_porcelain": status,
    }

    os_name = _first_line(["sw_vers", "-productName"]) or platform.system()
    mem_raw = _capture(["sysctl", "-n", "hw.memsize"])[1].strip()
    host = {
        "os_name": os_name,
        "os_version": _first_line(["sw_vers", "-productVersion"]) or platform.platform(),
        "kernel": platform.release(),
        "arch": platform.machine(),
        "desktop_session": _first_line(["launchctl", "managername"]),
        "window_server": "Quartz" if os_name == "macOS" else os_name,
        "cpu": _first_line(["sysctl", "-n", "machdep.cpu.brand_string"]),
        "memory_bytes": int(mem_raw) if mem_raw.isdigit() else None,
    }

    # ⚠️ **记「实际用的那个浏览器」**（不是「机器上找到的第一个」）
    #   ⇒ 证据里的浏览器信息必须对应**真跑过的那次**。
    browser_info: dict = browser_used or {}
    chromium = browser_info.get("executable_path", "")
    toolchain = {
        "rustc": _first_line(["rustc", "--version"]),
        "cargo": _first_line(["cargo", "--version"]),
        "python": platform.python_version(),
        "node": _first_line(["node", "--version"]),
        "playwright": _pkg_version("playwright"),
        "pillow": _pkg_version("pillow"),
        "chromium_kind": browser_info.get("kind", ""),
        "chromium_path": chromium if chromium != "（playwright 默认）" else "",
        "chromium_version": _first_line([chromium, "--version"]) if chromium else "",
        "chromium_args": browser_info.get("args", []),
    }

    binaries: dict = {}
    raw: dict = {}
    for label, path in (("slint", slint_bin), ("tauri", tauri_bin)):
        try:
            size = os.path.getsize(path)
            built = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(os.path.getmtime(path)))
        except OSError:
            size, built = None, ""
        binaries[label] = {
            "path": path,
            "sha256": _sha256_file(path),
            "bytes": size,
            "built_at": built,
            "profile": "debug" if "/debug/" in path else ("release" if "/release/" in path else "unknown"),
        }
        rc, out = _capture([path, "--dump"])
        raw[f"{label}_canonical"] = out if rc == 0 else ""
        rc2, out2 = _capture([path, "--dump", "--locked"])
        raw[f"{label}_canonical_locked"] = out2 if rc2 == 0 else ""

    corpus_block: dict = {
        "size": corpus_size,
        "image_payload_bytes_total": 0,
        "image_payload_note": "本轮语料的 image 类条目**不带图片载荷** ⇒ 图片总量为 0",
    }
    for label, path in (("slint", slint_bin), ("tauri", tauri_bin)):
        rc, out = _capture(
            [path, "--corpus", str(corpus_size), "--window-limit", str(corpus_size), "--dump"],
            timeout=300,
        )
        corpus_block[f"canonical_sha256_{label}"] = _sha256_bytes(out.encode("utf-8")) if rc == 0 else ""
        corpus_block[f"canonical_bytes_{label}"] = len(out.encode("utf-8")) if rc == 0 else 0
    left = corpus_block.get("canonical_sha256_slint", "")
    right = corpus_block.get("canonical_sha256_tauri", "")
    corpus_block["canonical_sha256_match"] = bool(left) and bool(right) and left == right

    source_block = {
        "slint": _tree_fingerprint([
            os.path.join(CAND, "clipmemory-ui-slint"),
            os.path.join(ROOT, "apps", "clipmemory-ui-bridge"),
            os.path.join(CAND, "Cargo.lock"),
        ]),
        "tauri": _tree_fingerprint([
            os.path.join(CAND, "clipmemory-ui-tauri"),
            os.path.join(ROOT, "apps", "clipmemory-ui-bridge"),
            os.path.join(CAND, "Cargo.lock"),
        ]),
    }

    return {
        "git": git_block,
        "sources": source_block,
        "host": host,
        "toolchain": toolchain,
        "binaries": binaries,
        "corpus": corpus_block,
        "raw": raw,
        # ⚠️ **哪些字段是「推导」而不是「实测」**（第三十六轮核验 Low 实测）
        #   ⇒ 如实登记 ⇒ 读者不会把推导值当成量出来的。
        "derived_fields": [
            "host.window_server（由 os_name 推导：macOS ⇒ Quartz）",
            "corpus.image_payload_bytes_total（本轮语料的 image 类条目不带图片载荷 ⇒ 恒为 0）",
            "sources.*.aggregate_sha256（由逐文件 sha256 按「路径:哈希」行序聚合而来）",
            "toolchain.chromium_version（对**实际用的那个**浏览器执行 --version 得到的输出）",
            "host.cpu / host.memory_bytes（**取不到时留空** ⇒ 空值表示「没量到」，不是「没有」）",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="G1-2 硬门证据采集")
    parser.add_argument("--slint-bin", default=os.environ.get("CM3_SLINT_BIN", ""))
    parser.add_argument("--tauri-bin", default=os.environ.get("CM3_TAURI_BIN", ""))
    parser.add_argument("--out", default="")
    parser.add_argument(
        "--update-baseline",
        action="store_true",
        help="**显式**更新视觉回归基线（有意改了 UI 时用；默认是比对，不是覆盖）",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="**证明源码级判据有牙齿**（改坏源码 ⇒ 判定必须翻面）",
    )
    args = parser.parse_args()
    if args.self_test:
        return self_test_motion()

    slint_bin = args.slint_bin or os.path.join(CAND, "target", "debug", "clipmem-slint")
    tauri_bin = args.tauri_bin or os.path.join(CAND, "target", "debug", "clipmem-tauri")
    for label, path in (("slint", slint_bin), ("tauri", tauri_bin)):
        if not os.path.isfile(path):
            print(f"FAIL: {label} 候选二进制不存在（{path}）⇒ 先 cargo build")
            return 3

    runner = Runner()
    global UPDATE_BASELINE
    if args.update_baseline:
        # ⚠️ **显式更新基线**：本次只生成基线，**不**做比对判定
        UPDATE_BASELINE = True
    work_dir = tempfile.mkdtemp(prefix="cm3-hard-gates-")
    slint_data: dict = {}
    tauri_data: dict = {}
    try:
        slint_data = collect_slint(slint_bin, runner, work_dir)
        tauri_data = collect_tauri(tauri_bin, runner, work_dir)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

    # —— 硬门 1 / 7 语种：**本机测不了** ⇒ 如实登记「未测」（不是通过）——
    runner.not_measured("G1-THREE-PLATFORM", "G1", "slint", "需要 Windows / Linux 实机（本机只有 macOS）")
    runner.not_measured("G1-THREE-PLATFORM", "G1", "tauri", "需要 Windows / Linux 实机（本机只有 macOS）")
    runner.not_measured("G6-SEVEN-LANGS", "G6", "slint", "7 语种属阶段 1 第 4 步（本地化机制候选），本轮只到令牌层")
    runner.not_measured("G6-SEVEN-LANGS", "G6", "tauri", "7 语种属阶段 1 第 4 步（本地化机制候选），本轮只到令牌层")
    runner.not_measured("G3-SCREENREADER-RUN", "G3", "slint", "真实屏幕阅读器朗读未验证（需人工 + 真实 AT）")
    runner.not_measured("G3-SCREENREADER-RUN", "G3", "tauri", "真实屏幕阅读器朗读未验证（需人工 + 真实 AT）")
    runner.not_measured("G3-IME-SLINT-RUN", "G3", "slint", "真机 IME 组合态未验证（离屏/无头路径无法模拟输入法）")

    out_path = args.out or os.path.join(
        EVIDENCE_DIR, time.strftime("%Y-%m-%d") + "-hard-gates.json"
    )
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    corpus_size = int(slint_data.get("bench", {}).get("corpus_size") or 0)
    # ⚠️ **把「实际用的浏览器」传进 provenance**
    #   ⇒ 证据里的浏览器信息对应**真跑过的那次**，不是「机器上找到的第一个」。
    browser_used = (tauri_data.get("browser") or {}).get("browser", {})
    provenance = collect_provenance(slint_bin, tauri_bin, corpus_size, browser_used)
    if (
        provenance["corpus"].get("canonical_sha256_slint")
        and provenance["corpus"].get("canonical_sha256_tauri")
        and not provenance["corpus"]["canonical_sha256_match"]
    ):
        print("FAIL: 两个候选的**全量语料规范化文本**不一致 ⇒ 它们的输入不同源 ⇒ 对比无效")
        return 1

    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "provenance": provenance,
        "budgets": {
            "search_p95_ms": SEARCH_P95_BUDGET_MS,
            "selection_p95_ms": SELECTION_P95_BUDGET_MS,
            "visual_diff_ratio": VISUAL_DIFF_RATIO,
        },
        "candidates": {"slint": slint_data, "tauri": tauri_data},
        "checks": runner.checks,
        "summary": {
            "pass": len([c for c in runner.checks if c["status"] == "pass"]),
            "fail": len([c for c in runner.checks if c["status"] == "fail"]),
            "not_measured": len([c for c in runner.checks if c["status"] == "not_measured"]),
        },
    }
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write(chr(10))

    for check in runner.checks:
        print(f"[{check['status']:>12}] {check['id']}: {check['why']}")
    print(f"证据已写入：{out_path}")
    failures = runner.failures()
    if failures:
        print(f"FAIL: {len(failures)} 条判定不通过")
        return 1
    print("PASS: 所有**可判定**的硬门项都通过（未测项已如实登记）")
    return 0


if __name__ == "__main__":
    sys.exit(main())