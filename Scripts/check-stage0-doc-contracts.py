#!/usr/bin/env python3
"""文档里的「手写数字」与**实测值**的一致性守卫。

## 为什么要这个守卫（背景）

仓库 AGENTS.md §6 的一条铁律：**「手写数字当契约必然腐烂」** ⇒
凡是文档里复述了一个**可被机器重算**的数字，就必须**同轮写出机器同步检查**。

本守卫覆盖四组**曾经腐烂过**的数字：

| 契约族 | 数字 | 为什么会腐烂 | 实测来源（独立路径） |
|---|---|---|---|
| `depchain#N` | 依赖链包数（本仓 / 外部 / 声明 rust-version / 未声明） | 本仓新增 crate 或依赖 ⇒ 数字变，文档没变 | `cargo metadata --locked` |
| `tests#N` | 测试条数（passed / failed / ignored） | 加一条测试 ⇒ 数字变，文档没变 | `cargo test --workspace --locked` |
| `markers#N` | 明文标记数（扫描器 / harness） | 语料或派生规则变 ⇒ 数字变，文档没变 | 独立扫描器的 `load_markers()` / harness 的 `MIN_PLAINTEXT_MARKERS` 常量 |
| `self_counts#N` | **本守卫自己**的条数 | 加一条变异 ⇒ 文档里的「N 条变异」腐烂 | 从**清单长度**算 |
| `cand_deps#N` | **候选依赖树**统计（外部包数 / 声明 MSRV > 1.85 的个数） | 候选升级依赖 ⇒ 数字变，文档没变 | 候选仓自己的 `cargo metadata --locked` |

⚠️ **`cand_deps` 族的口径有一个 Python 级的坑**（第三十五轮收尾实测）：
  版本号比较**必须补零到 3 段** ⇒ 否则 `(1, 85, 0) > (1, 85)` 为 **True**
  ⇒ 声明 `rust-version = "1.85.0"`（**恰好等于** 1.85，**并不超**）的包
  会被**误计**成「声明 MSRV > 1.85」（实测 Tauri 多算 **7** 个、Slint 多算 **10** 个）
  ⇒ 第三十五轮独立核验给出的数字正是这样算出来的 ⇒ **数字本身也是错的**
  ⇒ 该口径已由**变异 M11 钉死**（把比较改成不补零 ⇒ 必须报红）。

⚠️ **第十六轮独立核验实测**：支持矩阵里「解析包共 66 个 / 外部 60 / 声明 44 / 未声明 16」
这一行，在**本轮同一个提交里**就已经腐烂（新增 `core-crypto` + `aes-gcm` 等依赖后
实际是 116 / 107 / 89 / 18）⇒ 「结论方向对、支撑数字全错」⇒ 这正是本守卫要堵的。

⚠️ **第十七轮独立核验实测**：本守卫**自己**最初只登记了设计文档里的标记数
⇒ 支持矩阵与 CI workflow 里的两份副本**完全失明**（改它们守卫 exit 0）
⇒ 「修一个要全局扫一遍」：**每一份副本都必须登记**。

## 三条硬纪律

1. **从文档里把数字解析出来再与实测值比** —— 不是「文档里含有那个字符串」
   （否则旧值残留会漏过）。
2. **断言必须命中预期的契约编号** —— 只断言「变红」太弱（别的契约变红也会被算成通过）。
3. **同标签下的每一个匹配都必须等于实测值** —— 同标签新旧值并存也要报红。

## 已知覆盖边界（如实登记，不是缺陷）

「某处的**标签措辞**被改坏，导致那个数字不再被本守卫校验」——
例如把「harness 自带 **16 条**」改成「harness 自身带 **16 条**」
⇒ 该处**不再匹配**契约正则 ⇒ 守卫**看不见**它。
⇒ 要抓它需要一个「期望出现次数」这个**第二真值**（而它自己也会腐烂）
⇒ 故**刻意不做**；代替办法是：标签词在文档里**尽量少改**，
且每次改标签都必须同步改本守卫的正则（正则失配会立刻报红 ⇒ 不会静默放过）。
⇒ 另：散文里「独立扫描器自测通过」「harness 自带明文扫描」这类
**标签后面没有数字**的用法**不参与**契约匹配（正则要求标签后紧跟数字）。

## 用法

```bash
python3 Scripts/check-stage0-doc-contracts.py                 # 跑全部契约
python3 Scripts/check-stage0-doc-contracts.py --self-test     # 自测（证明检测逻辑能抓到不一致）
python3 Scripts/check-stage0-doc-contracts.py --mutation-suite  # 变异套件（证明守卫有牙齿）
```

⚠️ 退出码：**0** = 全部一致；**非 0** = 有问题（逐条列出，带契约编号）。
"""

from __future__ import annotations

import argparse
import importlib.util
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

CORPUS_DIR = "fixtures/perf-10k/out"
HARNESS_SRC = "tools/stage1-core-harness/src/main.rs"
SCANNER_SRC = "Scripts/check-stage0-plaintext-scan.py"

DOC_MATRIX = "docs/design/stage0-support-matrix.md"
DOC_CHAIN = "docs/design/stage1-core-minimal-chain.md"
DOC_WORKFLOW = ".github/workflows/stage0.yml"
DOC_AGENTS = "AGENTS.md"
DOC_SHELLS = "docs/design/stage1-ui-shells.md"
DOC_CAND_TOML = "apps/ui-candidates/Cargo.toml"
DOC_CAND_EVIDENCE = "docs/design/stage1-ui-shells-evidence/2026-11-20-parity.json"

# ── 契约正则 ────────────────────────────────────────────────────────────────
# ⚠️ 正则锚在**文档自己的措辞**（标签）上，而**不是**锚在数字上
#   ⇒ 措辞一改就会失配 ⇒ 失配会被本守卫报出来（这是有意的：
#   措辞与数字对不上，说明有人改了一处没改另一处）。
#
# ⚠️ 标签后只允许「空格 / 制表 / `*` / 「的」「那」」⇒ **不跨行**
#   （用 `[ \t*的]*` 而不是 `\s*` —— `\s` 含换行 ⇒ 会跨到下一行误匹配）
#   ⇒ 散文里的「harness 自带 `--max-search-p95-ms`」「独立扫描器自测通过」
#     **不会**被误捕。

#: 依赖链包数（5 个捕获组：本仓 / 外部 / 声明 / 未声明 …）
RE_DEPCHAIN = (
    r"解析包共 \*\*(\d+)\*\* 个（含 \*\*(\d+)\*\* 个本仓 crate）"
    r"⇒ 外部依赖 \*\*(\d+)\*\* 个；其中 \*\*(\d+)\*\* 个声明了 `rust-version`"
    r"[^|]*?另 \*\*(\d+)\*\* 个未声明"
)

#: 测试条数（3 个捕获组：passed / failed / ignored）
RE_TESTS = r"(\d+) passed / (\d+) failed / (\d+) ignored"

#: 独立扫描器的标记数（1 个捕获组）
RE_SCANNER_MARKERS = r"独立扫描器[ \t*那]*(\d+)[ \t]*条"

#: harness 自带的标记数（1 个捕获组）
RE_HARNESS_MARKERS = r"harness 自带[ \t*的]*(\d+)[ \t]*条"

#: 本守卫**自己**的变异条数声明（设计文档 §6 那一行）
#: ⚠️ 锚在**命令名**上 ⇒ 不会误匹配同文档里扫描门守卫的「N/N 条变异」。
RE_SELF_MUTATIONS = (
    r"check-stage0-doc-contracts\.py --mutation-suite`[^\n]*?`✅ (\d+)/(\d+) 条变异全部符合预期"
)

#: 本守卫**自己**的自测用例数声明（设计文档 §6 那一行）
RE_SELF_TESTS = (
    r"check-stage0-doc-contracts\.py --self-test`[^\n]*?`✅ 自测通过（(\d+) 项"
)

#: AGENTS.md 里的同一句声明（措辞不同 ⇒ 逐文件短语）
RE_SELF_MUTATIONS_AGENTS = r"文档契约守卫变异套件：\*\*(\d+) 条变异\*\*"

#: **候选依赖树**统计（4 个捕获组：Tauri 外部包 / Tauri 声明 MSRV>1.85 /
#: Slint 外部包 / Slint 声明 MSRV>1.85）
#: ⚠️ **第三十五轮独立核验 M-1**：原文档里的两个包数**复算不出来**
#:   （声称 834 / 588，实测 466 / 592）⇒ 根因是「整棵合并树」与「单棵候选树」被混为一谈
#:   ⇒ 现在**口径写死**（见 `measure_candidate_deps`）⇒ 四个数全部可重算。
RE_CAND_DEPS = (
    r"候选依赖树：Tauri 外部包 \*\*(\d+)\*\* 个、声明 MSRV > 1\.85 的 \*\*(\d+)\*\* 个；"
    r"Slint 外部包 \*\*(\d+)\*\* 个、声明 MSRV > 1\.85 的 \*\*(\d+)\*\* 个"
)


class GuardError(Exception):
    """守卫自身出了结构性问题 ⇒ 不得给出「通过」结论。"""


def ver_semver(text: str) -> tuple[int, ...]:
    """版本号 → **补零到 3 段**的可比较元组。

    ⚠️ **必须补零**（第三十五轮收尾实测踩到的坑）：
      Python 的元组比较是**逐项**比 ⇒ `(1, 85, 0) > (1, 85)` 为 **True**
      ⇒ **不补零**就会把声明 `rust-version = "1.85.0"`（**恰好等于** 1.85，**不超**）
      的包**误计**成「声明 MSRV > 1.85」。
      ⇒ 实测影响：Tauri 多算 **7** 个、Slint 多算 **10** 个
      ⇒ 这个坑**已经用变异 M11 钉死**（把比较改成不补零 ⇒ 必须报红）。
    """
    parts = [int(x) for x in text.split(".")[:3]]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)



# ── 实测（独立路径） ────────────────────────────────────────────────────────

def ensure_corpus(root: Path) -> Path:
    """确保语料可用 ⇒ 返回语料目录。

    ⚠️ `fixtures/perf-10k/out/` 是**刻意不入库**的（`.gitignore:26`）——
    入库的只有 `manifest.json` + `files.sha256`（契约）⇒ **CI 上必须现生成**。
    ⇒ 生成是**确定性**的（固定种子 ⇒ `corpus_sha256` 与契约逐位一致），
    实测耗时约 **0.2 s** ⇒ 直接生成即可，不必入库 34 MB。
    ⚠️ 若该目录**已存在**（本机开发环境）⇒ 直接用它（更快，且与本地开发同源）。
    """
    corpus = root / CORPUS_DIR
    if (corpus / "entries.jsonl").exists():
        return corpus
    workdir = Path(tempfile.mkdtemp(prefix="cm3-doccontracts-corpus-"))
    out = workdir / "corpus"
    proc = subprocess.run(
        [sys.executable, str(root / "Scripts/stage0-corpus.py"), "generate", "--out", str(out)],
        cwd=root, capture_output=True, text=True,
    )
    if proc.returncode != 0 or not (out / "entries.jsonl").exists():
        raise GuardError(
            "生成 10K 语料失败（退出码 %d）⇒ 无法测量标记数：\n%s"
            % (proc.returncode, proc.stderr.strip()[:800])
        )
    return out


def measure_depchain() -> dict:
    """从 `cargo metadata` 现算依赖链统计项。

    ⚠️ **不复用**文档里的数字 ⇒ 文档是「被测对象」，数字由工具算。
    """
    proc = subprocess.run(
        ["cargo", "metadata", "--format-version", "1", "--locked"],
        cwd=REPO, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise GuardError(
            "cargo metadata 失败（退出码 %d）⇒ 无法测量依赖链统计项：\n%s"
            % (proc.returncode, proc.stderr.strip()[:800])
        )
    meta = json.loads(proc.stdout)
    packages = meta["packages"]
    workspace = set(meta["workspace_members"])
    external = [p for p in packages if p["id"] not in workspace]
    declared = [p for p in external if p.get("rust_version")]
    undeclared = [p for p in external if not p.get("rust_version")]

    ver = ver_semver
    msrv = ver("1.85")
    offenders = [
        (p["name"], p["version"], p["rust_version"])
        for p in declared
        if ver(p["rust_version"]) > msrv
    ]
    if offenders:
        raise GuardError(
            "依赖链里有 %d 个包的 rust-version > 1.85 ⇒ 「均 ≤ 1.85」这个断言"
            "已经不成立：%r" % (len(offenders), offenders[:5])
        )
    return {
        "packages_total": len(packages),
        "workspace_crates": len(workspace),
        "external": len(external),
        "declared": len(declared),
        "undeclared": len(undeclared),
    }


def measure_candidate_deps(ver=ver_semver) -> dict:
    """从**候选仓自己的** `cargo metadata` 现算候选依赖树统计项。

    ⚠️ **口径必须写死**（第三十五轮独立核验 M-1 实测）：
      原文档里的两个包数**复算不出来**（声称 834 / 588，实测 466 / 592）
      ⇒ 根因是「整棵合并树」与「单棵候选树」被混为一谈
      ⇒ 现在口径固定为：**从候选根沿依赖图遍历**，统计
        ① `source` 非空（= 外部 crates.io 包）的**唯一包 id** 数；
        ② 其中 `rust_version > 1.85` 的个数。

    ⚠️ **不复用**文档里的数字 ⇒ 文档是「被测对象」，数字由工具算。
    ⚠️ 这里**不会**因为「有包超 MSRV」而报错 —— 候选超 MSRV 是**预期的**
      （正因如此候选才住在独立 workspace）⇒ 只**报数**，不判定。
    """
    cand = REPO / "apps" / "ui-candidates"
    if not (cand / "Cargo.lock").exists():
        raise GuardError("候选仓没有 Cargo.lock ⇒ 无法测量候选依赖树统计项")
    proc = subprocess.run(
        ["cargo", "metadata", "--format-version", "1", "--locked"],
        cwd=cand, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise GuardError(
            "候选仓 cargo metadata 失败（退出码 %d）⇒ 无法测量候选依赖树统计项：\n%s"
            % (proc.returncode, proc.stderr.strip()[:800])
        )
    meta = json.loads(proc.stdout)
    packages = {p["id"]: p for p in meta["packages"]}
    nodes = {n["id"]: n for n in meta["resolve"]["nodes"]}
    members = set(meta["workspace_members"])
    by_name = {p["name"]: p["id"] for p in meta["packages"] if p["id"] in members}

    def reachable(root: str) -> list[str]:
        seen: set[str] = set()
        stack = [root]
        while stack:
            current = stack.pop()
            if current in seen:
                continue
            seen.add(current)
            for dep in nodes[current]["deps"]:
                stack.append(dep["pkg"])
        return list(seen)

    msrv = ver("1.85")
    out: dict[str, int] = {}
    for label, crate in (("tauri", "clipmemory-ui-tauri"), ("slint", "clipmemory-ui-slint")):
        root = by_name.get(crate)
        if root is None:
            raise GuardError("候选仓里找不到 %s ⇒ 无法测量" % crate)
        external = [packages[i] for i in reachable(root) if packages[i].get("source")]
        out[label + "_external"] = len(external)
        out[label + "_msrv_over_1_85"] = sum(
            1 for p in external if p.get("rust_version") and ver(p["rust_version"]) > msrv
        )
    return out


def measure_scanner_markers(root: Path | None = None, corpus: Path | None = None) -> dict:
    """独立扫描器从**语料**派生的标记数。

    ⚠️ 复用扫描器的 `load_markers()`（**不是**复述它的派生规则）
    ⇒ 派生规则只有一份 ⇒ 不会分叉成第二份真值。
    """
    base = root or REPO
    spec = importlib.util.spec_from_file_location(
        "cm3_scan_doccontracts", base / SCANNER_SRC
    )
    if spec is None or spec.loader is None:
        raise GuardError(f"读不到扫描器：{SCANNER_SRC}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    markers = module.load_markers(corpus if corpus is not None else ensure_corpus(base))
    return {"scanner_markers": len(markers)}


def measure_harness_markers() -> dict:
    """harness 自带的标记数 —— 从**代码里的那个常量**取。

    ⚠️ 为什么可以只读常量：`plaintext_markers()` 用 `>= MIN_PLAINTEXT_MARKERS`
    截断（上界）而运行期用 `< MIN_PLAINTEXT_MARKERS` 硬断言（下界）
    ⇒ 两者夹住 ⇒ 实际标记数**恰好**等于该常量。
    ⇒ 这个常量**只此一份**（原先另有一个裸字面量 `16`，已统一）。
    """
    src = (REPO / HARNESS_SRC).read_text(encoding="utf-8")
    # ⚠️ 收紧到「**行首**的 const 声明」⇒ 注释 / 文档串里出现同形文本不会取错值
    match = re.search(
        r"(?m)^\s*const\s+MIN_PLAINTEXT_MARKERS:\s*usize\s*=\s*(\d+)\s*;", src
    )
    if not match:
        raise GuardError(f"{HARNESS_SRC} 里找不到 `MIN_PLAINTEXT_MARKERS` 常量")
    return {"harness_markers": int(match.group(1))}


def measure_tests() -> dict:
    """测试条数 —— 实跑 `cargo test` 再解析每个二进制的 `test result:` 行。

    ⚠️ 刻意**实跑**而不是 `cargo test -- --list`：
    后者只给「总数」，分不出 `ignored` ⇒ 文档里的「N passed / M ignored」
    就有一半无法校验。
    ⚠️ 求和覆盖**每一个**二进制（含 doc-test ⇒ 它们各计 0）。
    """
    # ⚠️ **产物一律指到仓库外**（收尾核验 Low F5 实测）：
    #   原版不钉 CARGO_TARGET_DIR ⇒ `cargo test` 把产物写进**被审仓库自己的 target/**
    #   （实测在副本里生成 392 MB）⇒ 违反「产物出仓库」的口径，也让「仓内是否干净」
    #   这类检查**永远为假**。⇒ 现在：**默认**指到仓库外；
    #   调用方若已设 CARGO_TARGET_DIR 则**尊重它**（CI 可自选）。
    env = dict(os.environ)
    env.setdefault(
        "CARGO_TARGET_DIR",
        str(Path(tempfile.gettempdir()) / "cm3-doc-contracts-target"),
    )
    proc = subprocess.run(
        ["cargo", "test", "--workspace", "--locked"],
        cwd=REPO, capture_output=True, text=True, env=env,
    )
    if proc.returncode != 0:
        raise GuardError(
            "cargo test 失败（退出码 %d）⇒ 无法测量测试条数：\n%s"
            % (proc.returncode, (proc.stdout + proc.stderr).strip()[-1500:])
        )
    passed = failed = ignored = 0
    binaries = 0
    pattern = re.compile(
        r"test result: (?:ok|FAILED)\.\s+(\d+) passed;\s+(\d+) failed;\s+(\d+) ignored"
    )
    for line in proc.stdout.splitlines():
        found = pattern.search(line)
        if found:
            binaries += 1
            passed += int(found.group(1))
            failed += int(found.group(2))
            ignored += int(found.group(3))
    if passed == 0:
        raise GuardError("cargo test 跑完了却一个 passed 都没有 ⇒ 解析器坏了")
    if binaries == 0:
        raise GuardError("cargo test 的输出里一条 `test result:` 都没有 ⇒ 解析器坏了")
    return {"passed": passed, "failed": failed, "ignored": ignored, "binaries": binaries}


# ── 契约定义 ────────────────────────────────────────────────────────────────
# 每条 = (文档相对路径, 正则, 捕获组→字段名, 取数器)
CONTRACTS: list[tuple[str, str, tuple[str, ...], str]] = [
    (DOC_MATRIX, RE_DEPCHAIN,
     ("packages_total", "workspace_crates", "external", "declared", "undeclared"),
     "depchain"),
    (DOC_MATRIX, RE_TESTS, ("passed", "failed", "ignored"), "tests"),
    (DOC_CHAIN, RE_TESTS, ("passed", "failed", "ignored"), "tests"),
    (DOC_CHAIN, RE_SCANNER_MARKERS, ("scanner_markers",), "scanner_markers"),
    (DOC_CHAIN, RE_HARNESS_MARKERS, ("harness_markers",), "harness_markers"),
    # ⚠️ **Medium 1（第十七轮核验实测）**：同一组标记数在**支持矩阵**与 **CI workflow**
    #   里各有一份副本 ⇒ 只登记设计文档 ⇒ 那两份**完全失明**（改它们守卫 exit 0）。
    #   ⇒ 「修一个要全局扫一遍」：**每一份副本都必须登记**。
    (DOC_MATRIX, RE_SCANNER_MARKERS, ("scanner_markers",), "scanner_markers"),
    (DOC_MATRIX, RE_HARNESS_MARKERS, ("harness_markers",), "harness_markers"),
    (DOC_WORKFLOW, RE_SCANNER_MARKERS, ("scanner_markers",), "scanner_markers"),
    (DOC_WORKFLOW, RE_HARNESS_MARKERS, ("harness_markers",), "harness_markers"),
    # ⚠️ **Info I-5**：本守卫**自己**的条数声明也要机器校验
    #   ⇒ 否则「守卫有 N 条变异」这句话会在我们刚修好的那个病上再犯一次。
    (DOC_CHAIN, RE_SELF_MUTATIONS, ("self_mutations", "self_mutations"), "self_counts"),
    (DOC_CHAIN, RE_SELF_TESTS, ("self_tests",), "self_counts"),
    (DOC_AGENTS, RE_SELF_MUTATIONS_AGENTS, ("self_mutations",), "self_counts"),
    # ⚠️ **第三十五轮独立核验 M-1**：候选依赖树的四个数原先**复算不出来**且**无守卫**
    #   ⇒ 「修一个要全局扫一遍」：**每一份副本都必须登记**（改任何一份都会报红）。
    (DOC_SHELLS, RE_CAND_DEPS,
     ("tauri_external", "tauri_msrv_over_1_85", "slint_external", "slint_msrv_over_1_85"),
     "cand_deps"),
    (DOC_CAND_TOML, RE_CAND_DEPS,
     ("tauri_external", "tauri_msrv_over_1_85", "slint_external", "slint_msrv_over_1_85"),
     "cand_deps"),
    (DOC_CAND_EVIDENCE, RE_CAND_DEPS,
     ("tauri_external", "tauri_msrv_over_1_85", "slint_external", "slint_msrv_over_1_85"),
     "cand_deps"),
    (DOC_MATRIX, RE_CAND_DEPS,
     ("tauri_external", "tauri_msrv_over_1_85", "slint_external", "slint_msrv_over_1_85"),
     "cand_deps"),
    (DOC_AGENTS, RE_CAND_DEPS,
     ("tauri_external", "tauri_msrv_over_1_85", "slint_external", "slint_msrv_over_1_85"),
     "cand_deps"),
]


def check_ids() -> dict[tuple[str, str], str]:
    """给每条契约一个**稳定编号**（按文档分组，组内序号）。

    ⚠️ 为什么要编号：变异验证若只断言「变红」，**别的**契约变红也会被算成通过
    ⇒ 必须能断言「**命中了预期的哪一条**」。
    """
    ids: dict[tuple[str, str], str] = {}
    counters: dict[str, int] = {}
    for rel, pattern, _fields, _kind in CONTRACTS:
        counters[rel] = counters.get(rel, 0) + 1
        stem = Path(rel).name.replace(".md", "")
        ids[(rel, pattern)] = f"{stem}#{counters[rel]}"
    return ids


def _id_of(doc_rel: str, index: int) -> str:
    """取某文档下第 index 条（从 1 起）的契约编号。"""
    ids = check_ids()
    hits = [cid for (rel, _p), cid in ids.items() if rel == doc_rel]
    return sorted(hits, key=lambda s: int(s.split("#")[1]))[index - 1]


# ── 变异清单（模块级 ⇒ 条数可被机器校验） ───────────────────────────────────

def _bump_group(text: str, pattern: str, group_idx: int) -> str | None:
    """把正则第 group_idx 个捕获组里的数字**加 1**（找不到 ⇒ None）。

    ⚠️ **不写死具体数字**（如 116 / 8120）⇒ 实测值变了也不会让变异前提失效
    ⇒ 变异套件不会因为「数字本来就会变」而悄悄变成空跑。
    """
    match = re.search(pattern, text)
    if not match:
        return None
    # ⚠️ `group(0)` 是**整个匹配** ⇒ 真正的捕获组从 1 开始
    gid = group_idx + 1
    start, end = match.span(gid)
    return text[:start] + str(int(match.group(gid)) + 1) + text[end:]


def _dup_group(text: str, pattern: str, group_idx: int) -> str | None:
    """在第一个匹配后面**再插一个同标签、但数值不同的**副本（模拟「旧值残留」）。"""
    match = re.search(pattern, text)
    if not match:
        return None
    end = match.end()
    return text[:end] + "（旧值 独立扫描器 999999 条）" + text[end:]


#: 变异清单：(变异名, 文件, 变换函数, 期望命中的契约编号)
MUTATIONS: list[tuple[str, str, object, str]] = [
    (
        "M1 改文档里的依赖链包数（+1）",
        DOC_MATRIX,
        lambda t: _bump_group(t, RE_DEPCHAIN, 0),
        _id_of(DOC_MATRIX, 1),
    ),
    (
        "M2 改文档里的测试条数（+1）",
        DOC_MATRIX,
        lambda t: _bump_group(t, RE_TESTS, 0),
        _id_of(DOC_MATRIX, 2),
    ),
    (
        "M3 改文档里的扫描器标记数（+1）",
        DOC_CHAIN,
        lambda t: _bump_group(t, RE_SCANNER_MARKERS, 0),
        _id_of(DOC_CHAIN, 2),
    ),
    (
        "M4 改文档里的 harness 标记数（+1）",
        DOC_CHAIN,
        lambda t: _bump_group(t, RE_HARNESS_MARKERS, 0),
        _id_of(DOC_CHAIN, 3),
    ),
    (
        "M5 同一标签下新旧值并存（旧值残留）",
        DOC_CHAIN,
        lambda t: _dup_group(t, RE_SCANNER_MARKERS, 0),
        _id_of(DOC_CHAIN, 2),
    ),
    (
        "M7 改**支持矩阵**里的扫描器标记数副本（+1）",
        DOC_MATRIX,
        lambda t: _bump_group(t, RE_SCANNER_MARKERS, 0),
        _id_of(DOC_MATRIX, 3),
    ),
    (
        "M8 改 **CI workflow** 里的 harness 标记数副本（+1）",
        DOC_WORKFLOW,
        lambda t: _bump_group(t, RE_HARNESS_MARKERS, 0),
        _id_of(DOC_WORKFLOW, 2),
    ),
    (
        "M9 改**本守卫自己**的条数声明（设计文档 §6）",
        DOC_CHAIN,
        lambda t: _bump_group(t, RE_SELF_MUTATIONS, 0),
        _id_of(DOC_CHAIN, 4),
    ),
    (
        "M10 改**候选依赖树**的包数（+1）",
        DOC_SHELLS,
        lambda t: _bump_group(t, RE_CAND_DEPS, 0),
        _id_of(DOC_SHELLS, 1),
    ),
    (
        "M6 改**语料副本**（实测侧）⇒ 扫描器标记数变 ⇒ 必须报红",
        None,  # ⇒ **实测侧**变异（不是文档侧）
        None,  # 文档侧没有「变换函数」⇒ 由 `_run_corpus_side_mutation` 单独执行
        _id_of(DOC_CHAIN, 2),
    ),
    (
        "M11 改**实测侧**的 MSRV 比较口径（不补零 ⇒ 声明 1.85.0 的包被误算成 > 1.85）",
        "MEASURE:cand_deps",  # ⇒ **实测侧**变异（换的是「怎么比版本号」）
        None,  # 文档侧没有「变换函数」⇒ 由 `_run_candidate_deps_side_mutation` 单独执行
        _id_of(DOC_SHELLS, 1),
    ),
    (
        "M12 把基线测量的族删掉 ⇒ 变异函数必须**干净地 fail-closed**（不得抛裸 traceback）",
        "META:missing-family",  # ⇒ **否定式**变异（断言的是「不得崩」）
        None,
        "",  # ⇒ 否定式断言不命中任何契约编号
    ),
]

#: 本守卫自己的变异条数（**清单长度** ⇒ 不手写数字 ⇒ 改清单即改声明）
#: ⚠️ **第二十三轮独立核验（F3）**：原先是 `len(MUTATIONS) + 1` ——
#:   那个「+1」把「M6 存在」硬编码成了补偿数字 ⇒ 删掉 M6 的实现后，
#:   声明的条数与**实际执行**的条数分家，而守卫**自己宣称 9/9 全绿**。
#: ⇒ 现在 M6 **进清单** ⇒ 条数**结构上**跟着清单走；
#:   并且变异套件**数自己实际执行了几条**（`executed` 计数）⇒ 实现与清单分家时**当场报红**。
SELF_MUTATION_COUNT = len(MUTATIONS)


# ── 自测（用例数**算出来**，不是手写常量） ───────────────────────────────────
#
# ⚠️ 顺序很关键：**先定规格**（不含任何文本）⇒ 再算用例数 ⇒ 再用这个数生成
#   合成文本 ⇒ 最后才展开成用例。
#   ⇒ 否则「自测用例数」就会变成第二个手写数字（而它本身也要被机器校验 ⇒ 循环依赖）。

#: 自测用例规格：(标签, 变换函数(base_texts -> texts), 期望命中的契约编号 或 None=应绿)
#: ⚠️ 变换函数**只在这里定义**⇒ 展开时才知道 GOOD_* 文本 ⇒ 无循环依赖。
SELF_TEST_SPECS: list[tuple[str, object, str | None]] = [
    ("S1 全部一致 ⇒ 应当全绿",
     lambda base: dict(base), None),
    ("S2 改依赖链包数 ⇒ 必须报红且命中 depchain 契约",
     lambda base: {**base, DOC_MATRIX: base[DOC_MATRIX].replace("**10** 个", "**11** 个")},
     check_ids()[(DOC_MATRIX, RE_DEPCHAIN)]),
    ("S3 改测试条数（支持矩阵）⇒ 必须报红且命中 tests 契约",
     lambda base: {**base, DOC_MATRIX: base[DOC_MATRIX].replace("10 passed", "11 passed")},
     check_ids()[(DOC_MATRIX, RE_TESTS)]),
    ("S4 改测试条数（设计文档）⇒ 必须报红且命中另一条 tests 契约",
     lambda base: {**base, DOC_CHAIN: base[DOC_CHAIN].replace("10 passed", "11 passed")},
     check_ids()[(DOC_CHAIN, RE_TESTS)]),
    ("S5 改扫描器标记数 ⇒ 必须报红且命中 markers 契约",
     lambda base: {**base, DOC_CHAIN: base[DOC_CHAIN].replace("**40 条**", "**41 条**")},
     check_ids()[(DOC_CHAIN, RE_SCANNER_MARKERS)]),
    ("S6 改 harness 标记数 ⇒ 必须报红且命中 markers 契约",
     lambda base: {**base, DOC_CHAIN: base[DOC_CHAIN].replace("**5 条**", "**6 条**")},
     check_ids()[(DOC_CHAIN, RE_HARNESS_MARKERS)]),
    ("S7 措辞漂移（标签被改）⇒ 失配必须报红",
     lambda base: {**base, DOC_MATRIX: base[DOC_MATRIX].replace("解析包共", "解析包总计")},
     check_ids()[(DOC_MATRIX, RE_DEPCHAIN)]),
    ("S8 缺文档（少 DOC_CHAIN）⇒ 必须报红且命中 chain 的 tests 契约",
     lambda base: {DOC_MATRIX: base[DOC_MATRIX]},
     check_ids()[(DOC_CHAIN, RE_TESTS)]),
    ("S9 改**支持矩阵**里的扫描器标记数副本 ⇒ 必须报红且命中 matrix 契约",
     lambda base: {**base, DOC_MATRIX: base[DOC_MATRIX].replace("独立扫描器 40 条",
                                                                 "独立扫描器 41 条")},
     _id_of(DOC_MATRIX, 3)),
    ("S10 改 **CI workflow** 里的 harness 标记数副本 ⇒ 必须报红且命中 workflow 契约",
     lambda base: {**base, DOC_WORKFLOW: base[DOC_WORKFLOW].replace(
         "harness 自带的 5 条", "harness 自带的 6 条")},
     _id_of(DOC_WORKFLOW, 2)),
    ("S12 改**候选依赖树**的包数 ⇒ 必须报红且命中 cand_deps 契约",
     lambda base: {**base, DOC_SHELLS: base[DOC_SHELLS].replace("外部包 **466**", "外部包 **467**")},
     check_ids()[(DOC_SHELLS, RE_CAND_DEPS)]),
    ("S11 改**本守卫自己**的条数声明 ⇒ 必须报红且命中 self_counts 契约",
     lambda base: {**base, DOC_CHAIN: base[DOC_CHAIN].replace(
         f"✅ {SELF_MUTATION_COUNT}/{SELF_MUTATION_COUNT} 条变异",
         f"✅ {SELF_MUTATION_COUNT - 1}/{SELF_MUTATION_COUNT - 1} 条变异")},
     _id_of(DOC_CHAIN, 4)),
]

#: 本守卫**自测**的用例数（**算出来** ⇒ 加一条用例不必手改任何数字）
SELF_TEST_COUNT = len(SELF_TEST_SPECS)

#: **候选依赖树**契约的合成文本（5 个副本共用同一句话 ⇒ 措辞漂移会立刻失配报红）
GOOD_CAND_DEPS = (
    "候选依赖树：Tauri 外部包 **466** 个、声明 MSRV > 1.85 的 **30** 个；"
    "Slint 外部包 **592** 个、声明 MSRV > 1.85 的 **24** 个\n"
)

GOOD_MATRIX = (
    "| 依赖链 MSRV | 解析包共 **10** 个（含 **2** 个本仓 crate）"
    "⇒ 外部依赖 **8** 个；其中 **6** 个声明了 `rust-version`"
    "，**均 ≤ 1.85**；另 **2** 个未声明 |\n"
    "| MSRV 1.85 测试 | `cargo +1.85 test --workspace --locked` → "
    "10 passed / 0 failed / 1 ignored |\n"
    "harness 自带 5 条 / 独立扫描器 40 条\n"
    + GOOD_CAND_DEPS
)
GOOD_CHAIN = (
    "cargo test --workspace --locked → **10 passed / 0 failed / 1 ignored**\n"
    "独立扫描器 **40 条**语料文本前缀；harness 自带 **5 条**标记\n"
    "python3 Scripts/check-stage0-doc-contracts.py --mutation-suite` | `✅ "
    f"{SELF_MUTATION_COUNT}/{SELF_MUTATION_COUNT} 条变异全部符合预期（守卫有牙齿）`\n"
    "python3 Scripts/check-stage0-doc-contracts.py --self-test` | `✅ 自测通过（"
    f"{SELF_TEST_COUNT} 项：1 应绿 + {SELF_TEST_COUNT - 1} 应红且命中预期契约编号）`\n"
)
# ⚠️ CI workflow 也是**一份副本**（第十七轮 Medium 1）⇒ 自测必须覆盖它
GOOD_WORKFLOW = (
    "#   （独立扫描器 40 条，⚠️ 远多于 harness 自带的 5 条）⇒ 覆盖更全。\n"
)
GOOD_AGENTS = f"文档契约守卫变异套件：**{SELF_MUTATION_COUNT} 条变异**\n" + GOOD_CAND_DEPS

GOOD_SHELLS = GOOD_CAND_DEPS
GOOD_CAND_TOML = GOOD_CAND_DEPS
GOOD_CAND_EVIDENCE = GOOD_CAND_DEPS

GOOD_MEASURED = {
    "depchain": {
        "packages_total": 10, "workspace_crates": 2, "external": 8,
        "declared": 6, "undeclared": 2,
    },
    "tests": {"passed": 10, "failed": 0, "ignored": 1},
    "scanner_markers": {"scanner_markers": 40},
    "harness_markers": {"harness_markers": 5},
    "cand_deps": {
        "tauri_external": 466, "tauri_msrv_over_1_85": 30,
        "slint_external": 592, "slint_msrv_over_1_85": 24,
    },
}

BASE_TEXTS = {
    DOC_MATRIX: GOOD_MATRIX,
    DOC_CHAIN: GOOD_CHAIN,
    DOC_WORKFLOW: GOOD_WORKFLOW,
    DOC_AGENTS: GOOD_AGENTS,
    DOC_SHELLS: GOOD_SHELLS,
    DOC_CAND_TOML: GOOD_CAND_TOML,
    DOC_CAND_EVIDENCE: GOOD_CAND_EVIDENCE,
}


def measure_all_isolated() -> tuple[dict, dict]:
    """逐族测量 ⇒ **一个族崩了不影响别的族** ⇒ 返回 (measured, errors)。

    ⚠️ **为什么要有这个**（第三十五轮收尾独立核验 Low-2 实测）：
      原版 `mutation_suite()` 直接调 `measure_all()` ⇒ 任何一族抛 GuardError
      ⇒ 整个套件崩成**裸 traceback** ⇒ 崩在别的族上时，
      **本该归因的那条变异永远不出现**（核验员实测：改坏 MSRV 比较口径 ⇒
      崩在 `measure_depchain`，而 M11 那行根本没跑）
      ⇒ 这正是「被别的契约顶包」的形态。
    """
    measured: dict = {}
    errors: dict = {}
    for kind, fn in (
        ("depchain", measure_depchain),
        ("cand_deps", measure_candidate_deps),
        ("tests", measure_tests),
        ("scanner_markers", measure_scanner_markers),
        ("harness_markers", measure_harness_markers),
    ):
        try:
            measured[kind] = fn()
        except Exception as exc:  # noqa: BLE001  # ⚠️ **不只 GuardError**（收尾核验 Low F2 实测）
            #   原版只 catch GuardError ⇒ 注入一个语法错误就会让整套件崩成裸 traceback
            #   ⇒ docstring 里「一个族崩了不影响别的族」就是**空头承诺**
            errors[kind] = f"{type(exc).__name__}: {exc}"
    measured["self_counts"] = {
        "self_mutations": SELF_MUTATION_COUNT,
        "self_tests": SELF_TEST_COUNT,
    }
    return measured, errors


def measure_all() -> dict:
    """跑一遍全部取数器（一次）⇒ 供比较用。"""
    return {
        "depchain": measure_depchain(),
        "cand_deps": measure_candidate_deps(),
        "tests": measure_tests(),
        "scanner_markers": measure_scanner_markers(),
        "harness_markers": measure_harness_markers(),
        "self_counts": {
            "self_mutations": SELF_MUTATION_COUNT,
            "self_tests": SELF_TEST_COUNT,
        },
    }


def run_checks(doc_texts: dict[str, str], measured: dict) -> list[str]:
    """跑全部同步检查，返回**问题描述列表**（空列表 = 全部一致）。

    每条问题都以 `[契约编号]` 开头 ⇒ 调用方可以断言「命中了预期的那一条」。
    """
    problems: list[str] = []
    ids = check_ids()
    # ⚠️ **缺测量的族要统一报、且前缀不能撞契约编号**（第三十五轮收尾独立核验 Low-2 实测）：
    #   原版在「取数器没有结果」时仍以 `[<契约编号>]` 开头 ⇒ **别的契约的变异**
    #   会「顶包」命中它 ⇒ 归因丢失（核验员实测：改坏 MSRV 比较口径时，
    #   崩在 `measure_depchain`，M11 自己那行**永不出现**）。
    # ⇒ 现在：缺哪个族就统一报一条 `[测量失败] …`，并**跳过**该族的逐条比对
    #   ⇒ 命中不了任何契约编号 ⇒ 变异归因不会被顶包。
    missing_kinds = {kind for (_r, _p, _f, kind) in CONTRACTS if kind not in measured}
    for kind in sorted(missing_kinds):
        problems.append(
            f"[测量失败] 取数器 {kind!r} 没有结果 ⇒ 该族的契约**本轮无法校验**"
        )
    for rel, pattern, fields, kind in CONTRACTS:
        cid = ids[(rel, pattern)]
        if kind in missing_kinds:
            continue
        text = doc_texts.get(rel)
        if text is None:
            problems.append(f"[{cid}] {rel}：读不到（文件不存在？）")
            continue
        found = re.findall(pattern, text)
        if not found:
            problems.append(
                f"[{cid}] {rel}：找不到与实测对应的措辞（正则 {pattern!r}）"
                f" ⇒ 该文档里的这个数字可能已与实测脱钩"
            )
            continue
        values = measured.get(kind)
        if values is None:
            problems.append(f"[{cid}] 取数器 {kind!r} 没有结果 ⇒ 无法比对")
            continue
        for hit in found:
            groups = hit if isinstance(hit, tuple) else (hit,)
            if len(groups) != len(fields):
                problems.append(
                    f"[{cid}] {rel}：正则 {pattern!r} 捕获到 {len(groups)} 组，"
                    f"但契约声明了 {len(fields)} 个字段"
                )
                continue
            for idx, (raw, field) in enumerate(zip(groups, fields)):
                want = values.get(field)
                if want is None:
                    problems.append(f"[{cid}] 取数结果里没有字段 {field!r}")
                    continue
                if int(raw) != int(want):
                    problems.append(
                        f"[{cid}] {rel}：第 {idx + 1} 组与实测不一致 —— "
                        f"文档里是 {raw!r}，实测是 {want!r}"
                    )
    return problems


def self_test() -> int:
    """自测：证明检测逻辑**能**抓到不一致，而不是恒绿。

    ⚠️ 自测失灵 ⇒ 守卫不得给出「通过」结论（退出非 0）。
    """
    failures: list[str] = []
    measured = {
        **GOOD_MEASURED,
        "self_counts": {
            "self_mutations": SELF_MUTATION_COUNT,
            "self_tests": SELF_TEST_COUNT,
        },
    }
    for label, patch, expect_cid in SELF_TEST_SPECS:
        texts = patch(BASE_TEXTS)
        problems = run_checks(texts, measured)
        if expect_cid is None:
            if problems:
                failures.append(f"{label}：本应全绿，却报出：{problems}")
            continue
        if not problems:
            failures.append(f"{label}：本应报红，却一条问题都没有 ⇒ 检测逻辑失灵")
        elif not any(p.startswith(f"[{expect_cid}]") for p in problems):
            failures.append(
                f"{label}：报红了，但**没命中预期契约 {expect_cid}** ⇒ "
                f"实际命中：{[p.split(']')[0] for p in problems]}"
            )
    for failure in failures:
        print("❌ " + failure)
    if failures:
        print(f"⇒ 自测 {len(failures)} 项失败 ⇒ 守卫不得给出「通过」结论")
        return 1
    print(
        f"✅ 自测通过（{SELF_TEST_COUNT} 项：1 应绿 + "
        f"{SELF_TEST_COUNT - 1} 应红且命中预期契约编号）"
    )
    return 0


# ── 变异套件 ────────────────────────────────────────────────────────────────

def _measured_or_fail(measured: dict, kind: str) -> tuple[bool, object]:
    """取基线测量族；**缺族**时返回 (False, 原因) —— **绝不抛 KeyError**。

    ⚠️ **为什么必须有这个**（第六轮独立核验 F-1 实测）：
      `measure_all_isolated()` 会**吞掉**取数器的非 GuardError 异常 ⇒ 该族**缺键**
      ⇒ 变异函数里直接 `measured["cand_deps"]` ⇒ **KeyError 裸 traceback**
      ⇒ failures 列表**来不及打印** ⇒ 本该归因的那条变异**静默消失**
      （这正是本轮 Low-2 声称已堵的病种：族级 catch 补上了，**变异内部又开了个口子**）
    ⇒ 这里**统一 fail-closed**：缺族 ⇒ 该条变异判「不成立」+ 说清原因，**不抛异常**。
    """
    if kind not in measured:
        return False, (
            "基线测量**缺少 %r 族** ⇒ 该族本轮未测成 ⇒ 变异无法判定（fail-closed）" % kind
        )
    return True, measured[kind]


def _run_corpus_side_mutation(measured: dict, base_texts: dict,
                              expect_cid: str) -> tuple[bool, str]:
    """M6「实测侧活性」：在**临时目录**里改一份语料副本 ⇒ 扫描器标记数变 ⇒ 必须报红。

    ⚠️ **为什么在临时目录里改**（第十七轮核验 Medium 2 独立复现 + 量化）：
      原实现**就地改写工作目录**里的 `fixtures/perf-10k/out/entries.jsonl` ⇒
      · 进程被 kill ⇒ `finally` 复原不执行 ⇒ 留下**被截断的语料**；
      · 而那份脏状态是**双盲**的：`stage0-corpus.py verify` **exit 0 检不出**
        （它只重生成内存副本比对，**从不读**工作目录的 `out/`），
        `stage0-bench.py measure` 还会照单全收 ⇒ 产出「声称 10000 / 实测 9800」
        的**自相矛盾**报告且 exit 0。
      ⇒ 改为在**临时目录**里放一份语料副本再改它
        （`load_markers()` 只需要该目录下的 `entries.jsonl`）。
    """
    ok, base = _measured_or_fail(measured, "scanner_markers")
    if not ok:
        return False, str(base)
    corpus_workdir = Path(tempfile.mkdtemp(prefix="cm3-doccontracts-mut-corpus-"))
    corpus = corpus_workdir / "corpus"
    corpus.mkdir()
    entries = corpus / "entries.jsonl"
    original = (ensure_corpus(REPO) / "entries.jsonl").read_text(encoding="utf-8")
    try:
        lines = original.splitlines()
        entries.write_text("\n".join(lines[:-200]) + "\n", encoding="utf-8")
        copy_measured = dict(measured)
        copy_measured["scanner_markers"] = measure_scanner_markers(REPO, corpus)
        if copy_measured["scanner_markers"] == base:
            return False, "改副本语料（去掉 200 行）后标记数**没变** ⇒ 变异前提不成立"
        problems = run_checks(base_texts, copy_measured)
        if not problems:
            return False, "本应报红，却一条问题都没有 ⇒ 守卫恒绿"
        if not any(p.startswith(f"[{expect_cid}]") for p in problems):
            return False, (
                f"报红了，但**没命中预期契约 {expect_cid}** ⇒ "
                f"实际命中：{[p.split(']')[0] for p in problems]}"
            )
        return True, (
            f"改语料副本（实测侧）⇒ 标记数 "
            f"{base['scanner_markers']} → "
            f"{copy_measured['scanner_markers']['scanner_markers']} "
            f"⇒ 命中 {expect_cid}"
        )
    finally:
        shutil.rmtree(corpus_workdir, ignore_errors=True)


def _run_candidate_deps_side_mutation(measured: dict, base_texts: dict,
                                     expect_cid: str) -> tuple[bool, str]:
    """M11「MSRV 比较口径活性」：把版本比较改成**不补零** ⇒ 计数变 ⇒ 必须报红。

    ⚠️ **为什么这条必须存在**（第三十五轮收尾实测）：
      Python 的元组比较是**逐项**比 ⇒ `(1, 85, 0) > (1, 85)` 为 **True**
      ⇒ **不补零**就会把声明 `rust-version = "1.85.0"`（**恰好等于** 1.85，**不超**）
      的包**误计**成「声明 MSRV > 1.85」⇒ 实测 Tauri 多算 **7** 个、Slint 多算 **10** 个
      ⇒ 而第三十五轮独立核验给出的数字正是这样算出来的
      ⇒ 所以**口径本身必须有牙齿**：否则下一次有人「简化」这个比较函数，
      数字会静默变错，而**没有任何守卫会报红**。
    ⚠️ **M11 能覆盖什么、不能覆盖什么**（实测，见 §2 的收尾核验）：
      · **覆盖**：有人把「怎么比版本号」这段逻辑改坏（删掉补零等），
        而**基线仍是补零口径** ⇒ M11 看到计数变了 ⇒ 报红并命中 cand_deps 契约。
      · **不覆盖**：有人把**基线口径本身**改坏 ⇒ 此时 M11 的前后两次测量
        **用的是同一个错口径** ⇒ 计数「没变」⇒ M11 如实报「变异前提不成立」
        （这是**如实报告**，不是漏报）。
        ⇒ 而这条路径由**另一道门**兜住：`measure_depchain()` 会发现主仓里出现
          「声明恰好 1.85.0 的包」⇒ GuardError ⇒ 本轮结论不成立（fail-closed）
          ⇒ 实测：改坏补零后，套件干净地报出「依赖链里有 3 个包的 rust-version > 1.85」
          并**列出包名**（hashbrown 0.17.1 / image 0.25.9 / moxcms 0.7.11）。
      ⇒ 两道门合起来：**口径错 ⇒ 一定红**，且**归因说得清是哪一族、为什么**。
      ⇒ ⚠️ 另：修好后 `run_checks()` 对**缺测量**的族统一用 `[测量失败]` 前缀
        ⇒ **不撞契约编号** ⇒ 别的族崩了也不会「顶包」到某条变异的归因上。
    """

    ok, base = _measured_or_fail(measured, "cand_deps")
    if not ok:
        return False, str(base)

    def broken_ver(text: str) -> tuple[int, ...]:
        # ⚠️ 刻意**不补零**（这就是那个坑）
        return tuple(int(x) for x in text.split("."))

    copy_measured = dict(measured)
    try:
        copy_measured["cand_deps"] = measure_candidate_deps(ver=broken_ver)
    except GuardError as exc:
        return False, f"改口径后测量失败（GuardError）：{exc}"
    if copy_measured["cand_deps"] == base:
        return False, (
            "把 MSRV 比较改成不补零后**计数没变** ⇒ 变异前提不成立"
            "（⚠️ 「没变」有**两种**可能，**不能只说一种**（收尾核验 E1 实测指出的旧文案错误）："
            "① 依赖树里**没有**声明恰好 1.85.0 的包 ⇒ 两种口径结果**本来就相同**"
            "⇒ 这条变异**测不出东西**；"
            "② **基线口径本身已经不补零** ⇒ 前后两次用的是同一个错口径 ⇒ 变异无效。"
            "② 这种情形由 `measure_depchain()` 的 fail-closed 兜住："
            "它会报出「依赖链里有 N 个包的 rust-version > 1.85」并**列出包名**。"
            "⇒ 两种都**不构成**「口径被改坏」的证据 ⇒ 本条变异**不成立**。）"
        )
    problems = run_checks(base_texts, copy_measured)
    if not problems:
        return False, "本应报红，却一条问题都没有 ⇒ 守卫恒绿"
    if not any(p.startswith(f"[{expect_cid}]") for p in problems):
        return False, (
            f"报红了，但**没命中预期契约 {expect_cid}** ⇒ "
            f"实际命中：{[p.split(']')[0] for p in problems]}"
        )
    return True, (
        f"把 MSRV 比较改成不补零（实测侧）⇒ Tauri "
        f"{base['tauri_msrv_over_1_85']} → "
        f"{copy_measured['cand_deps']['tauri_msrv_over_1_85']} / Slint "
        f"{base['slint_msrv_over_1_85']} → "
        f"{copy_measured['cand_deps']['slint_msrv_over_1_85']}"
        f" ⇒ 命中 {expect_cid}"
    )


def _run_missing_family_failclosed_check(base_texts: dict) -> tuple[bool, str]:
    """M12：基线测量**缺族**时，两个变异函数必须**干净地 fail-closed**。

    ⚠️ **为什么这条必须存在**（第六轮独立核验 F-1 实测）：
      `measure_all_isolated()` 会**吞掉**取数器的非 GuardError 异常 ⇒ 族**缺键**
      ⇒ 变异函数里直接 `measured["cand_deps"]` ⇒ **KeyError 裸 traceback**
      ⇒ failures 列表在 traceback 前**永不打印** ⇒ 本该归因的那条变异**静默消失**
      （这正是本轮 Low-2 声称已堵的病种：族级 catch 补上了，**变异内部又开了个口子**）
    ⇒ 本条变异把这条路径**钉死**：去掉 `_measured_or_fail` ⇒ 这里当场报红。
    """
    empty: dict = {}
    for label, fn in (
        ("M6 语料侧", lambda: _run_corpus_side_mutation(empty, base_texts, "")),
        ("M11 依赖树侧", lambda: _run_candidate_deps_side_mutation(empty, base_texts, "")),
    ):
        try:
            ok, detail = fn()
        except Exception as exc:  # noqa: BLE001  # ⚠️ 这里就是要抓「抛异常」
            return False, (
                "%s变异在基线**缺族**时抛了 %s: %s ⇒ 裸 traceback ⇒ "
                "failures 列表来不及打印 ⇒ 归因丢失"
                % (label, type(exc).__name__, exc)
            )
        if ok:
            return False, "%s变异在基线**缺族**时竟判「成立」⇒ 守卫形同虚设" % label
        if "缺少" not in detail:
            return False, "%s变异缺族时的说明没点名缺族：%r" % (label, detail)
    return True, "基线缺族时两个变异函数都**干净地 fail-closed**（无裸 traceback）"


def mutation_suite() -> int:
    """变异套件：证明这条守卫**有牙齿**。

    ⚠️ 断言必须**命中预期的契约编号** —— 只断言「变红」太弱。

    ⚠️ 全部变异都在**临时副本**上做 ⇒ 不碰真实仓库。
    """
    failures: list[str] = []
    with tempfile.TemporaryDirectory(prefix="cm3-doc-contracts-mut-") as tmp:
        copy = Path(tmp) / "repo"
        # ⚠️ 排除 `target` / `.git` ⇒ 副本只含源码与文档（否则会拷走几个 GB）
        shutil.copytree(REPO, copy, ignore=shutil.ignore_patterns("target", ".git"))
        # ⚠️ **要覆盖全部契约文档**（不只 MUTATIONS 提到的那些）
        #   ⇒ 否则新登记的契约在变异套件里**读到空** ⇒ 报「读不到」
        #   ⇒ 变异套件会带着**与被测变异无关**的问题跑（噪声）
        base_texts = {
            rel: (copy / rel).read_text(encoding="utf-8")
            for rel in {c[0] for c in CONTRACTS}
            if (copy / rel).exists()
        }
        # 实测值在**真实仓库**上量一次（不跑 cargo test ⇒ 避免在副本里重编）
        # ⚠️ **逐族隔离**（第三十五轮收尾独立核验 Low-2）：一个族崩了，
        #   别的族仍要能测 ⇒ 否则崩在 `measure_depchain` 时 M11 的归因就丢了
        measured, measure_errors = measure_all_isolated()

        executed = 0
        for name, rel, transform, expect_cid in MUTATIONS:
            if rel == "MEASURE:cand_deps":
                # ── M11「MSRV 比较口径活性」：改**实测侧的口径** ⇒ 计数变 ⇒ 必须报红
                ok, detail = _run_candidate_deps_side_mutation(
                    measured, base_texts, expect_cid)
                if ok:
                    executed += 1
                    print(f"✅ {name} ⇒ {detail}")
                else:
                    failures.append(f"{name}：{detail}")
                continue
            if rel == "META:missing-family":
                # ── M12「缺族须 fail-closed」：断言的是「**不得崩**」
                ok, detail = _run_missing_family_failclosed_check(base_texts)
                if ok:
                    executed += 1
                    print(f"✅ {name} ⇒ {detail}")
                else:
                    failures.append(f"{name}：{detail}")
                continue
            if rel is None:
                # ── M6「实测侧活性」：改**语料副本** ⇒ 扫描器标记数变 ⇒ 必须报红
                #   ⚠️ 前面的变异改的是**文档侧**；这条改的是**实测侧**
                #   ⇒ 它证明的正是 F-4 / L-2 要堵的那件事：
                #   **「依赖/语料一变，文档里的数字立刻报警」**，而不是「文档没动就没事」。
                ok, detail = _run_corpus_side_mutation(measured, base_texts, expect_cid)
                if ok:
                    executed += 1
                    print(f"✅ {name} ⇒ {detail}")
                else:
                    failures.append(f"{name}：{detail}")
                continue
            mutated = transform(base_texts[rel])
            if mutated is None:
                failures.append(f"{name}：变异前提不成立（{rel} 里找不到可变的措辞）")
                continue
            texts = dict(base_texts)
            texts[rel] = mutated
            problems = run_checks(texts, measured)
            if not problems:
                failures.append(f"{name}：本应报红，却一条问题都没有 ⇒ 守卫恒绿")
            elif not any(p.startswith(f"[{expect_cid}]") for p in problems):
                failures.append(
                    f"{name}：报红了，但**没命中预期契约 {expect_cid}** ⇒ "
                    f"实际命中：{[p.split(']')[0] for p in problems]}"
                )
            else:
                executed += 1
                print(f"✅ {name} ⇒ 命中 {expect_cid}")

        # ⚠️ 测量失败的族 ⇒ **本轮结论不成立** ⇒ 如实报红（而不是静默跳过）
        for kind, message in sorted(measure_errors.items()):
            failures.append(
                f"测量族 {kind!r} 测量失败 ⇒ 本轮结论不成立：{message}"
            )

        # ⚠️ **实际执行条数必须等于清单长度**（第二十三轮独立核验 F3 的修复）：
        #   「声明的条数」与「真的跑了多少条」分家 ⇒ 守卫会宣称 N/N 全绿而其实少跑一条。
        #   ⇒ 现在**自己数**：分家时当场报红（不再靠 `+1` 补偿那种硬编码）。
        if executed != len(MUTATIONS):
            failures.append(
                f"实际执行的变异 {executed} 条 ≠ 清单 {len(MUTATIONS)} 条 "
                f"⇒ 清单与实现分家（⚠️ 这正是「+1 补偿」形态的老毛病）"
            )

    for failure in failures:
        print("❌ " + failure)
    if failures:
        print(f"⇒ 变异套件 {len(failures)} 项失败")
        return 1
    print(
        f"✅ {SELF_MUTATION_COUNT}/{SELF_MUTATION_COUNT} 条变异全部符合预期（守卫有牙齿）"
    )
    return 0


# ── 主流程 ──────────────────────────────────────────────────────────────────

def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="文档手写数字 ↔ 实测值一致性守卫")
    parser.add_argument("--self-test", action="store_true", help="只跑自测")
    parser.add_argument("--mutation-suite", action="store_true", help="只跑变异套件")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()
    if args.mutation_suite:
        return mutation_suite()

    print("▶ 测量实测值")
    try:
        measured = measure_all()
    except GuardError as exc:
        print(f"❌ {exc}")
        print("⇒ 测量失败 ⇒ 守卫不得给出「通过」结论")
        return 2
    for kind, values in measured.items():
        print(f"   {kind}: {values}")

    print()
    print("▶ 校验「文档里的数字 ↔ 实测值」")
    doc_texts: dict[str, str] = {}
    for rel in {c[0] for c in CONTRACTS}:
        path = REPO / rel
        if not path.exists():
            doc_texts[rel] = ""
            continue
        doc_texts[rel] = path.read_text(encoding="utf-8")

    problems = run_checks(doc_texts, measured)
    if problems:
        print("❌ 文档里的数字与实测不一致：")
        for problem in problems:
            print("   · " + problem)
        print("   ⇒ 文档里的这些数字是**手写副本** ⇒ 必须与实测一致（否则会腐烂）。")
        return 1
    print("✅ 全部契约一致")
    ids = check_ids()
    for rel, pattern, _fields, _kind in CONTRACTS:
        print(f"   [{ids[(rel, pattern)]}] {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
