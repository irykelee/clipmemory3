#!/usr/bin/env python3
"""architecture-mutation-suite —— 架构守卫的**变异验证**套件。

用途
----
证明 ``core/tests/architecture.rs`` 那台守卫**真的有牙齿**，而不是「一直绿」。

⚠️ **为什么必须有这个套件**（2026-11-16 第八轮独立核验 F1，Medium）：
   此前「架构守卫 43/43 变异通过」这个结论**只存在于提交说明里**，
   仓库里**没有任何可复跑的产物** ⇒ 审阅者无法复核 ⇒ 结论退化成「相信我」。
   ⇒ 现在把它变成**入库的脚本** ⇒ 任何人都能复跑。

⚠️ **为什么不能只跑 baseline**：
   一台守卫可以因为「扫错了目录」「扫描器坏了」「集合算空了」而**恒绿**，
   而 baseline 全绿、``cargo test`` 全绿、``cargo clippy`` 全绿**都发现不了**
   （2026-11-16 第六轮核验就抓到过 ``repo_root()`` 多退一层 ⇒ 整台守卫是空的）。
   ⇒ 必须有「**故意注入违规 ⇒ 必须报红**」的对照。

三类变异
--------
==========  ===============================================================
类别        判据
==========  ===============================================================
``rule``    注入**违规**（平台层重定义 core 类型 / 平台层不用 core / …）
            ⇒ 守卫**必须报红**，且报红原因必须是**预期的那一条**
            （只断言「变红」太弱：别的检查变红也会被算成通过）。
``neg``     注入**不该算违规**的东西（注释里的假定义 / 导入 / 私有类型）
            ⇒ 守卫必须**保持绿**（误报 ⇒ 守卫永远红 ⇒ 等于失效）。
``weaken``  **改坏守卫自己**（路径算错 / 扫描器返回空）
            ⇒ 再注入一条已知违规 ⇒ 守卫**必须抓不到**
            ⇒ 证明「这个改坏确实让守卫**失去对具体违规的判别力**」⇒ 套件因此能抓住它。
            ⚠️ **注意形态**：今天的守卫还有**自检**（集合为空 / 推导链失灵 ⇒ 自己报红）
            ⇒ 所以改坏后通常是「**先报红（自检）**」而不是「恒绿」；
            第六轮那次「恒绿」是**旧版守卫**的形态。
            ⇒ 判据只看「**有没有报出那条具体违规**」，与「报没报红」无关，
            且只用**探针文件名**做标记 ⇒ 与消息措辞无关（第九轮核验 Low-1）。
==========  ===============================================================

用法
----
    python3 Scripts/architecture-mutation-suite.py

退出码：0 = 全部符合预期；1 = 有变异不符合预期（守卫可能失效了）；2 = 环境不满足

⚠️ **全程零污染**：只动 ``tempfile`` 里的仓库副本 ⇒ **工作区零改动**；
   编译产物只落在临时目录 ⇒ 不污染仓库的 ``target/``。
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

#: 平台层清单（与 `core/tests/architecture.rs` 一致）。
PLATFORMS = ("common", "macos", "windows", "linux")

#: 「已知违规」—— 平台层重定义 core 的 `Capture` 类型。
#:   用它做 ``weaken`` 类变异的**探针**：守卫若失效，就抓不到它。
#:
#: ⚠️ **判据不能依赖任何措辞**（第九轮核验 Low-1）：
#:   原先的判据是「输出里同时出现类型名 **和** 副词『定义了』」
#:   ⇒ 守卫的**消息措辞**一改（例如「重复了 core 类型」），判据就**静默失效**
#:   ⇒ weaken 类（专门用来发现「守卫失效」）会退化成**橡皮章**。
#:   ⇒ 现在改用**唯一文件名**做标记：探针写进一个**专用文件**，
#:   守卫的违规消息里必然带这个文件名 ⇒ 与措辞**完全无关**。
KNOWN_VIOLATION = "/// 故意重定义 core 的类型（探针）。\npub struct Capture { pub x: u8 }\n"
KNOWN_VIOLATION_TARGET = "platform/linux/src/zz_known_violation_probe.rs"
KNOWN_VIOLATION_REASON = "Capture"

#: 判据用的**唯一标记**：探针文件名（守卫的违规消息里必然出现它）。
KNOWN_VIOLATION_MARKER = "zz_known_violation_probe.rs"


class Mutation:
    """一条变异。"""

    def __init__(self, mid, kind, desc, apply, expect_reason=None):
        self.mid = mid
        self.kind = kind  # rule / neg / weaken
        self.desc = desc
        self.apply = apply  # (repo: Path) -> None
        self.expect_reason = expect_reason


def _append_to(repo: Path, rel: str, text: str) -> None:
    path = repo / rel
    with path.open("a", encoding="utf-8") as fh:
        fh.write(text)


def _replace_in(repo: Path, rel: str, old: str, new: str) -> None:
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise AssertionError(f"变异前提不成立：{rel} 里找不到 {old!r}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


# ── 变异清单 ────────────────────────────────────────────────────────────────

def _m_platform_no_use_core(repo: Path) -> None:
    _replace_in(
        repo,
        "platform/windows/src/lib.rs",
        "use core::ProbeReport;",
        "// use core::ProbeReport;",
    )


def _m_platform_use_other_crate(repo: Path) -> None:
    _replace_in(
        repo,
        "platform/windows/src/lib.rs",
        "use core::ProbeReport;",
        "use platform_common::ProbeReport;",
    )


def _m_platform_redefine_struct(repo: Path) -> None:
    _append_to(repo, "platform/linux/src/lib.rs", KNOWN_VIOLATION)


def _m_platform_redefine_enum(repo: Path) -> None:
    _append_to(
        repo,
        "platform/linux/src/lib.rs",
        "\n/// 故意重定义 core 的类型（探针）。\npub enum ContentKind { A }\n",
    )


def _m_platform_redefine_alias(repo: Path) -> None:
    _append_to(
        repo,
        "platform/linux/src/lib.rs",
        "\n/// 故意重定义 core 的类型（探针）。\npub type PortError = u32;\n",
    )


def _m_platform_submodule_redefine(repo: Path) -> None:
    """平台层**新增子模块目录**里重定义 ⇒ 验证递归覆盖（第五轮核验的真绕过）。"""
    inner = repo / "platform" / "macos" / "src" / "inner"
    inner.mkdir(parents=True, exist_ok=True)
    (inner / "mod.rs").write_text("pub struct ContentKind { pub x: u8 }\n", encoding="utf-8")
    _append_to(repo, "platform/macos/src/lib.rs", "\nmod inner;\n")


def _m_core_item_not_public(repo: Path) -> None:
    """core 的公开条目被改成 ``pub(crate)`` ⇒ 推导集合漏它 ⇒ 交叉验证必须报红。"""
    _replace_in(
        repo,
        "core/src/lib.rs",
        "pub trait ClipboardPort {",
        "pub(crate) trait ClipboardPort {",
    )


def _m_core_new_type_auto_protected(repo: Path) -> None:
    """core **新增**一个公开类型 ⇒ 平台层定义同名类型 ⇒ 必须报红。

    ⚠️ 这是「集合从源码推导」这条改动的**核心证据**：
       若 core 的受保护集合是**手抄名单**，新类型就不在名单里 ⇒ 平台层同名定义**不会被抓**。
       ⇒ 本条变异直接证明「自动受保护」是真的。
    """
    _append_to(
        repo,
        "core/src/lib.rs",
        "\n/// 新增的 core 公开类型（探针）。\npub struct ZzzAutoProtected { pub x: u8 }\n",
    )
    _append_to(
        repo,
        "platform/linux/src/lib.rs",
        "\n/// 平台层定义了同名类型（探针）⇒ 必须被抓。\npub struct ZzzAutoProtected { pub x: u8 }\n",
    )


def _m_repo_root_one_level_too_far(repo: Path) -> None:
    """``repo_root()`` 多退一级 ⇒ 守卫扫到仓库外面 ⇒ 整台守卫变空。"""
    _replace_in(
        repo,
        "core/tests/architecture.rs",
        '.parent()\n        .expect("core/ 必须在 workspace 根下")',
        '.parent()\n        .and_then(|p| p.parent())\n        .expect("core/ 必须在 workspace 根下")',
    )


def _m_scanner_returns_empty(repo: Path) -> None:
    """扫描器永远返回空集合 ⇒ 守卫必须拒绝给结论。"""
    _replace_in(
        repo,
        "core/tests/architecture.rs",
        "fn find_type_definitions(masked: &str) -> Vec<TypeDef> {",
        "fn find_type_definitions(masked: &str) -> Vec<TypeDef> {\n    if true {\n        return Vec::new();\n    }",
    )


def _n_fake_def_in_core_comment(repo: Path) -> None:
    """core 源码的**注释**里出现假定义 ⇒ 遮蔽有效 ⇒ 必须保持绿。"""
    _append_to(
        repo,
        "core/src/lib.rs",
        "\n// pub struct Capture { pub x: u8 }  ← 注释里的假定义，不算\n",
    )


def _n_fake_def_in_core_string(repo: Path) -> None:
    """core 源码的**字符串**里出现假定义 ⇒ 遮蔽有效 ⇒ 必须保持绿。"""
    _append_to(
        repo,
        "core/src/lib.rs",
        '\npub const _FAKE_DEF_TEXT: &str = "pub struct Capture { pub x: u8 }";\n',
    )


def _n_import_is_not_definition(repo: Path) -> None:
    """平台层的 ``use`` 是**导入**不是定义 ⇒ 必须保持绿。"""
    _append_to(
        repo,
        "platform/linux/src/lib.rs",
        "\nuse core::Capture as _ImportedOnly;\n",
    )


def _n_private_type_in_platform(repo: Path) -> None:
    """平台层的**私有**同名类型（``pub(crate)``）⇒ 不占用公开导出面 ⇒ 必须保持绿。

    ⚠️ 注意：守卫查的是「**任何**定义」都算违反（不只是公开的），
       因为平台层一旦定义了同名类型，导入的 core 类型就会被遮蔽 ⇒ 编译期冲突。
       ⇒ 所以这一条**必须报红**，它属于 ``rule`` 类而非 ``neg`` 类。
    """
    _append_to(
        repo,
        "platform/linux/src/lib.rs",
        "\npub(crate) struct ImageFingerprint { pub x: u8 }\n",
    )


MUTATIONS: list[Mutation] = [
    Mutation("M1", "rule", "平台层不再 `use core::` ⇒ 守卫必须报红",
             _m_platform_no_use_core, "use core::"),
    Mutation("M2", "rule", "平台层改成 `use platform_common::` ⇒ 守卫必须报红",
             _m_platform_use_other_crate, "use core::"),
    Mutation("M3", "rule", "平台层重定义 core 类型（struct）⇒ 守卫必须报红",
             _m_platform_redefine_struct, KNOWN_VIOLATION_REASON),
    Mutation("M4", "rule", "平台层重定义 core 类型（enum）⇒ 守卫必须报红",
             _m_platform_redefine_enum, "ContentKind"),
    Mutation("M5", "rule", "平台层重定义 core 类型（type 别名）⇒ 守卫必须报红",
             _m_platform_redefine_alias, "PortError"),
    Mutation("M6", "rule", "平台层**子模块目录**里重定义 ⇒ 递归覆盖必须报红",
             _m_platform_submodule_redefine, "ContentKind"),
    Mutation("M7", "rule", "core 的公开条目被改成 pub(crate) ⇒ 交叉验证必须报红",
             _m_core_item_not_public, "推导集合里找不到"),
    Mutation("M8", "rule", "core 新增公开类型 ⇒ 平台层同名定义必须被抓（自动受保护）",
             _m_core_new_type_auto_protected, "ZzzAutoProtected"),
    Mutation("M9", "rule", "平台层定义同名**私有**类型 ⇒ 守卫必须报红",
             _n_private_type_in_platform, "ImageFingerprint"),
    Mutation("N1", "neg", "core 源码注释里的假定义 ⇒ 必须保持绿",
             _n_fake_def_in_core_comment),
    Mutation("N2", "neg", "core 源码字符串里的假定义 ⇒ 必须保持绿",
             _n_fake_def_in_core_string),
    Mutation("N3", "neg", "平台层的 `use` 是导入不是定义 ⇒ 必须保持绿",
             _n_import_is_not_definition),
    Mutation(
        "W1",
        "weaken",
        "`repo_root()` 多退一级 ⇒ 守卫扫空 ⇒ 必须抓不到已知违规"
        "（当前形态：守卫的**自检**先报红『推导链失灵』，而不是恒绿）",
        _m_repo_root_one_level_too_far,
    ),
    Mutation(
        "W2",
        "weaken",
        "扫描器返回空集合 ⇒ 守卫失去判别力 ⇒ 必须抓不到已知违规"
        "（当前形态：守卫的**自检**先报红『集合为空』，而不是恒绿）",
        _m_scanner_returns_empty,
    ),
]


# ── 执行 ────────────────────────────────────────────────────────────────────

#: 文档里必须出现的「条数声明」契约。
#:
#: ⚠️ **为什么要有这一层**（本仓铁律：手写数字当契约必然腐烂）：
#:   「条数」这个数字**真值在本脚本里** ⇒ 文档只是它的**可读副本**
#:   ⇒ 副本会腐烂（有人加了新变异却忘了改文档）⇒
#:   ⇒ 所以同一轮就写出机器同步检查：文档里出现这个键时，**条数必须与脚本一致**。
#:
#: ⚠️ **逐文件逐字**（不是一个全局短语）—— 各处措辞不同
#:   （CI 用「（N 条变异必须逐条符合预期）」、设计文档用「N/N 条变异全部符合预期」；
#:     N 由清单长度算 ⇒ 这里**不手写**数字）
#:   ⇒ 统一措辞会破坏各文件自己的可读性。
#:
#: ⚠️ **覆盖面是「治本」的关键**（2026-11-18 第十七轮核验 Low 1 实测）：
#:   原先只校验三处 ⇒ **CI workflow 的步骤名**与**设计文档 §6** 两份副本
#:   **不受保护**（实测把 CI 步骤名改成 13 条，守卫依然 `check_docs(): []` ⇒ 全绿）。
#:   ⇒ 那两份正是第十六轮 M-2 报过的「直接腐烂成别的条数」的那两处
#:   ⇒ 现在**五份副本全部**被守住。
DOC_PHRASES: list[tuple[str, str]] = [
    ("README.md", f"架构守卫变异套件：**{len(MUTATIONS)} 条变异**"),
    ("AGENTS.md", f"架构守卫变异套件：**{len(MUTATIONS)} 条变异**"),
    ("docs/design/stage0-support-matrix.md",
     f"架构守卫变异套件：**{len(MUTATIONS)} 条变异**"),
    (".github/workflows/stage0.yml",
     f"架构守卫的变异验证（{len(MUTATIONS)} 条变异必须逐条符合预期）"),
    ("docs/design/stage1-core-minimal-chain.md",
     f"{len(MUTATIONS)}/{len(MUTATIONS)} 条变异全部符合预期"),
]


def check_docs() -> list[str]:
    """校验「文档里写的条数」与「脚本自己的条数」一致 ⇒ 返回问题列表。"""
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


def run_guard(repo: Path, target_dir: Path) -> tuple[int, str]:
    """跑架构守卫测试 ⇒ 返回 (退出码, 合并输出)。"""
    env = dict(os.environ)
    env["CARGO_TARGET_DIR"] = str(target_dir)
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run(
        ["cargo", "test", "-p", "core", "--test", "architecture", "--locked"],
        cwd=repo,
        capture_output=True,
        text=True,
        env=env,
        timeout=900,
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def compile_error_only(out: str) -> bool:
    """输出里只有**编译错误**、没有测试结果 ⇒ 不算「守卫报红」。"""
    if "test result:" in out:
        return False
    # cargo 的收尾行 `error: test failed, to rerun pass ...` **不是**编译错误
    out = re.sub(r"^error: test failed.*$", "", out, flags=re.M)
    return bool(re.search(r"^error(\[|:)", out, re.M))


def snapshot(repo: Path) -> tuple[dict[str, bytes], set[str]]:
    """把副本里所有文件的内容 + 目录清单拍一张快照（用于逐条复原）。"""
    files: dict[str, bytes] = {}
    dirs: set[str] = set()
    for path in repo.rglob("*"):
        if ".git" in path.parts or "target" in path.parts:
            continue
        rel = str(path.relative_to(repo))
        if path.is_dir():
            dirs.add(rel)
        elif path.is_file():
            files[rel] = path.read_bytes()
    return files, dirs


def restore(repo: Path, snap: tuple[dict[str, bytes], set[str]]) -> None:
    """把副本复原成基线。

    ⚠️ **为什么逐文件写回而不是整目录重拷**：
       整目录重拷会保留原 mtime（``copy2``）⇒ cargo 的指纹按 mtime 判定
       ⇒ 「文件内容变了但 mtime 没变」⇒ cargo **不重编** ⇒ 跑的是**上一次的二进制**
       ⇒ 结论全错（这个坑真的踩过一次：共享 target dir + 保留 mtime ⇒ 整套变异「全绿」）。
       ⇒ 这里写回时 mtime 变成「现在」⇒ cargo 一定重编 ⇒ 结论可信。

    ⚠️ **必须同时删掉「多出来的文件」与「多出来的目录」**：某条变异新建了文件
       （例：平台层的子模块目录）⇒ 只写回旧文件的话，那个新文件会**留在副本里**
       ⇒ 后续每条变异都在**被污染的副本**上跑 ⇒ 后面全是假红
       （这个坑也真踩过：M6 建的子模块让 N1/N2/N3 三条全部假红）。
    """
    files, dirs = snap
    for path in sorted(repo.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if ".git" in path.parts or "target" in path.parts:
            continue
        rel = str(path.relative_to(repo))
        if path.is_file() and rel not in files:
            path.unlink()
        elif path.is_dir() and rel not in dirs:
            try:
                path.rmdir()  # 只删**空**目录；非空说明它来自基线，不能动
            except OSError:
                pass
    for rel, data in files.items():
        path = repo / rel
        if not path.exists() or path.read_bytes() != data:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)


def main() -> int:
    print("▶ 准备仓库副本（临时目录，工作区零改动）")
    workdir = Path(tempfile.mkdtemp(prefix="cm3-arch-mut-"))
    repo = workdir / "repo"
    shutil.copytree(REPO, repo, ignore=shutil.ignore_patterns("target", ".git"))
    target_dir = workdir / "target"
    print(f"  副本：{repo}")

    failures: list[str] = []
    try:
        # ── 先校验「文档条数 ↔ 脚本条数」⇒ 文档里的数字不是第二个真值 ──
        doc_problems = check_docs()
        if doc_problems:
            print("❌ 文档里的条数声明与脚本不一致：")
            for p in doc_problems:
                print("   · " + p)
            print("   ⇒ 文档里的条数是**手写副本** ⇒ 必须与脚本一致（否则会腐烂）。")
            return 1
        print(f"✅ 文档条数契约一致：{len(DOC_PHRASES)} 份副本，逐字如下：")
        for rel, phrase in DOC_PHRASES:
            print(f"   · {rel}：{phrase}")
        print()

        base_snap = snapshot(repo)
        print("▶ baseline（必须绿）")
        rc, out = run_guard(repo, target_dir)
        if rc != 0:
            failures.append(f"baseline 就不是绿的（rc={rc}）⇒ 套件无法开始")
            print(f"  ❌ baseline rc={rc}")
            print(out[-3000:])
            return 1
        if compile_error_only(out):
            failures.append("baseline 是编译错误，不是测试结果 ⇒ 套件无法开始")
            print("  ❌ baseline 疑似编译错误")
            print(out[-3000:])
            return 1
        print("  ✅ baseline 绿")

        print("▶ 逐条变异")
        for mut in MUTATIONS:
            if mut.kind == "weaken":
                rc, out = _run_weaken(repo, target_dir, mut)
            else:
                mut.apply(repo)
                rc, out = run_guard(repo, target_dir)
            ok, note = _judge(mut, rc, out)
            print(f"  {'✅' if ok else '❌'} {mut.mid} [{mut.kind}] {mut.desc}{note}")
            if not ok:
                failures.append(f"{mut.mid}: {mut.desc} ⇒ {note}")
            # 复原副本 ⇒ 每条变异都从干净基线出发
            restore(repo, base_snap)

        print()
        total = len(MUTATIONS)
        if failures:
            print(f"❌ {len(failures)}/{total} 条变异不符合预期 ⇒ 守卫可能失效：")
            for f in failures:
                print(f"   · {f}")
            return 1
        print(f"✅ {total}/{total} 条变异全部符合预期（守卫有牙齿）")
        print(f"   （{len(DOC_PHRASES)} 份文档副本必须逐字写出同一个条数）")
        return 0
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def _run_weaken(repo: Path, target_dir: Path, mut: Mutation) -> tuple[int, str]:
    """``weaken`` 类变异：改坏守卫 ⇒ 再注入已知违规 ⇒ 守卫**必须抓不到**。

    ⇒ 抓不到 = 证明这个改坏确实会让守卫失效 = 套件成功识别了它。
    """
    mut.apply(repo)
    probe = repo / KNOWN_VIOLATION_TARGET
    probe.parent.mkdir(parents=True, exist_ok=True)
    probe.write_text(KNOWN_VIOLATION, encoding="utf-8")
    rc, out = run_guard(repo, target_dir)
    return rc, out


def _judge(mut: Mutation, rc: int, out: str) -> tuple[bool, str]:
    if mut.kind == "neg":
        if rc == 0:
            return True, ""
        if compile_error_only(out):
            return False, "（只是编译错误，不是守卫报红）"
        return False, f"本该保持绿，却 rc={rc}"
    if mut.kind == "rule":
        if rc == 0:
            return False, "本该报红，却 rc=0 ⇒ 漏判"
        if compile_error_only(out):
            return False, "（只是编译错误，不是守卫报红）"
        if mut.expect_reason and mut.expect_reason not in out:
            return False, f"报红了，但原因不是预期的「{mut.expect_reason}」"
        return True, ""
    if mut.kind == "weaken":
        # 期望：守卫**抓不到**已知违规（说明这个改坏确实让守卫失去判别力 ⇒ 被套件识别）
        # ⚠️ **只看探针文件的文件名**（唯一标记）⇒ 与消息措辞**完全无关**（第九轮核验 Low-1）。
        if KNOWN_VIOLATION_MARKER in out:
            return False, "改坏之后守卫**仍然**抓得到已知违规 ⇒ 这条变异判据不成立"
        return True, ""
    return False, "未知类别"


if __name__ == "__main__":
    sys.exit(main())
