#!/usr/bin/env python3
"""check-stage0-perf-evidence —— 「G0-6 证据 JSON ↔ 文档」的数字同步守卫。

⚠️ **为什么需要它**（仓库 AGENTS.md §6「证据纪律」）：
「手写数字当契约必然腐烂」—— 凡是把真值抄进文档当可读副本，
必须**同一轮**写出机器同步检查，**并做变异验证**（改了它必须报红；
没验证过的同步检查等于没有）。

本文件解决的具体问题（2026-11-17）：
G0-6 的零风险项采集（2.x 安装包体积 + 参考硬件信息）落在
`docs/design/stage0-perf/2026-11-17/macos-release-2x-app-size.json`，
而**同样的数字被抄进了三份文档**（支持矩阵 §1 / 总纲 G0-6 行 / 2.x 基线方案 §3.3）。
⇒ 那三处是**第二份真值**，会与 JSON 悄悄分叉。

⇒ 本守卫的做法**不是**「文档里必须含有那个字符串」（那样旧值残留会漏过），
而是**从文档里把数字解析出来，再与 JSON 比对**：
文档里同一标签下的**每一个**匹配都必须等于 JSON 里的值
⇒ 改了 JSON 报红；改了文档报红；**同一标签下新旧值并存也报红**。

⚠️ **覆盖域（诚实交代）**：本守卫按**已登记的标签措辞**解析
（「表观总计」「APFS 分配」「内存」……）⇒ 它能守住**这些标签下的数字**；
一个**不带任何已登记标签**的野数字它**看不见**。
⇒ 新增一条「文档 ↔ 证据」的数值关系时，**必须同时在 `CHECKS` 里登记标签**，
否则那个数等于没有守卫。`--self-test` 的用例⑤专门验证「标签措辞漂移」会被抓到。

⚠️ **断言要能证伪**：脚本自带自测（`--self-test`），
检测逻辑失灵时它**拒绝给出「通过」结论**（退出非 0）。

用法：
    python3 Scripts/check-stage0-perf-evidence.py            # 检查
    python3 Scripts/check-stage0-perf-evidence.py --self-test # 只跑自测
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_REPO = Path(__file__).resolve().parent.parent


def repo_root() -> Path:
    """仓库根 —— 可用 `CM3_ROOT` 覆盖（变异套件在临时副本上跑时用）。"""
    return Path(os.environ.get("CM3_ROOT", str(DEFAULT_REPO))).resolve()


REPO = repo_root()

EVIDENCE = "docs/design/stage0-perf/2026-11-17/macos-release-2x-app-size.json"

#: 变异清单（**模块级** ⇒ 条数由 `len()` 算 ⇒ 外部守卫能 import 它当**真值**）。
#:
#: ⚠️ **为什么提到模块级**（第十九轮 M-3 实测）：
#:   原先清单在函数里 ⇒ 条数只能写成**裸整数常量** `PERF_EVIDENCE_MUTATION_COUNT = 9`
#:   ⇒ 清单改了而常量没改时，「值对不对」**只有运行期自校验**能发现
#:   ⇒ 守卫侧是盲区（第十九轮实测：常量改成 10，本守卫 rc=0）。
#: ⇒ 现在条数**由清单长度算** ⇒ **不可能分家**。
#:
#: ⚠️ 期望命中的契约编号**不在这里解析**（`_id_of()` 要读文档 ⇒ 不能在 import 期做）
#:   ⇒ 这里只存「(文档相对路径, 第几号契约)」，运行时再解析。
#:
#: 每条 = (变异名, 文件, 旧文本, 新文本, (期望命中的文档, 第几号契约))
PERF_EVIDENCE_MUTATIONS: tuple[tuple[str, str, str, str, tuple[str, int]], ...] = (
    (
        "M1 改文档里的体积数字（支持矩阵）",
        "docs/design/stage0-support-matrix.md",
        "表观总计 **25 021 219** 字节",
        "表观总计 **25 021 220** 字节",
        ("docs/design/stage0-support-matrix.md", 1),
    ),
    (
        "M2 改文档里的体积数字（总纲 G0-6 行）",
        "docs/design/v3.0-reset-plan.md",
        "APFS 分配 **25 186 304** 字节",
        "APFS 分配 **25 186 305** 字节",
        ("docs/design/v3.0-reset-plan.md", 2),
    ),
    (
        "M3 改证据 JSON 里的数字",
        EVIDENCE,
        '"total_bytes": 25021219',
        '"total_bytes": 25021220',
        ("docs/design/stage0-support-matrix.md", 1),
    ),
    (
        "M4 同一标签下新旧值并存",
        "docs/design/stage0-support-matrix.md",
        "表观总计 **25 021 219** 字节",
        "表观总计 **25 021 219** 字节 / 表观总计 **24 000 000** 字节",
        ("docs/design/stage0-support-matrix.md", 1),
    ),
    (
        "M5 标签措辞漂移",
        "docs/design/stage0-support-matrix.md",
        "表观总计",
        "体积总计",
        ("docs/design/stage0-support-matrix.md", 1),
    ),
    (
        "M6 改内存数字（2.x 基线方案）",
        "docs/design/stage0-perf-2x-baseline-plan.md",
        "内存 **25 769 803 776** 字节",
        "内存 **25 769 803 777** 字节",
        ("docs/design/stage0-perf-2x-baseline-plan.md", 3),
    ),
    # ⚠️ M-1 的三条：独立核验实测「这三处当时改了守卫**完全沉默**」
    #   ⇒ 补登记之后必须**变异验证**它们真的有牙。
    (
        "M7 改 macOS 版本号（支持矩阵）",
        "docs/design/stage0-support-matrix.md",
        "macOS **27.2.1 (26B131)**",
        "macOS **99.9.9 (99B999)**",
        ("docs/design/stage0-support-matrix.md", 8),
    ),
    (
        "M8 改内存 GiB（支持矩阵）",
        "docs/design/stage0-support-matrix.md",
        "（24 GiB）",
        "（99 GiB）",
        ("docs/design/stage0-support-matrix.md", 9),
    ),
    (
        "M9 改物理核数（2.x 基线方案）",
        "docs/design/stage0-perf-2x-baseline-plan.md",
        "**10** 物理核 = **10** 逻辑核",
        "**8** 物理核 = **10** 逻辑核",
        ("docs/design/stage0-perf-2x-baseline-plan.md", 6),
    ),
)

#: 变异清单的条数（**由清单长度算** ⇒ 不手写 ⇒ 不可能与清单分家）。
PERF_EVIDENCE_MUTATION_COUNT = len(PERF_EVIDENCE_MUTATIONS)

# ── 数字同步契约 ────────────────────────────────────────────────────────────
# 每条 = (文档相对路径, 正则, [JSON 字段路径, ...])
# 正则的捕获组与 JSON 字段路径**一一对应**（从 1 开始）。
# 捕获组里的千分位空格在比对前会被剥掉（`strip_digits`）。
#
# ⚠️ 正则锚在**文档自己的措辞**上（如「表观总计」「APFS 分配」），
# 而**不是**锚在数字上 ⇒ 措辞一改就会失配 ⇒ 失配会被本守卫报出来
# （这是有意的：措辞与数字对不上，说明有人改了一处没改另一处）。
CHECKS: list[tuple[str, str, list[str]]] = [
    # ── 支持矩阵 §1 ──
    (
        "docs/design/stage0-support-matrix.md",
        r"表观总计 \*\*([\d   ]+)\*\* 字节",
        ["app_size.total_bytes"],
    ),
    (
        "docs/design/stage0-support-matrix.md",
        r"APFS 分配 \*\*([\d   ]+)\*\* 字节",
        ["app_size.total_disk_bytes"],
    ),
    (
        "docs/design/stage0-support-matrix.md",
        r"（\*\*(\d+)\*\* 个普通文件",
        ["app_size.regular_file_count"],
    ),
    (
        "docs/design/stage0-support-matrix.md",
        r"\*\*(\d+)\*\* 个符号链接",
        ["app_size.symlink_count"],
    ),
    (
        "docs/design/stage0-support-matrix.md",
        r"内存 \*\*([\d   ]+)\*\* 字节",
        ["hardware.memory_bytes"],
    ),
    (
        "docs/design/stage0-support-matrix.md",
        r"磁盘可用 \*\*([\d   ]+)\*\* 字节",
        ["hardware.disk_available_bytes_root_volume"],
    ),
    (
        "docs/design/stage0-support-matrix.md",
        r"\*\*(\d+)\*\* 物理核 = \*\*(\d+)\*\* 逻辑核",
        ["hardware.cpu_physical_cores", "hardware.cpu_logical_cores"],
    ),
    # ⚠️ 2026-11-17 独立核验 M-1：下面两条是核验员实测的**覆盖域缺口** ——
    #   这两个数当时**没有**被登记 ⇒ 改了它们守卫**完全沉默**（实测 0 报红）。
    #   ⇒ 任何「文档里引用了证据数值」的地方，**都必须**在这里登记对应标签。
    (
        "docs/design/stage0-support-matrix.md",
        r"macOS \*\*([\d.]+) \(([0-9A-Za-z]+)\)\*\*",
        ["os.product_version", "os.build_version"],
    ),
    (
        "docs/design/stage0-support-matrix.md",
        r"（(\d+) GiB）",
        ["hardware.memory_gib"],
    ),
    # ── 总纲 G0-6 行 ──
    (
        "docs/design/v3.0-reset-plan.md",
        r"表观 \*\*([\d   ]+)\*\* 字节",
        ["app_size.total_bytes"],
    ),
    (
        "docs/design/v3.0-reset-plan.md",
        r"APFS 分配 \*\*([\d   ]+)\*\* 字节",
        ["app_size.total_disk_bytes"],
    ),
    # ── 2.x 基线方案 §3.3 ──
    (
        "docs/design/stage0-perf-2x-baseline-plan.md",
        r"表观总计 \*\*([\d   ]+)\*\* 字节",
        ["app_size.total_bytes"],
    ),
    (
        "docs/design/stage0-perf-2x-baseline-plan.md",
        r"APFS 分配 \*\*([\d   ]+)\*\* 字节",
        ["app_size.total_disk_bytes"],
    ),
    (
        "docs/design/stage0-perf-2x-baseline-plan.md",
        r"内存 \*\*([\d   ]+)\*\* 字节",
        ["hardware.memory_bytes"],
    ),
    (
        "docs/design/stage0-perf-2x-baseline-plan.md",
        r"macOS \*\*([\d.]+) \(([0-9A-Za-z]+)\)\*\*",
        ["os.product_version", "os.build_version"],
    ),
    (
        "docs/design/stage0-perf-2x-baseline-plan.md",
        r"工具链 rustc ([\d.]+) · cargo ([\d.]+) · Xcode ([\d.]+) \(([0-9A-Za-z]+)\) · Swift ([\d.]+)",
        [
            "toolchain.rustc",
            "toolchain.cargo",
            "toolchain.xcodebuild",
            "toolchain.xcodebuild",
            "toolchain.swiftc",
        ],
    ),
    # ⚠️ 2026-11-17 独立核验 M-1：同一条物理/逻辑核的数值在**基线方案**里也出现了，
    #   但当时只在**支持矩阵**登记了标签 ⇒ 改基线方案里的这个数守卫不报红。
    (
        "docs/design/stage0-perf-2x-baseline-plan.md",
        r"\*\*(\d+)\*\* 物理核 = \*\*(\d+)\*\* 逻辑核",
        ["hardware.cpu_physical_cores", "hardware.cpu_logical_cores"],
    ),
]


class GuardError(Exception):
    """守卫自身出了结构性问题 ⇒ 不得给出「通过」结论。"""


def get_path(doc: dict, dotted: str):
    """按 `a.b.c` 取值；缺字段 ⇒ GuardError（不是「不匹配」）。"""
    node = doc
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            raise GuardError(f"证据 JSON 缺字段：{dotted}")
        node = node[part]
    return node


def strip_digits(raw: str) -> str:
    """剥掉千分位空格（普通空格 / U+00A0 / U+202F 窄空格）。"""
    return raw.replace("\u0020", "").replace("\u00a0", "").replace("\u202f", "")


def matches_expected(captured: str, expected) -> bool:
    """捕获到的文本与 JSON 值是否一致。

    · 期望是 int ⇒ 捕获必须是纯数字（剥掉分隔符后）且数值相等
    · 期望是 str ⇒ 捕获必须是该 JSON 字符串的**子串**
      （JSON 里存的是完整的一行，如 ``rustc 1.100.0 (0ef1bc386 2026-11-09)``，
      文档里写的是其中的版本号 ⇒ 子串关系才是正确口径）
    """
    if isinstance(expected, bool):
        return False
    if isinstance(expected, int):
        text = strip_digits(captured)
        if not text.isdigit():
            return False
        return int(text) == expected
    return captured in str(expected)


def check_ids() -> dict[tuple[str, str], str]:
    """给每条契约一个**稳定编号**（按文档分组，组内序号）。

    ⚠️ 为什么要编号：变异验证若只断言「变红」，**别的**契约变红也会被算成通过
    ⇒ 必须能断言「**命中了预期的哪一条**」。
    """
    ids: dict[tuple[str, str], str] = {}
    counters: dict[str, int] = {}
    for rel, pattern, _paths in CHECKS:
        counters[rel] = counters.get(rel, 0) + 1
        stem = Path(rel).name.replace(".md", "")
        ids[(rel, pattern)] = f"{stem}#{counters[rel]}"
    return ids


def run_checks(doc_texts: dict[str, str], evidence: dict) -> list[str]:
    """跑全部同步检查，返回**问题描述列表**（空列表 = 全部一致）。

    每条问题都以 `[契约编号]` 开头 ⇒ 调用方可以断言「命中了预期的那一条」。
    """
    problems: list[str] = []
    ids = check_ids()
    for rel, pattern, json_paths in CHECKS:
        cid = ids[(rel, pattern)]
        text = doc_texts.get(rel)
        if text is None:
            problems.append(f"[{cid}] {rel}：读不到（文件不存在？）")
            continue
        try:
            expected = [get_path(evidence, p) for p in json_paths]
        except GuardError as exc:
            problems.append(f"[{cid}] {exc}")
            continue
        found = re.findall(pattern, text)
        if not found:
            problems.append(
                f"[{cid}] {rel}：找不到与证据对应的措辞（正则 {pattern!r}）"
                f" ⇒ 该文档里的这个数字可能已与证据脱钩"
            )
            continue
        for hit in found:
            groups = hit if isinstance(hit, tuple) else (hit,)
            if len(groups) != len(expected):
                problems.append(
                    f"[{cid}] {rel}：正则 {pattern!r} 捕获到 {len(groups)} 组，"
                    f"但契约声明了 {len(expected)} 个字段"
                )
                continue
            for idx, (raw, want) in enumerate(zip(groups, expected)):
                if not matches_expected(raw, want):
                    problems.append(
                        f"[{cid}] {rel}：第 {idx + 1} 组与证据不一致 —— "
                        f"文档里是 {raw!r}，证据里是 {want!r}"
                    )
    return problems


def self_test() -> int:
    """自测：证明检测逻辑**能**抓到不一致，而不是恒绿。

    ⚠️ 自测失灵 ⇒ 守卫不得给出「通过」结论（退出非 0）。
    """
    evidence = {
        "app_size": {
            "total_bytes": 25021219,
            "total_disk_bytes": 25186304,
            "regular_file_count": 74,
            "symlink_count": 6,
        },
        "hardware": {
            "memory_bytes": 25769803776,
            "memory_gib": 24,
            "cpu_physical_cores": 10,
            "cpu_logical_cores": 10,
            "disk_available_bytes_root_volume": 51709022784,
        },
        "os": {"product_version": "27.2.1", "build_version": "26B131"},
        "toolchain": {
            "rustc": "rustc 1.100.0 (0ef1bc386 2026-11-09)",
            "cargo": "cargo 1.100.0 (3acc79c0c 2026-11-05)",
            "xcodebuild": "Xcode 27.2\nBuild version 27B52",
            "swiftc": (
                "swift-driver version: 1.168.6 Apple Swift version 6.4.2 "
                "(swiftlang-6.4.2.1.9 clang-2100.4.1.1)"
            ),
        },
    }
    good = {
        "docs/design/stage0-support-matrix.md": (
            "表观总计 **25 021 219** 字节 / APFS 分配 **25 186 304** 字节"
            "（**74** 个普通文件 ＋ **6** 个符号链接）"
            "内存 **25 769 803 776** 字节（24 GiB）"
            "磁盘可用 **51 709 022 784** 字节"
            "**10** 物理核 = **10** 逻辑核"
            "macOS **27.2.1 (26B131)**"
        ),
        "docs/design/v3.0-reset-plan.md": (
            "表观 **25 021 219** 字节 / APFS 分配 **25 186 304** 字节"
        ),
        "docs/design/stage0-perf-2x-baseline-plan.md": (
            "表观总计 **25 021 219** 字节 / APFS 分配 **25 186 304** 字节"
            "内存 **25 769 803 776** 字节"
            "**10** 物理核 = **10** 逻辑核"
            "macOS **27.2.1 (26B131)**"
            "工具链 rustc 1.100.0 · cargo 1.100.0 · Xcode 27.2 (27B52) · Swift 6.4.2"
        ),
    }

    # ⚠️ 自测用例写成**列表** ⇒ 用例数由代码推导，**不手写数字**
    #    （仓库 AGENTS.md §6：手写数字当契约必然腐烂）。
    cases: list[tuple[str, bool]] = []

    # ① 一致 ⇒ 无问题
    problems = run_checks(good, evidence)
    cases.append(("一致样例被误报", not problems))

    # ② 文档里的数字被改 ⇒ 必须被抓到
    tampered = {k: v.replace("25 021 219", "25 999 999") for k, v in good.items()}
    cases.append(("文档数字被篡改却没被抓到", bool(run_checks(tampered, evidence))))

    # ③ 证据里的数字被改 ⇒ 必须被抓到
    bad_evidence = json.loads(json.dumps(evidence))
    bad_evidence["app_size"]["total_bytes"] = 1
    cases.append(("证据数字被篡改却没被抓到", bool(run_checks(good, bad_evidence))))

    # ④ 残留旧值（**同一标签**下新旧两个值并存）⇒ 必须被抓到
    #    ⚠️ 真实漂移形态：有人改了一处、忘了另一处。
    #    ⚠️ 边界：本守卫按**已登记的标签措辞**解析 ⇒ 一个**完全没有标签**的
    #    野数字它看不到（那是范围问题，不是失效）⇒ 见下方「覆盖域」说明。
    stale = dict(good)
    stale["docs/design/stage0-support-matrix.md"] += (
        "；表观总计 **24 000 000** 字节"
    )
    cases.append(("同一标签下残留过期数字却没被抓到", bool(run_checks(stale, evidence))))

    # ⑤ 措辞被改（找不到对应措辞）⇒ 必须被抓到
    reworded = {k: v.replace("表观总计", "体积总计") for k, v in good.items()}
    cases.append(("标签措辞漂移却没被抓到", bool(run_checks(reworded, evidence))))

    # ⑥ 证据缺字段 ⇒ 报「结构问题」而不是「一致」
    missing = json.loads(json.dumps(evidence))
    del missing["app_size"]["total_bytes"]
    cases.append(("证据缺字段却没被抓到", bool(run_checks(good, missing))))

    failures = [f"自测：{name} ⇒ 检测逻辑失灵" for name, ok in cases if not ok]

    if failures:
        print("❌ 守卫自测失败 —— 本守卫不得给出「通过」结论：")
        for f in failures:
            print(f"   · {f}")
        return 1
    print(
        f"✅ 守卫自测通过（{len(CHECKS)} 条同步契约 / "
        f"{len(cases)} 个自测用例全部按预期）"
    )
    return 0


def _id_of(doc_rel: str, index: int) -> str:
    """取某文档下第 index 条（从 1 起）的契约编号。"""
    ids = check_ids()
    hits = [cid for (rel, _p), cid in ids.items() if rel == doc_rel]
    return sorted(hits, key=lambda s: int(s.split("#")[1]))[index - 1]


def mutation_suite() -> int:
    """变异套件：证明这条守卫**有牙齿**。

    ⚠️ 断言必须**命中预期的契约编号** —— 只断言「变红」太弱
    （别的契约变红也会被算成通过）。

    ⚠️ 全部变异都在**临时副本**上做（`CM3_ROOT` 指向副本）⇒ 不碰真实仓库。
    """
    doc_matrix = "docs/design/stage0-support-matrix.md"
    doc_reset = "docs/design/v3.0-reset-plan.md"
    doc_base = "docs/design/stage0-perf-2x-baseline-plan.md"

    # (变异名, 文件, 旧文本, 新文本, 期望命中的契约编号)
    # ⚠️ 清单在**模块级**（`PERF_EVIDENCE_MUTATIONS` ⇒ 条数由 `len()` 算）
    #   ⇒ 这里只把「(文档, 第几号契约)」解析成真实契约编号
    #   （`_id_of()` 要读文档 ⇒ 不能在 import 期做）。
    mutations: list[tuple[str, str, str, str, str]] = [
        (name, rel, old, new, _id_of(doc_rel, idx))
        for (name, rel, old, new, (doc_rel, idx)) in PERF_EVIDENCE_MUTATIONS
    ]

    # ⚠️ **条数自校验**：模块级常量 `PERF_EVIDENCE_MUTATION_COUNT` 是外部守卫读的真值
    #   ⇒ 这里必须保证「清单长度 == 常量」⇒ 加/减变异时当场报红。
    if len(mutations) != PERF_EVIDENCE_MUTATION_COUNT:
        print(
            f"❌ 变异清单条数（{len(mutations)}）与模块级常量 PERF_EVIDENCE_MUTATION_COUNT"
            f"（{PERF_EVIDENCE_MUTATION_COUNT}）不符 ⇒ 请同步更新 PERF_EVIDENCE_MUTATION_COUNT"
        )
        return 1

    failures: list[str] = []
    with tempfile.TemporaryDirectory(prefix="cm3-perf-evidence-mut-") as tmp:
        tmp_root = Path(tmp)
        # 搭一个最小副本：守卫脚本 + 三份文档 + 证据文件
        (tmp_root / "Scripts").mkdir(parents=True, exist_ok=True)
        shutil.copy2(
            REPO / "Scripts" / "check-stage0-perf-evidence.py",
            tmp_root / "Scripts" / "check-stage0-perf-evidence.py",
        )
        for rel in (doc_matrix, doc_reset, doc_base, EVIDENCE):
            dst = tmp_root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / rel, dst)

        env = dict(os.environ)
        env["CM3_ROOT"] = str(tmp_root)

        for name, rel, old, new, want_id in mutations:
            target = tmp_root / rel
            text = target.read_text(encoding="utf-8")
            if old not in text:
                failures.append(f"{name}：变异锚点没找到（{old!r}）⇒ 套件自身失效")
                continue
            target.write_text(text.replace(old, new, 1), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(tmp_root / "Scripts" / "check-stage0-perf-evidence.py")],
                env=env,
                capture_output=True,
                text=True,
            )
            output = proc.stdout + proc.stderr
            if proc.returncode == 0:
                failures.append(f"{name}：注入后仍然 EXIT=0 ⇒ 守卫没有牙齿")
            elif f"[{want_id}]" not in output:
                failures.append(
                    f"{name}：报红了，但**没有命中预期的契约 [{want_id}]** ⇒ "
                    f"可能命中了别的契约（弱断言）\n{output}"
                )
            # 还原副本
            target.write_text(text, encoding="utf-8")

    if failures:
        print(f"❌ 变异套件失败（{len(failures)} 项）：")
        for f in failures:
            print(f"   · {f}")
        return 1
    print(f"✅ 变异套件通过：{len(mutations)} 条变异全部报红**且命中预期契约编号**")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()
    if "--mutation-suite" in argv:
        return mutation_suite()

    evidence_path = REPO / EVIDENCE
    if not evidence_path.exists():
        print(f"❌ 证据文件不存在：{EVIDENCE}")
        print("   ⇒ 本守卫不得给出「通过」结论。")
        return 1
    try:
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"❌ 证据文件不是合法 JSON：{exc}")
        return 1

    doc_texts: dict[str, str] = {}
    for rel, _pattern, _paths in CHECKS:
        if rel in doc_texts:
            continue
        path = REPO / rel
        if not path.exists():
            print(f"❌ 文档不存在：{rel}")
            return 1
        doc_texts[rel] = path.read_text(encoding="utf-8")

    problems = run_checks(doc_texts, evidence)

    # 自测先跑一遍：检测逻辑失灵 ⇒ 不给结论。
    st = self_test()
    if st != 0:
        return st

    if problems:
        print("❌ 文档里的数字与证据 JSON 不一致：")
        for p in problems:
            print(f"   · {p}")
        print(f"\n⇒ 证据来源：{EVIDENCE}")
        print("⇒ 文档与证据必须同源更新；不允许手抄副本各自漂移。")
        return 1

    print(f"✅ 文档 ↔ 证据同步：{len(CHECKS)} 条契约全部一致")
    print(f"   证据：{EVIDENCE}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
