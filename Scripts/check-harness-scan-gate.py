#!/usr/bin/env python3
"""check-harness-scan-gate —— 「明文扫描的判定不可被绕过」的**机器守卫**。

⚠️ **这个守卫的形态换过两次**（两次都是被独立核验证伪后改的）：

**第一版（第十三轮的修法）**：靠 crate 级 ``#![deny(clippy::let_underscore_must_use)]``
保证「调用点不能丢弃判定结果」。第十四轮独立核验 **实测证伪**：
- `std::mem::drop(expr)` / `expr.unwrap_or(0)` ⇒ **照样编译通过**
  （那条 lint 只覆盖 `let _ =` **一种**语法形态）；
- clippy lint **只在 `cargo clippy` 下求值** ⇒ `cargo build` / `cargo test` /
  `cargo run` 下**完全惰性** ⇒ 实测 `let _ =` 变体在 `cargo run` 里 **exit 0**、
  磁盘上真躺着明文、而 `cargo test` **全绿**。

**第二版（第十四轮的修法）**：门函数返回 ``usize``（不是 ``Result``），
判定失败 ⇒ **直接终止进程**。第十五轮独立核验**又实测证伪**：
- ``plaintext_scan_gate_check``（返回 ``Result`` 的纯判定变体）**仍在生产构建里**
  ⇒ 生产调用点改调它并丢弃结果 ⇒ 整条门被跳过 ⇒ exit 0 + 明文在盘 + JSON 报 ``hits=0``。

⇒ **现在的形态（把「Result 变体」从生产构建里彻底移除）**：

- 判定 + 活性探针只有**一个实现** ``gate_inner``，失败时交给
  ``on_fail: impl FailSink``（``FailSink::fail`` 返回 ``!``）⇒ **没有任何 Result 变体**
  ⇒ **调用方写不出一个「不失败的 sink」** ⇒ 判定不可能被悄悄跳过；
  ⚠️ ``!`` 写在 ``Fn`` trait 的**参数位置**（``FnOnce(String) -> !``）仍是**实验特性**
  ⇒ 实测在 MSRV 1.85 上编译失败（E0658）⇒ 故写成自己的 ``FailSink`` trait
  （``-> !`` 作为**方法返回类型**是稳定的）⇒ 同样的类型性质，不依赖实验特性；
- ``plaintext_scan_gate_check`` 带 ``#[cfg(test)]`` ⇒ **生产二进制里根本不存在**
  ⇒ 「生产代码调它并丢弃 Result」这种绕过**在编译期就不存在**。

## 本守卫的断言（1 条基线 + 一组变异；具体条数见脚本输出 ⇒ 这里**不手写**数字）

==========  ==============================================================
断言        判据
==========  ==============================================================
baseline    ① clippy **必须绿**；② **门函数自检**（``--self-check-plaintext-gate``）
            **必须以非 0 退出**且输出含判定消息「存储文件里搜到了」
            ⇒ 证明「判定失败 ⇒ 终止进程」这条**真的成立**
``M-A``     删掉**判定分支**（判定永远判通过）⇒ 自检**必须变红**
            （退出码 0 + 输出含「没有终止进程」）⇒ 证明 CI 那条自检**能抓住退化**
``M-B``     生产代码引用**仅测试可见**的 ``Result`` 变体
            （``plaintext_scan_gate_check``）⇒ **必须编译不过**
            ⇒ 证明「生产二进制里根本不存在可被丢弃的错误」
``M-C``     写一个**不失败**的 sink（去掉 ``exit``）⇒ **必须编译不过**
            ⇒ 证明「调用方写不出一个不失败的 sink」这条**类型性质**成立
==========  ==============================================================

⚠️ **断言要能证伪**：只断言「变红」太弱 ⇒ 每条都断言**预期的退出码与输出片段**。

⚠️ **cargo 陈旧缓存假绿**：整目录重拷会保留原 mtime（``copy2``）
   ⇒ 「文件内容变了但 mtime 没变」⇒ cargo **不重编** ⇒ 跑的是**上一次的产物**
   ⇒ 结论全错（这个坑真的踩过一次）。
   ⇒ 这里每次**写回**变异文件时 mtime 变成「现在」⇒ cargo 一定重编。

⚠️ **全程零污染**：只动 ``tempfile`` 里的仓库副本 ⇒ **工作区零改动**；
   编译产物只落在临时目录 ⇒ 不污染仓库的 ``target/``。

用法
----
    python3 Scripts/check-harness-scan-gate.py

退出码：0 = 全部符合预期；1 = 有断言不符合预期；2 = 环境不满足
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

#: harness 源码（相对仓库根）。
HARNESS = "tools/stage1-core-harness/src/main.rs"

#: 判定分支（M-A 删掉它 ⇒ 判定永远判通过）。
VERDICT_OLD = (
    "    let hits = scan_plaintext(store_bytes, markers);\n"
    "    if hits > 0 {\n"
    "        on_fail.fail(plaintext_verdict_message(hits));\n"
    "    }\n"
    "    hits"
)
VERDICT_NEW = (
    "    let hits = scan_plaintext(store_bytes, markers);\n"
    "    hits"
)

#: 门函数的失败 sink（M-C 去掉 `exit` ⇒ 那个 sink **不再返回 `!`**）。
SINK_OLD = (
    '        eprintln!("❌ 明文扫描判据失败：{reason}");\n'
    "        std::process::exit(1);"
)
SINK_NEW = '        eprintln!("❌ 明文扫描判据失败：{reason}");'

#: 生产调用点（M-B 让它去调**仅测试可见**的 `Result` 变体 ⇒ 必须编译不过）。
CALL_OLD = "    let hits = plaintext_scan_gate(&store_bytes, &markers);"
CALL_NEW = "    let _ = plaintext_scan_gate_check(&store_bytes, &markers);"

#: 仅测试构建才存在的 `Result` 变体（生产二进制里**必须不存在**）。
RESULT_VARIANT = "plaintext_scan_gate_check"

#: 判定失败时门函数打印的消息（自检模式据此确认「是判定失败，不是别的错」）。
VERDICT_MARKER = "存储文件里搜到了"

#: 自检模式在「门函数没有终止进程」时打印的消息。
NOT_TERMINATED_MARKER = "没有终止进程"

#: 文档里必须逐字出现的条数声明（防止「手写数字当契约」腐烂）。
#:
#: ⚠️ **逐文件逐字**（不是一个全局短语）—— 因为各处的**措辞不同**
#:   （README 用「（N 条变异，含反向对照）」，CI 用「（N 条变异必须逐条符合预期）」；
#:     N 由清单长度算 ⇒ 这里**不手写**数字）
#:   ⇒ 统一措辞会破坏各文件自己的可读性。
#:
#: ⚠️ **覆盖面是「治本」的关键**（2026-11-18 第十六轮核验 M-2 实测）：
#:   原先只校验设计文档一处 ⇒ `AGENTS.md` / `README.md` / **CI workflow**
#:   是**不被守住的第二份真值** ⇒ 实测把 `AGENTS.md` 的 3 改成 2，
#:   本守卫**依然全绿**（rc=0）；CI workflow 的步骤名更是直接腐烂成「别的条数」。
#:   ⇒ 现在四份副本**全部**被守住。
#:
#: ⚠️ **本表已降级为「措辞一致性」检查**（2026-11-18 发现式守卫落地后）：
#:   「**有哪些副本**」这件事由 `Scripts/check-count-contracts.py` 用
#:   **全局发现 + 残留扫描**接管（新增副本没登记 ⇒ 直接报红 ⇒ 不再失明）；
#:   本表只继续保证「这四处的**措辞**没被改坏」。
#:   ⇒ 表里的数字一律用 `len(MUTATIONS)` 算 ⇒ **不手写**（本表定义在 MUTATIONS 之后）。
#:
#: ⚠️ **定义位置**：`DOC_PHRASES` 与 `SCAN_GATE_MUTATION_COUNT` 都必须定义在
#:   `MUTATIONS` **之后**（数字用 `len(MUTATIONS)` 算 ⇒ **不手写**）
#:   ⇒ 真实定义见下方。


# ── 变异清单 ────────────────────────────────────────────────────────────────

class Mutation:
    """一条变异。"""

    def __init__(self, mid, desc, apply, expect, checker):
        self.mid = mid
        self.desc = desc
        self.apply = apply  # (repo: Path) -> None
        self.expect = expect  # (rc: int, out: str) -> str | None（None = 符合预期）
        self.checker = checker  # "selfcheck" | "clippy"


def _replace_in(repo: Path, rel: str, old: str, new: str) -> None:
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise AssertionError(f"变异前提不成立：{rel} 里找不到 {old!r}")
    # ⚠️ 用 write_text（**不是** shutil.copy2）⇒ mtime 变成「现在」⇒ cargo 一定重编
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _m_verdict_neutered(mutation: Mutation, repo: Path) -> None:
    """删掉判定分支 ⇒ 判定永远判通过 ⇒ 自检必须变红。"""
    _replace_in(repo, HARNESS, VERDICT_OLD, VERDICT_NEW)


def _m_result_variant_in_production(mutation: Mutation, repo: Path) -> None:
    """生产调用点去调**仅测试可见**的 `Result` 变体 ⇒ 必须编译不过。"""
    _replace_in(repo, HARNESS, CALL_OLD, CALL_NEW)


def _m_non_failing_sink(mutation: Mutation, repo: Path) -> None:
    """写一个**不失败**的 sink ⇒ 必须编译不过。

    ⚠️ sink 类型是**自写的 `trait FailSink`**（不是 `Fn` trait）⇒
      它的 `fail` 方法**返回类型**是 `!` ⇒ 写成「只打印不终止」就**类型不匹配**。
      ⚠️ `!` 写在 `Fn` trait 的**参数位置**（`FnOnce(String) -> !`）是**实验特性**
      （MSRV 1.85 实测 `error[E0658]`）⇒ 只能用**方法返回类型**表达「不返回」。
    """
    _replace_in(repo, HARNESS, SINK_OLD, SINK_NEW)


MUTATIONS: list[Mutation] = [
    Mutation(
        "M-A",
        "判定分支被删（判定永远判通过）⇒ 自检必须变红",
        _m_verdict_neutered,
        lambda rc, out: (
            None
            if rc == 0 and NOT_TERMINATED_MARKER in out
            else f"期望「退出码 0 且输出含 `{NOT_TERMINATED_MARKER}`」，"
            f"实际 rc={rc}、输出含该串 = {NOT_TERMINATED_MARKER in out}"
        ),
        "selfcheck",
    ),
    Mutation(
        "M-B",
        "生产代码引用**仅测试可见**的 `Result` 变体 ⇒ 必须编译不过",
        _m_result_variant_in_production,
        lambda rc, out: (
            None
            if rc != 0 and "cannot find" in out and RESULT_VARIANT in out
            else f"期望「编译不过且输出含 `cannot find` 与 `{RESULT_VARIANT}`」，"
            f"实际 rc={rc}、含 cannot find = {'cannot find' in out}、"
            f"含符号名 = {RESULT_VARIANT in out}"
        ),
        "clippy",
    ),
    Mutation(
        "M-C",
        "写一个**不失败**的 sink（去掉 `exit`）⇒ 必须编译不过（sink 类型是 `-> !`）",
        _m_non_failing_sink,
        lambda rc, out: (
            None
            if rc != 0 and ("mismatched types" in out or "expected `!`" in out)
            else f"期望「编译不过且输出含类型不匹配的信息」，实际 rc={rc}"
        ),
        "clippy",
    ),
]


#: 文档里必须逐字出现的条数声明（措辞一致性检查）。
#:
#: ⚠️ **数字用 `len(MUTATIONS)` 算** ⇒ 不手写 ⇒ 加变异时不必改这里。
#: 本守卫变异套件的条数（**由清单长度算** ⇒ 不手写 ⇒ 不可能与清单分家）。
#:
#: ⚠️ 第二十轮 Medium-2：原先是**裸整数** ⇒ 它与清单分家时没有任何东西拴着它
#:   ⇒ 现在**由清单长度算** ⇒ 结构上不可能分家。
SCAN_GATE_MUTATION_COUNT = len(MUTATIONS)

DOC_PHRASES: tuple[tuple[str, str], ...] = (
    ("docs/design/stage1-core-minimal-chain.md",
     f"扫描门守卫变异套件：**{len(MUTATIONS)} 条变异**"),
    ("AGENTS.md",
     f"扫描门守卫变异套件：**{len(MUTATIONS)} 条变异**"),
    ("README.md",
     f"扫描门守卫变异套件（{len(MUTATIONS)} 条变异，含反向对照）"),
    (".github/workflows/stage0.yml",
     f"扫描门守卫的变异验证（{len(MUTATIONS)} 条变异必须逐条符合预期）"),
)


# ── 运行器 ──────────────────────────────────────────────────────────────────

def _run(repo: Path, target_dir: Path, cmd: list[str], timeout: int = 1200) -> tuple[int, str]:
    env = dict(os.environ)
    env["CARGO_TARGET_DIR"] = str(target_dir)
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run(
        cmd,
        cwd=repo,
        capture_output=True,
        text=True,
        env=env,
        timeout=timeout,
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def run_clippy(repo: Path, target_dir: Path) -> tuple[int, str]:
    """跑 CI 里那条 clippy（**同一形状** ⇒ 守卫与 CI 判据同源）。"""
    return _run(
        repo,
        target_dir,
        [
            "cargo", "clippy", "-p", "stage1-core-harness",
            "--all-targets", "--locked", "--", "-D", "warnings",
        ],
    )


def run_self_check(repo: Path, target_dir: Path) -> tuple[int, str]:
    """跑门函数自检模式（**不需要语料**）⇒ 判定失败时必须 exit 1。"""
    return _run(
        repo,
        target_dir,
        [
            "cargo", "run", "--locked", "-p", "stage1-core-harness",
            "--", "--self-check-plaintext-gate",
        ],
    )


def snapshot(repo: Path) -> dict[str, bytes]:
    """拍一张「所有文件内容」的快照（用于逐条复原）。"""
    files: dict[str, bytes] = {}
    for path in repo.rglob("*"):
        if ".git" in path.parts or "target" in path.parts:
            continue
        if path.is_file():
            files[str(path.relative_to(repo))] = path.read_bytes()
    return files


def restore(repo: Path, snap: dict[str, bytes]) -> None:
    """把副本复原成基线（**写回 ⇒ mtime 变成「现在」⇒ cargo 一定重编**）。"""
    for path in repo.rglob("*"):
        if ".git" in path.parts or "target" in path.parts:
            continue
        if path.is_file():
            rel = str(path.relative_to(repo))
            if rel not in snap:
                path.unlink()
    for rel, data in snap.items():
        path = repo / rel
        if not path.exists() or path.read_bytes() != data:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)


def check_docs() -> list[str]:
    """校验「文档里的条数」与「脚本自己的条数」一致 ⇒ 文档里的数字不是第二个真值。

    ⚠️ **每份副本都要守**（第十六轮 M-2）⇒ 覆盖设计文档 / `AGENTS.md` /
    `README.md` / CI workflow 四处。
    """
    problems: list[str] = []
    for rel, phrase in DOC_PHRASES:
        path = REPO / rel
        if not path.exists():
            problems.append(f"{rel}：不存在 ⇒ 无法校验条数契约")
            continue
        text = path.read_text(encoding="utf-8")
        if phrase not in text:
            problems.append(
                f"{rel}：缺少（或条数不符于）机器可校验的声明\n"
                f"      必须逐字包含：{phrase}"
            )
    return problems


def main() -> int:
    if len(MUTATIONS) != SCAN_GATE_MUTATION_COUNT:
        print(f"❌ 脚本内部条数常量（{SCAN_GATE_MUTATION_COUNT}）与实际变异数（{len(MUTATIONS)}）不符")
        return 1

    print("▶ 校验「文档条数 ↔ 脚本条数」")
    doc_problems = check_docs()
    if doc_problems:
        print("❌ 文档里的条数声明与脚本不一致：")
        for p in doc_problems:
            print("   · " + p)
        print("   ⇒ 文档里的条数是**手写副本** ⇒ 必须与脚本一致（否则会腐烂）。")
        return 1
    print("✅ 文档条数契约一致：" + " ｜ ".join(f"{rel}: {phrase}" for rel, phrase in DOC_PHRASES))
    print()

    print("▶ 准备仓库副本（临时目录，工作区零改动）")
    workdir = Path(tempfile.mkdtemp(prefix="cm3-scan-gate-mut-"))
    repo = workdir / "repo"
    shutil.copytree(REPO, repo, ignore=shutil.ignore_patterns("target", ".git"))
    target_dir = workdir / "target"
    print(f"  副本：{repo}")

    failures: list[str] = []
    try:
        base_snap = snapshot(repo)

        print("▶ baseline ①：clippy 必须绿")
        rc, out = run_clippy(repo, target_dir)
        if rc != 0:
            print(f"  ❌ baseline clippy rc={rc}")
            print(out[-3000:])
            print("⇒ baseline 不绿 ⇒ 套件无法开始（先修 baseline）")
            return 1
        if "Finished" not in out and "Checking" not in out:
            print("  ❌ baseline 输出里既没有 `Checking` 也没有 `Finished` ⇒ 不是真的跑过 clippy")
            print(out[-2000:])
            return 1
        print("  ✅ baseline clippy 绿")

        print("▶ baseline ②：门函数自检必须「以非 0 退出 + 含判定消息」")
        rc, out = run_self_check(repo, target_dir)
        if rc == 0 or VERDICT_MARKER not in out:
            failures.append(
                f"baseline 自检不对：期望「非 0 退出且输出含 `{VERDICT_MARKER}`」，"
                f"实际 rc={rc}、输出含该串 = {VERDICT_MARKER in out}"
            )
            print(f"  ❌ baseline 自检 rc={rc}")
            print(out[-2500:])
        else:
            print(f"  ✅ baseline 自检符合预期（rc={rc}，输出含判定消息）")

        for mut in MUTATIONS:
            print()
            print(f"▶ {mut.mid}：{mut.desc}")
            restore(repo, base_snap)
            mut.apply(mut, repo)
            if mut.checker == "clippy":
                rc, out = run_clippy(repo, target_dir)
            else:
                rc, out = run_self_check(repo, target_dir)
            problem = mut.expect(rc, out)
            if problem is None:
                print(f"  ✅ {mut.mid} 符合预期（rc={rc}）")
            else:
                failures.append(f"{mut.mid}：{problem}")
                print(f"  ❌ {mut.mid} 不符合预期：{problem}")
                print(out[-2500:])

        print()
        restore(repo, base_snap)
        rc, out = run_clippy(repo, target_dir)
        if rc != 0:
            failures.append("复原后 baseline 竟不是绿的 ⇒ 复原逻辑有问题")
            print(f"❌ 复原后 clippy rc={rc}")
            print(out[-2000:])
        else:
            print("✅ 复原后 baseline 仍绿（副本确实被还原了）")

        print()
        if failures:
            print(f"❌ {len(failures)} 项断言不符合预期 ⇒ 守卫可能失效了：")
            for f in failures:
                print("   · " + f)
            return 1
        print(f"✅ {len(MUTATIONS)}/{len(MUTATIONS)} 条变异全部符合预期（守卫有牙齿）")
        print("   （每份文档必须逐字写自己的那一份：" + " ｜ ".join(f"{rel}" for rel, _ in DOC_PHRASES) + "）")
        return 0
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
