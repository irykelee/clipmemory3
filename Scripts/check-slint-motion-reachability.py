#!/usr/bin/env python3
"""**Slint「减少动态效果」源码级判据的可达性实测**（第三十六轮新增）。

⚠️ **它验的是两类不同的形态**：
   ① **编译器兜底**的那一类：判据层能骗过、但 **Slint 编译器拒收**的形态
      （标识符冒充 / 缺内层块 / 单引号 / 换行分开 / 反引号）
      ⇒ 不可达，**前提是 .slint 真被编译**；
   ② **判据自己兜底**的那一类：**完全合法**的 Slint，编译器**收得下**
      （动画放在两个预览分支**之外**；被动画属性**不是** opacity；
        动画在**另一个 .slint 文件**里）
      ⇒ 编译器救不了 ⇒ 只能靠**判据**抓
      ⇒ 第三十六轮第五/六轮独立核验 Medium 实测：旧判据在��几类上会**假绿**。

⚠️ **判定口径（唯一出口）**：
   · 判据层被骗（judge 判通过）**且**编译器收得下 ⇒ **可达** ⇒ 本脚本 **rc≠0**
   · 判据层被骗但编译器拒收 ⇒ **不可达**（编译器兜住）
   · 判据层没被骗 ⇒ **判据已拒**（不论编译结果）

⚠️ **为什么用「最小探针工程」而不是候选工程本身**：
   · 候选工程会把 slint 运行时 + accesskit 全编一遍（磁盘吃紧时根本跑不动）
   · 本问题只问「**Slint 1.12.1 的编译器**收不收这个形态」
   ⇒ 只依赖 `slint-build = "=1.12.1"`，调用与候选 `build.rs` **完全相同**的
     `slint_build::compile` ⇒ 结论等价，且成本小得多。

⚠️ **防假绿的五道闸**：
   ① **对照组**：未变异的原文必须**编译通过** ⇒ 否则「编译器拒收」可能只是环境问题；
   ② 每次变异都断言输出里有 `Compiling` 行 ⇒ 证明**真的重编了**（不是拿旧产物当结论）；
   ③ 探针解析出的编译器 crate 版本**记在输出里**（与候选同版本这一点由探针的版本钉死保证，
      但**本脚本没有断言它** ⇒ 如实登记，见 stage1-release-adr.md §9 第 10 行）；
   ④ **合法形态**必须真的编译通过（rc=0）⇒ 否则「编译器救不了」这个前提**没了**，
      这一类就不能算「已兜住」；
   ⑤ **多文件形态**用**判据层**验（保守规则：不区分是否真被 import ⇒ 编译侧不影响判定）。

⚠️ **依赖**：默认 `--offline`（用本机 cargo 缓存）；若**离线解析不出依赖**
   （干净机器常见）⇒ **联网重试一次** ⇒ 仍失败则 **fail-closed**（拒绝下结论）。

用法：
    python3 Scripts/check-slint-motion-reachability.py
    python3 Scripts/check-slint-motion-reachability.py --keep   # 保留探针目录（排障用）

⚠️ **不碰仓库**：探针用的是**副本**，仓库里的 app.slint 全程只读。
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SLINT_UI = os.path.join(
    ROOT, "apps", "ui-candidates", "clipmemory-ui-slint", "ui", "app.slint"
)
COLLECTOR = os.path.join(ROOT, "Scripts", "collect-ui-hard-gates.py")

#: 判据要锚的那句动画声明（与 app.slint 里一致）。
ANCHOR = "animate opacity { duration: 120ms; }"

#: **离线解析失败**的特征文案（cargo 自己的）⇒ 该联网重试一次。
RESOLUTION_MARKERS = (
    "no matching package named",
    "failed to select a version",
    "no matching version found",
    "registry index",
    "offline mode",
    "unable to get packages from source",
)


def load_collector():
    """**按路径**加载采集器（文件名带连字符 ⇒ 不能按模块名 import）。

    ⚠️ **不写字节码**（第八轮独立核验 Info 实测）：加载会顺手在仓里落
    `Scripts/__pycache__/*.pyc` ⇒ 虽已被 gitignore 覆盖，但**仓内不留东西**更干净
    ⇒ 这里在 exec 前把 `sys.dont_write_bytecode` 打开（与文档守卫的做法一致）。
    """
    spec = importlib.util.spec_from_file_location("collect_ui_hard_gates", COLLECTOR)
    module = importlib.util.module_from_spec(spec)
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


def build_variants(collector):
    """要试的形态。

    ⚠️ 前五个是**编译器拒收**的那一类（不可达 ⇒ 靠编译器兜底）；
    ⚠️ 后两个是**完全合法**的那一类（可达 ⇒ 只能靠判据兜住）。
    """
    quote = chr(39)
    backtick = chr(96)
    newline = chr(10)
    anchor = collector.MOTION_OUTSIDE_ANCHOR
    return [
        ("identifier", "replace", "animateopacity", False),
        ("no-inner-block", "replace", "animate opacity", False),
        ("single-quote", "replace", quote + "animate opacity" + quote, False),
        ("newline-split", "replace", "animate" + newline + "opacity", False),
        ("backtick", "replace", backtick + "animate opacity" + backtick, False),
        (
            "animation-outside-branches",
            "insert",
            anchor + newline + collector.motion_outside_block("opacity"),
            True,
        ),
        (
            "animation-outside-branches-other-prop",
            "insert",
            anchor + newline + collector.motion_outside_block("background"),
            True,
        ),
    ]


def apply_variant(source: str, mode: str, payload: str) -> str:
    if mode == "replace":
        return source.replace(ANCHOR, payload)
    if mode == "insert":
        anchor, block = payload.split(chr(10), 1)
        return source.replace(anchor, anchor + chr(10) + block)
    raise ValueError("未知变异模式：" + mode)


def make_probe(workdir: str) -> str:
    probe = os.path.join(workdir, "slint-motion-probe")
    os.makedirs(os.path.join(probe, "src"), exist_ok=True)
    os.makedirs(os.path.join(probe, "ui"), exist_ok=True)
    with open(os.path.join(probe, "Cargo.toml"), "w", encoding="utf-8") as handle:
        handle.write(
            "[package]" + chr(10)
            + 'name = "slint-motion-probe"' + chr(10)
            + 'version = "0.0.0"' + chr(10)
            + 'edition = "2021"' + chr(10)
            + "publish = false" + chr(10)
            + chr(10)
            + "[lib]" + chr(10)
            + 'path = "src/lib.rs"' + chr(10)
            + chr(10)
            + "[build-dependencies]" + chr(10)
            + 'slint-build = "=1.12.1"' + chr(10)
        )
    with open(os.path.join(probe, "build.rs"), "w", encoding="utf-8") as handle:
        handle.write(
            "fn main() {" + chr(10)
            + '    println!("cargo:rerun-if-changed=ui/app.slint");' + chr(10)
            + '    slint_build::compile("ui/app.slint").expect("编译 .slint 失败");' + chr(10)
            + "}" + chr(10)
        )
    with open(os.path.join(probe, "src", "lib.rs"), "w", encoding="utf-8") as handle:
        handle.write(chr(10))
    return probe


def compile_slint(probe: str, offline: bool = True) -> tuple[int, str]:
    env = dict(os.environ)
    env["CARGO_TARGET_DIR"] = os.path.join(probe, "target")
    cmd = ["cargo", "build"] + (["--offline"] if offline else [])
    proc = subprocess.run(
        cmd, cwd=probe, env=env, capture_output=True, text=True,
    )
    return proc.returncode, (proc.stderr or "") + (proc.stdout or "")


def looks_like_resolution_failure(log: str) -> bool:
    """cargo 的报错是不是「**依赖没缓存**」（⇒ 该联网重试）而不是「源码编不过」。"""
    low = log.lower()
    return any(marker in low for marker in RESOLUTION_MARKERS)


def slint_diagnostics(log: str) -> list[str]:
    """取 **Slint 编译器自己的**诊断行（不是 cargo 的包装行）。"""
    found: list[str] = []
    for line in log.splitlines():
        text = line.strip()
        if text.startswith("error: ") and "failed to run custom build command" not in text:
            found.append(text)
        elif text.startswith("Syntax error:") or text.startswith("Expected "):
            found.append(text)
    unique: list[str] = []
    for item in found:
        if item not in unique:
            unique.append(item)
    return unique


def compiler_crate_version(probe: str) -> str:
    lock = os.path.join(probe, "Cargo.lock")
    if not os.path.isfile(lock):
        return "(没有 Cargo.lock)"
    text = open(lock, encoding="utf-8").read()
    marker = 'name = "i-slint-compiler"'
    if marker not in text:
        return "(lock 里没有 i-slint-compiler)"
    tail = text.split(marker, 1)[1]
    for line in tail.splitlines():
        line = line.strip()
        if line.startswith("version = "):
            return line.split("=", 1)[1].strip().strip('"')
    return "(版本行没找到)"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", action="store_true", help="保留探针目录（排障用）")
    args = parser.parse_args()

    if not os.path.isfile(SLINT_UI):
        print("FAIL: 读不到 " + SLINT_UI)
        return 2
    original = open(SLINT_UI, encoding="utf-8").read()
    if original.count(ANCHOR) != 1:
        print("FAIL: 锚点在 app.slint 里不唯一（判据锚点漂移 ⇒ 本脚本失效）")
        return 2

    collector = load_collector()
    workdir = tempfile.mkdtemp(prefix="cm3-slint-motion-reach-")
    probe = make_probe(workdir)
    rows = []
    try:
        # —— 对照组：未变异的原文必须编译通过 ——
        with open(os.path.join(probe, "ui", "app.slint"), "w", encoding="utf-8") as handle:
            handle.write(original)
        rc, log = compile_slint(probe, offline=True)
        if rc != 0 and looks_like_resolution_failure(log):
            print("离线解析失败（依赖没缓存）⇒ 联网重试一次")
            rc, log = compile_slint(probe, offline=False)
        print("对照组（未变异的原文）编译 rc = " + str(rc))
        if rc != 0:
            print("FAIL: 对照组编译不过 ⇒ 本次实测无效（不是形态的问题，是环境的问题）")
            print(slint_diagnostics(log)[:3])
            if looks_like_resolution_failure(log):
                print("（提示：依赖既没缓存也没网 ⇒ 先 cargo fetch 或换台有缓存的机器）")
            return 3

        for name, mode, payload, expect_compiles in build_variants(collector):
            mutated = apply_variant(original, mode, payload)
            if mutated == original:
                print("FAIL: 变异 " + name + " 没改到源码 ⇒ 本次实测无效")
                return 3
            with open(os.path.join(probe, "ui", "app.slint"), "w", encoding="utf-8") as handle:
                handle.write(mutated)
            fooled = bool(collector.judge_slint_motion(mutated)["passed"])
            rc, log = compile_slint(probe, offline=True)
            recompiled = "Compiling slint-motion-probe" in log
            diagnostics = slint_diagnostics(log)
            reachable = bool(fooled and rc == 0)
            rows.append({
                "variant": name,
                "judge_fooled": fooled,
                "compile_rc": rc,
                "recompiled": recompiled,
                "expect_compiles": expect_compiles,
                "diagnostics": diagnostics[:3],
                "reachable": reachable,
            })
            print("%-38s 判据被骗=%-5s 编译 rc=%-4s 真重编=%-5s ⇒ %s | %s" % (
                name, fooled, rc, recompiled,
                "可达（不可达性破了）" if reachable else "不可达",
                diagnostics[0] if diagnostics else ""))
            if not recompiled and rc != 0:
                print("FAIL: 没有 Compiling 行却报编译失败 ⇒ 不能下结论")
                return 3
            if expect_compiles and rc != 0:
                print("FAIL: 「合法形态」竟然编不过 ⇒ 「编译器救不了」这个前提没了 ⇒ 不能算已兜住")
                return 3

        # —— 多文件形态（**判据层**验：保守规则 ⇒ 编译侧不影响判定）——
        no_sibling = bool(collector.judge_slint_motion(original, {})["passed"])
        with_sibling = bool(
            collector.judge_slint_motion(
                original, {"extra.slint": collector.MOTION_SIBLING_FILE}
            )["passed"]
        )
        print("")
        print("多文件形态：候选 crate 内其它 .slint（含子目录）里有动画 ⇒ 判据判通过=%s（期望 False）" % with_sibling)
        print("              没有其它 .slint 时 ⇒ 判据判通过=%s（期望 True）" % no_sibling)
        if with_sibling or not no_sibling:
            print("FAIL: 多文件规则不成立（候选 crate 内其它 .slint（含子目录）里的动画必须被拒）")
            return 3
        # —— **递归扫描**接线：子目录里的 .slint 也必须被找到（第七轮 Medium 实测）——
        tmp_root = tempfile.mkdtemp(prefix="cm3-reach-sibling-")
        try:
            os.makedirs(os.path.join(tmp_root, "ui", "widgets"))
            with open(
                os.path.join(tmp_root, "ui", "app.slint"), "w", encoding="utf-8"
            ) as handle:
                handle.write(original)
            with open(
                os.path.join(tmp_root, "ui", "widgets", "extra.slint"), "w", encoding="utf-8"
            ) as handle:
                handle.write(collector.MOTION_SIBLING_FILE)
            found = collector.sibling_slint_sources(
                tmp_root, os.path.join(tmp_root, "ui", "app.slint")
            )
            nested_ok = "ui/widgets/extra.slint" in found
        finally:
            shutil.rmtree(tmp_root, ignore_errors=True)
        print("递归扫描：子目录里的 .slint 被找到 = %s（期望 True）" % nested_ok)
        if not nested_ok:
            print("FAIL: 子目录里的 .slint 没被找到 ⇒ 它的动画看不见 ⇒ 判据会假绿")
            return 3
        rows.append({
            "variant": "animation-in-sibling-slint",
            "judge_fooled": with_sibling,
            "compile_rc": None,
            "recompiled": None,
            "expect_compiles": False,
            "diagnostics": [],
            "reachable": with_sibling,
        })

        print("")
        print("探针解析出的编译器 crate 版本 = " + compiler_crate_version(probe))
        broken = [row["variant"] for row in rows if row["reachable"]]
        out = {
            "anchor": ANCHOR,
            "compiler_crate_version": compiler_crate_version(probe),
            "rows": rows,
            "reachable_variants": broken,
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        if broken:
            print("FAIL: 下列形态既骗过判据层又能编译 ⇒ 残余失明区**可达**：" + str(broken))
            return 1
        print(
            "PASS: **本次测过的**形态里：骗过判据层的都被 Slint 编译器拒收；"
            "合法形态（分支之外的 animate / 其它被动画属性 / 另一个 .slint / 子目录）"
            "都被判据自己拒收"
        )
        return 0
    finally:
        if args.keep:
            print("（--keep：探针目录保留在 " + probe + "）")
        else:
            shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
