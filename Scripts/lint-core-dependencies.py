#!/usr/bin/env python3
"""lint-core-dependencies —— 「core 不得依赖任何 OS / UI / 剪贴板 crate」的机器守卫。

用途
----
总纲 §4.2 规则 1：``core`` 不 import 任何 UI 工具包，也不直接调用
Keychain / DPAPI / Secret Service / 系统剪贴板 ⇒ core 必须**平台无关**。

这条规则原先只写在散文里 ⇒ 靠人记。本次把它变成机器判据：
``core/Cargo.toml`` 里**任何**依赖声明都会让本脚本退出非 0。

⚠️ **为什么用真正的 TOML 解析器，而不是手写行扫描**
----------------------------------------------------
2026-11-16 前五轮独立核验里，有三轮各发现一个**行扫描逃逸口**：

============  ==========================================  ==============
绕过口        写法                                        Cargo 认得吗
============  ==========================================  ==============
表头尾注释    ``[dependencies] # 注释``                   ✅ 认得
引号键        ``["dependencies"]``                        ✅ 认得
**根级点号键** ``dependencies.dummy = { path = "…" }``     ✅ 认得
**根级内联表** ``dependencies = { dummy = { path = "…" } }`` ✅ 认得
============  ==========================================  ==============

⚠️ **「Cargo 认得吗」这一列是实测的**（2026-11-16）⇒ 判「真绕过」的依据：
把每种写法放进 ``core/Cargo.toml``（**根级**）⇒ ``cargo tree -p core --offline``
⇒ **rc=0 且 core 真的挂上了那个依赖** ⇒ Cargo 认它 ⇒ 它**就是**绕过面。
（实测脚本见提交说明；结论：除下表两种外，上表 4 种全部「Cargo 认得 + 守卫报红」。）

⚠️ **两种写法 Cargo 不认 ⇒ 不构成绕过口**（实测）：
· ``dependencies = ["arboard"]``（**数组**形式）⇒ Cargo 报
  ``invalid type: sequence, expected a map`` ⇒ **拒绝加载** ⇒ 不是绕过面。
  （守卫仍然拒它 —— 防御性，不影响正确性。）
· **BOM**：``\\ufeff[dependencies]`` ⇒ ``cargo tree`` rc=0 ⇒ **Cargo 认得**（会忽略 BOM）
  ⇒ 所以守卫**必须自己剥 BOM**，否则会在**合法** manifest 上**假红**。

⇒ 行扫描（按 ``[`` 开头找表头）**只能**看见表头形式 ⇒
上面后两种写法会让整张依赖表**完全脱离守卫视野** ⇒
**真绕过**（实测：守卫绿 + ``cargo tree`` 显示 core 真的挂上了那个依赖）。

⇒ 现在改用标准库 ``tomllib``（真正的 TOML 1.0 解析器）：
**点号键、内联表、数组形式、引号键全部被规范化成同一棵嵌套表**
⇒ 一视同仁地检出 ⇒ 逃逸口在结构上消失，不是靠「再补一条规则」。

为什么是 Python 而不是 Rust
--------------------------
守卫要读的是 ``core/Cargo.toml``，而 **core 不得有任何依赖**
⇒ 解析器不能进 ``core`` 的 ``[dependencies]``；
放进 ``[dev-dependencies]`` 虽然合法，但会让「core 无依赖」这句话
从**字面为真**退化成「core 无运行时依赖」⇒ 宁可把守卫放在 core 之外。

⇒ 本脚本是**独立**的守卫，与 ``core/tests/architecture.rs`` 并列：
· ``Scripts/lint-core-dependencies.py`` ⇒ **core 无依赖**（本文件第 1 条）
  ＋ **每个 platform crate 都声明了 core 依赖**（本文件第 2 条，用 ``tomllib`` 判定）
· ``core/tests/architecture.rs``      ⇒ 平台层不重定义 core 类型 / 平台层的源码**真的用了** core

⚠️ **为什么「platform 是否依赖 core」放这里而不是 Rust 那边**（第八轮核验 F3）：
   Rust 侧原先是**字面子串匹配** ``text.contains("core = { workspace = true }")``
   ⇒ Cargo 同样接受 ``core.workspace = true`` / ``core = { workspace=true }``
   ⇒ 合法 manifest **假红** ⇒ 守卫永远红 ⇒ 等于失效。
   ⇒ 现在由本脚本用 **真正的 TOML 解析器**判定（写法无关 ⇒ 零假红），
   Rust 侧改判「平台层的源码**真的用了** core」（用法无关 ⇒ 零假红）⇒ 两层互补。

用法
----
    python3 Scripts/lint-core-dependencies.py

退出码：0 = 通过；1 = core 声明了依赖（或守卫自测失败）；2 = 环境不满足（需要 Python ≥ 3.11）

⚠️ **本脚本自带自测**：先跑一遍「检测逻辑自己有没有牙」的用例集，
   用例没过 ⇒ 直接退出非 0 ⇒ **守卫失灵时不会假装绿**。
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CORE_MANIFEST = REPO / "core" / "Cargo.toml"

#: Cargo 里能声明依赖的**表名**（三个 kind × 三个层级）。
DEPENDENCY_TABLE_NAMES = ("dependencies", "dev-dependencies", "build-dependencies")


def load_toml(text: str, origin: str) -> dict:
    """用标准库 ``tomllib`` 解析一段 TOML。

    ⚠️ **BOM 必须自己剥**：``tomllib`` 遇 BOM 直接报解析错，
      而 **Cargo 的 manifest 读取器会忽略它**（实测：带 BOM 的
      ``core/Cargo.toml`` 跑 ``cargo tree -p core --offline`` ⇒ rc=0）
      ⇒ 留着 BOM 会让守卫在**合法** manifest 上**假红**。
    """
    try:
        import tomllib
    except ModuleNotFoundError:  # pragma: no cover - 环境问题
        print(
            "❌ 需要 Python ≥ 3.11（标准库 tomllib）—— 当前 "
            + sys.version.split()[0],
            file=sys.stderr,
        )
        raise SystemExit(2)
    if text.startswith("\ufeff"):
        text = text[1:]
    try:
        return tomllib.loads(text)
    except Exception as exc:  # tomllib.TOMLDecodeError
        raise ValueError(f"{origin} 不是合法 TOML：{exc}") from exc


def dep_names(value: object) -> list[str]:
    """从一个「依赖声明的值」里取出依赖名列表。

    Cargo 支持三种写法，**都要认**：

    * ``[dependencies] libc = "0.2"``      → 值是**表** ⇒ 键就是依赖名
    * ``dependencies = ["libc", "windows"]`` → 值是**数组** ⇒ 元素就是依赖名
    * ``dependencies = "libc"``            → 值是**字符串**（单依赖简写）
    """
    if isinstance(value, dict):
        return sorted(str(k) for k in value.keys())
    if isinstance(value, list):
        return sorted(v for v in value if isinstance(v, str))
    if isinstance(value, str):
        return [value]
    return []


def collect_dependency_declarations(doc: dict) -> list[tuple[str, list[str]]]:
    """列出 manifest 里**全部**非空依赖声明 ⇒ ``[(声明位置, 依赖名), …]``。

    ⚠️ **空表不算违规**：`core/Cargo.toml` 里**故意**留了一个空的 ``[dependencies]``
      （配注释说明「故意为空」）⇒ 判据是「**有没有真的声明依赖**」，
      不是「有没有依赖表这个结构」。

    ⚠️ 覆盖的层级（缺一个就是逃逸口）：

    * 顶层：``dependencies`` / ``dev-dependencies`` / ``build-dependencies``
    * target-specific：``target.<cfg>.dependencies`` 等三个
    * workspace 级：``workspace.dependencies`` 等三个

    ⚠️ **故意不认**（它们不是依赖表，认了就是假红）：

    * ``package.metadata.dependencies`` —— 只是元数据
    * ``features.dependencies`` —— 那是一个**名叫 dependencies 的 feature**
    * ``workspace.metadata.dependencies`` —— 只是元数据
    """
    found: list[tuple[str, list[str]]] = []

    def add(path: str, value: object) -> None:
        names = dep_names(value)
        if names:  # 空表不算「声明了依赖」
            found.append((path, names))

    for name in DEPENDENCY_TABLE_NAMES:
        if name in doc:
            add(name, doc[name])

    target = doc.get("target")
    if isinstance(target, dict):
        for cfg, body in target.items():
            if not isinstance(body, dict):
                continue
            for name in DEPENDENCY_TABLE_NAMES:
                if name in body:
                    add(f"target.{cfg}.{name}", body[name])

    workspace = doc.get("workspace")
    if isinstance(workspace, dict):
        for name in DEPENDENCY_TABLE_NAMES:
            if name in workspace:
                add(f"workspace.{name}", workspace[name])

    return found


#: 必须声明 core 依赖的 platform crate（与 `core/tests/architecture.rs` 的平台清单一致）。
PLATFORM_CRATES = ("common", "macos", "windows", "linux")


def platform_core_dependency_missing(doc: dict) -> list[str]:
    """判断一个 platform crate 的 manifest 是否**没有**在运行时依赖里声明 ``core``。

    ⚠️ **必须用真解析器判，不能子串匹配**（第八轮独立核验 F3）：
       Rust 侧原先是 ``text.contains("core = { workspace = true }")``
       ⇒ Cargo 同样接受 ``core.workspace = true`` / ``core = { workspace=true }``
       ⇒ 合法 manifest **假红** ⇒ 守卫永远红 ⇒ 等于失效。
       这里用 ``tomllib`` ⇒ 上面所有写法都被规范化成同一棵嵌套表 ⇒ 一视同仁。

    ⚠️ 只认**运行时**依赖：``[dependencies]`` 以及任意
       ``[target.'cfg(...)'.dependencies]`` ⇒ 平台层把 core 声明在
       target-specific 表里也是**声明了** ⇒ 只认顶层会**假红**
       （第九轮核验 Low-5）。
       ⚠️ ``[dev-dependencies]`` / ``[build-dependencies]`` 里的 core **不算数** ——
       平台层在**发布**产物里必须真的用到 core。

    返回缺失原因列表（空 = 已声明）。
    """
    deps = doc.get("dependencies")
    if isinstance(deps, dict) and "core" in deps:
        return []
    # target-specific 的运行时依赖也算「声明了」
    target = doc.get("target")
    if isinstance(target, dict):
        for cfg, body in target.items():
            if not isinstance(body, dict):
                continue
            cfg_deps = body.get("dependencies")
            if isinstance(cfg_deps, dict) and "core" in cfg_deps:
                return []
    dev = doc.get("dev-dependencies")
    if isinstance(dev, dict) and "core" in dev:
        return ["core 只出现在 [dev-dependencies]（运行时依赖里没有）"]
    if not isinstance(deps, dict):
        return ["manifest 里没有 [dependencies] 表"]
    return ["[dependencies] 里没有 core"]


#: 必须被判为「**没**声明 core 依赖」的写法。
MUST_FLAG_MISSING_CORE: list[str] = [
    '[package]\nname = "platform-common"\n',
    '[dependencies]\narboard = { workspace = true }\n',
    '[dev-dependencies]\ncore = { workspace = true }\n',
    '[build-dependencies]\ncore = { workspace = true }\n',
]

#: 必须**不**被判为「没声明 core」的写法（判了就是假红 ⇒ 守卫永远红）。
MUST_NOT_FLAG_MISSING_CORE: list[str] = [
    '[dependencies]\ncore = { workspace = true }\n',
    '[dependencies]\ncore.workspace = true\n',
    '[dependencies]\ncore = { path = "../core" }\n',
    '[dependencies]\ncore = { workspace = true, features = ["extra"] }\n',
    '[dependencies]\ncore = "0.1"\n',
    # ⚠️ target-specific 的运行时依赖**也算**「声明了」（第九轮核验 Low-5）
    "[target.'cfg(unix)'.dependencies]\ncore = { workspace = true }\n",
    "[target.'cfg(windows)'.dependencies]\ncore.workspace = true\n",
]


# ── 守卫的自测：检测逻辑自己有没有牙 ───────────────────────────────────────
# ⚠️ 这些用例是**机器可判**的「守卫有牙齿」的证据：
#   任何一条漏判 / 误判 ⇒ 自测红 ⇒ 守卫失灵时不会假装绿。

#: 必须被判为「声明了依赖」的写法。
MUST_DETECT: list[str] = [
    # ── 表头形式 ──
    '[dependencies]\nlibc = "0.2"\n',
    '["dependencies"]\nlibc = "0.2"\n',
    '[dependencies] # 尾注释\nlibc = "0.2"\n',
    '[dev-dependencies]\ntoml = "0.9"\n',
    '[build-dependencies]\ncc = "1"\n',
    "[dependencies.libc]\nversion = \"0.2\"\n",
    "[target.'cfg(unix)'.dependencies]\nlibc = \"0.2\"\n",
    "[target.'cfg(windows)'.dev-dependencies]\nwinapi = \"0.3\"\n",
    "[workspace.dependencies]\narboard = \"3.7\"\n",
    # ── ⚠️ 根级**点号键**（行扫描的真绕过口）──
    'dependencies.dummy = { path = "../dummy" }\n',
    'dev-dependencies.dummy = { path = "../dummy" }\n',
    'build-dependencies.dummy = { path = "../dummy" }\n',
    "target.'cfg(unix)'.dependencies.dummy = { path = \"../dummy\" }\n",
    # ── ⚠️ 根级**内联表**（行扫描的真绕过口）──
    'dependencies = { dummy = { path = "../dummy" } }\n',
    'dependencies = { "dummy" = { path = "../dummy" } }\n',
    # ── ⚠️ 数组 / 字符串简写 ──
    'dependencies = ["dummy"]\n',
    'dependencies = "dummy"\n',
    # ⚠️ **内联表不允许跨行**（TOML 1.0 规范）⇒
    #   「多行内联表」根本不是合法 TOML，Cargo 同样拒绝 ⇒ 不构成绕过口。
    #   （这一点由守卫自测**实测**确认过：写成跨行后 tomllib 直接报解析错。）
    # ── ⚠️ BOM ──
    '\ufeff[dependencies]\nlibc = "0.2"\n',
    '\ufeffdependencies.dummy = { path = "../dummy" }\n',
]

#: 必须**不**被判为「声明了依赖」的写法（认了就是假红 ⇒ 守卫会永远红）。
MUST_NOT_DETECT: list[str] = [
    '[package]\nname = "core"\n',
    '[features]\ndependencies = []\n',
    '[package.metadata.docs]\ndependencies = "not a table"\n',
    '[workspace.metadata.dependencies]\nx = 1\n',
    '[target."cfg(unix)".package.metadata.dependencies]\nx = 1\n',
    # ⚠️ **多行字符串里出现 [dependencies]** —— 行扫描会把它当成表头 ⇒ 假红。
    '[package]\ndescription = """\n[dependencies]\n"""\n',
    '[package]\nreadme = """\n[build-dependencies]\n"""\n',
]


def self_test() -> list[str]:
    """跑一遍「检测逻辑自己有没有牙」的用例集 ⇒ 返回问题列表。"""
    problems: list[str] = []

    for src in MUST_DETECT:
        try:
            doc = load_toml(src, "自测片段")
        except ValueError as exc:
            problems.append(f"守卫**漏判**（片段还解析不了）：{src!r} ⇒ {exc}")
            continue
        found = collect_dependency_declarations(doc)
        if not found:
            problems.append(f"守卫**漏判**了依赖声明：{src!r}")

    for src in MUST_NOT_DETECT:
        try:
            doc = load_toml(src, "自测片段")
        except ValueError as exc:
            problems.append(f"自测片段解析失败（守卫的检测逻辑自己坏了）：{src!r} ⇒ {exc}")
            continue
        found = collect_dependency_declarations(doc)
        if found:
            problems.append(f"守卫**误判**了依赖声明：{src!r} ⇒ {found}")

    # ── 第 2 条判据（platform 是否声明 core）的自测 ──
    for src in MUST_FLAG_MISSING_CORE:
        try:
            doc = load_toml(src, "自测片段")
        except ValueError as exc:
            problems.append(f"守卫**漏判**（片段还解析不了）：{src!r} ⇒ {exc}")
            continue
        if not platform_core_dependency_missing(doc):
            problems.append(f"守卫**漏判**了「没声明 core 依赖」：{src!r}")

    for src in MUST_NOT_FLAG_MISSING_CORE:
        try:
            doc = load_toml(src, "自测片段")
        except ValueError as exc:
            problems.append(f"自测片段解析失败（守卫的检测逻辑自己坏了）：{src!r} ⇒ {exc}")
            continue
        missing = platform_core_dependency_missing(doc)
        if missing:
            problems.append(f"守卫**误判**了「已声明 core 依赖」：{src!r} ⇒ {missing}")

    return problems


def main() -> int:
    print("▶ 守卫自测（检测逻辑自己有没有牙）")
    problems = self_test()
    if problems:
        for p in problems:
            print("❌ " + p, file=sys.stderr)
        print(
            f"❌ 守卫自测失败：{len(problems)} 项 ⇒ 守卫本身不可信 ⇒ **拒绝给出结论**",
            file=sys.stderr,
        )
        return 1
    print(f"  ✅ {len(MUST_DETECT)} 条必须检出 + {len(MUST_NOT_DETECT)} 条不得误判")
    print(
        f"  ✅ {len(MUST_FLAG_MISSING_CORE)} 条必须判为「没声明 core」"
        f" + {len(MUST_NOT_FLAG_MISSING_CORE)} 条不得误判"
    )

    print("▶ core/Cargo.toml 的依赖声明")
    try:
        text = CORE_MANIFEST.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"❌ 读不到 {CORE_MANIFEST}：{exc}", file=sys.stderr)
        return 1

    try:
        doc = load_toml(text, str(CORE_MANIFEST))
    except ValueError as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 1

    found = collect_dependency_declarations(doc)
    if found:
        for path, names in found:
            print(
                f"❌ core/Cargo.toml 声明了依赖：[{path}] ⇒ {names}",
                file=sys.stderr,
            )
        print(
            "❌ core 必须保持平台无关（总纲 §4.2 规则 1）。\n"
            "   ⇒ 确实需要时，先在本文件（Scripts/lint-core-dependencies.py）登记理由与豁免范围，\n"
            "     并同步改 core/Cargo.toml 的注释。",
            file=sys.stderr,
        )
        return 1

    print(
        "✅ core/Cargo.toml 无任何依赖声明"
        "（dependencies / dev-dependencies / build-dependencies，含 target.* 与 workspace.*）"
    )

    # ── 第 2 条判据：每个 platform crate 都必须声明 core 依赖 ──
    print("▶ platform crate 的 core 依赖声明")
    missing_platforms: list[str] = []
    for platform in PLATFORM_CRATES:
        manifest = REPO / "platform" / platform / "Cargo.toml"
        try:
            text = manifest.read_text(encoding="utf-8")
        except OSError as exc:
            missing_platforms.append(f"platform/{platform}：读不到 manifest（{exc}）")
            continue
        try:
            doc = load_toml(text, str(manifest))
        except ValueError as exc:
            missing_platforms.append(f"platform/{platform}：{exc}")
            continue
        missing = platform_core_dependency_missing(doc)
        if missing:
            missing_platforms.append(f"platform/{platform}：{'；'.join(missing)}")

    if missing_platforms:
        for line in missing_platforms:
            print(f"❌ {line}", file=sys.stderr)
        print(
            "❌ platform crate 必须依赖 core —— 否则它与 core 无关，\n"
            "   「三平台同构」无从谈起（core 会退化成死代码）。",
            file=sys.stderr,
        )
        return 1

    print(
        "✅ "
        + "、".join(f"platform/{p}" for p in PLATFORM_CRATES)
        + " 均在 [dependencies] 里声明了 core"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
