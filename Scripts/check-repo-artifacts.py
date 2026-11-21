#!/usr/bin/env python3
"""仓内**编译产物**守卫：把「仓内零产物」从**git 口径**改成**文件系统口径**。

⚠️ **为什么要有这个**（第六轮独立核验 F-2 实测 + 我方复核）：
  `target/` 早已在 `.gitignore` 里 ⇒ **git status 永远看不见它**
  ⇒ 「跑完门禁后仓内是干净的」用 git 判定**恒为真**
     （哪怕仓内躺着一个 3 GB 的 `target/`）
  ⇒ 该不变量此前**没有任何机器判据** ⇒ 污染可以**无声发生**。
  ⇒ 现在改成**文件系统口径**：直接遍历目录树找产物目录。

三类产物、三种判定（**判据在文件系统，不在 git**）：

| 产物 | 判定 | 理由 |
|---|---|---|
| `target/`（任意层级） | **违规** | 本仓约定「cargo 产物一律出仓库」 |
| `apps/ui-candidates/*/gen/schemas/` | **允许** | Tauri **构建期生成**（可再生、已 gitignore） |
| `__pycache__/` / `*.pyc` | **允许** | Python 字节码（已 gitignore） |

⚠️ **「允许」≠「不用管」**：每个允许项都必须**确实被 gitignore**
  ⇒ 否则 `git add -A` 会把它带进库 ⇒ 本守卫用 `git check-ignore` **实测**这一条
  （不是复述 `.gitignore` 的文本 ⇒ 改了 .gitignore 立刻失配）。

用法：
    python3 Scripts/check-repo-artifacts.py                 # 查当前仓库
    python3 Scripts/check-repo-artifacts.py --repo PATH      # 查指定仓库
    python3 Scripts/check-repo-artifacts.py --self-test      # 自测（证明分类有牙齿）

退出码：0 = 干净；1 = 发现问题；2 = 用法/环境错误。
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_REPO = Path(__file__).resolve().parent.parent

VIOLATION = "violation"
ALLOWED = "allowed"
NORMAL = "normal"


class GuardError(RuntimeError):
    """守卫**自己**跑不动（不是「发现违规」）⇒ 必须与「发现违规」区分开。"""


def classify(rel: str) -> str:
    """把仓内相对路径分类成 VIOLATION / ALLOWED / NORMAL。

    ⚠️ **纯函数**（不碰文件系统）⇒ 自测可以直接喂样本。
    """
    parts = rel.replace("\\", "/").split("/")
    if "target" in parts:
        return VIOLATION
    if "__pycache__" in parts or parts[-1].endswith(".pyc"):
        return ALLOWED
    if (
        len(parts) >= 4
        and parts[0] == "apps"
        and parts[1] == "ui-candidates"
        and parts[-1] == "schemas"
        and parts[-2] == "gen"
    ):
        return ALLOWED
    return NORMAL


def scan(root: Path) -> tuple[list[str], list[str]]:
    """遍历目录树 ⇒ 返回 (违规目录, 允许目录)（相对仓库根、正斜杠、已排序）。

    ⚠️ **不进入**产物目录内部 ⇒ 否则一个 `target/` 会被展开成上千条。
    """
    violations: list[str] = []
    allowed: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root)
        if rel_dir.parts and rel_dir.parts[0] == ".git":
            dirnames[:] = []
            continue
        keep: list[str] = []
        for name in sorted(dirnames):
            rel = name if str(rel_dir) == "." else str(rel_dir / name)
            kind = classify(rel)
            if kind == VIOLATION:
                violations.append(rel)
            elif kind == ALLOWED:
                allowed.append(rel)
            else:
                keep.append(name)
        dirnames[:] = keep
        for name in sorted(filenames):
            rel = name if str(rel_dir) == "." else str(rel_dir / name)
            if classify(rel) == ALLOWED and rel not in allowed:
                allowed.append(rel)
    return sorted(violations), sorted(allowed)


def is_ignored(repo: Path, rel: str) -> bool:
    """**实测**这个路径会不会被 git 忽略（`git check-ignore --no-index`）。

    ⚠️ `--no-index` ⇒ 只看 ignore 规则、不看 index ⇒ 对**尚不存在**的路径也有效
      ⇒ 于是「已知的允许产物模式」即使此刻不在仓里也能被静态校验。
    """
    proc = subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", rel],
        cwd=repo, capture_output=True, text=True,
    )
    if proc.returncode not in (0, 1):
        raise GuardError(
            "git check-ignore 失败（退出码 %d）：%s"
            % (proc.returncode, proc.stderr.strip()[:400])
        )
    return proc.returncode == 0


def known_probes(repo: Path) -> list[str]:
    """**静态**要校验的「允许产物」探针路径（即便此刻不存在也要校验 ignore 规则）。

    ⇒ CI 的干净 checkout 里这些目录**不存在** ⇒ 只有静态校验才判得出来。
    """
    probes = ["probe.pyc", "Scripts/__pycache__/probe.pyc"]
    cand = repo / "apps" / "ui-candidates"
    if cand.is_dir():
        for crate in sorted(p for p in cand.iterdir() if p.is_dir()):
            probes.append("apps/ui-candidates/%s/gen/schemas/probe.json" % crate.name)
    return probes


def collect_problems(repo: Path) -> list[str]:
    """返回**问题列表**（空列表 = 干净）。"""
    if not (repo / ".git").exists():
        raise GuardError("%s 不是 git 仓库 ⇒ 无法判定 ignore ⇒ 结论不成立" % repo)
    violations, allowed = scan(repo)
    problems: list[str] = []
    for rel in violations:
        problems.append(
            "%s ⇒ **编译产物落在仓内** ⇒ 本仓约定「cargo 产物一律出仓库」"
            "（把 CARGO_TARGET_DIR 指到仓库外，或删掉它）" % rel
        )
    for rel in allowed:
        if not is_ignored(repo, rel):
            problems.append(
                "%s ⇒ 允许的构建期产物，但**没有被 gitignore**"
                " ⇒ `git add -A` 会把它带进库" % rel
            )
    for probe in known_probes(repo):
        if not is_ignored(repo, probe):
            problems.append(
                "%s ⇒ 应当被 gitignore（已知的构建期产物）⇒ 实际**没有**"
                " ⇒ `git add -A` 会把它带进库" % probe
            )
    return problems


def check(repo: Path) -> int:
    """跑判定 ⇒ 打印 ⇒ 返回退出码。"""
    try:
        problems = collect_problems(repo)
    except GuardError as exc:
        print("❌ 守卫自己跑不动：%s" % exc)
        return 2
    if problems:
        print("❌ 仓内产物问题 %d 项：" % len(problems))
        for problem in problems:
            print("   · %s" % problem)
        print("⇒ 退出码 1")
        return 1
    _, allowed = scan(repo)
    print(
        "✅ 仓内无编译产物（target/）；允许的构建期产物 %d 个，"
        "均已被 gitignore（文件系统口径 ⇒ 不受 git 口径失明影响）" % len(allowed)
    )
    return 0


def self_test() -> int:
    """自测：证明分类与「未忽略 ⇒ 报红」**有牙齿**。

    ⚠️ 自测失灵 ⇒ 守卫不得给出「通过」结论（退出非 0）。
    """
    failures: list[str] = []

    # ① 分类（纯函数）
    for rel, want in (
        ("target", VIOLATION),
        ("apps/ui-candidates/clipmemory-ui-tauri/target", VIOLATION),
        ("a/b/target/debug", VIOLATION),
        ("Scripts/__pycache__", ALLOWED),
        ("Scripts/check-x.pyc", ALLOWED),
        ("apps/ui-candidates/clipmemory-ui-tauri/gen/schemas", ALLOWED),
        ("apps/clipmemory-ui-bridge/src/lib.rs", NORMAL),
        ("apps/ui-candidates/clipmemory-ui-tauri/src/main.rs", NORMAL),
        ("targetfoo/bar", NORMAL),
    ):
        got = classify(rel)
        if got != want:
            failures.append("classify(%r) = %r，应为 %r" % (rel, got, want))

    with tempfile.TemporaryDirectory(prefix="cm3-repo-artifacts-") as tmp:
        # ② scan 能把植入的产物**找全**（且不进入产物目录内部）
        tree = Path(tmp) / "tree"
        (tree / "target" / "debug").mkdir(parents=True)
        (tree / "Scripts" / "__pycache__").mkdir(parents=True)
        (tree / "apps" / "ui-candidates" / "c" / "gen" / "schemas").mkdir(parents=True)
        (tree / "apps" / "ui-candidates" / "c" / "target").mkdir(parents=True)
        (tree / "src").mkdir(parents=True)
        (tree / "src" / "main.rs").write_text("x", encoding="utf-8")
        violations, allowed = scan(tree)
        if violations != ["apps/ui-candidates/c/target", "target"]:
            failures.append("scan 未找全违规目录：%r" % (violations,))
        if allowed != ["Scripts/__pycache__", "apps/ui-candidates/c/gen/schemas"]:
            failures.append("scan 未找全允许目录：%r" % (allowed,))

        # ③ 「允许但**没被** gitignore ⇒ 必须报红」（空 git 仓 ⇒ 什么都被忽略）
        repo = Path(tmp) / "repo"
        repo.mkdir()
        (repo / "__pycache__").mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        try:
            problems = collect_problems(repo)
        except GuardError as exc:
            problems = ["守卫自己跑不动：%s" % exc]
        if not problems:
            failures.append("空 git 仓里的 __pycache__ 竟没被判为问题 ⇒ ignore 判定形同虚设")
        elif "没有被 gitignore" not in problems[0]:
            failures.append("问题说明没点名「没有被 gitignore」：%r" % (problems[0],))

        # ④ 反向对照：**被** gitignore ⇒ 不得报红
        (repo / ".gitignore").write_text("__pycache__/\n*.pyc\n", encoding="utf-8")
        try:
            problems = collect_problems(repo)
        except GuardError as exc:
            problems = ["守卫自己跑不动：%s" % exc]
        if problems:
            failures.append("已被 gitignore 的产物竟仍被报红：%r" % (problems,))

    for failure in failures:
        print("❌ " + failure)
    if failures:
        print("⇒ 自测 %d 项失败 ⇒ 守卫不得给出「通过」结论" % len(failures))
        return 1
    print("✅ 自测通过（4 组：分类 / 扫描 / 未忽略须报红 / 已忽略不得报红）")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="仓内编译产物守卫（文件系统口径）")
    parser.add_argument("--repo", default=str(DEFAULT_REPO), help="仓库路径（默认：本仓）")
    parser.add_argument("--self-test", action="store_true", help="只跑自测")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    return check(Path(args.repo).resolve())


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
