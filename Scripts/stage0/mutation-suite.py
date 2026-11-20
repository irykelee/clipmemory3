#!/usr/bin/env python3
"""mutation-suite —— 「退出码不许说谎」自测的**变异验证**（入库版）。

用途
----
`Scripts/stage0/test-exit-codes.py` 声称「失败路径的退出码与原因都诚实」。
这个声称**本身**需要证据 ⇒ 本脚本对被测脚本注入**具体故障**，
断言自测**报红**，并指出**是哪几条检查**红了。

⚠️ **只断言「变红」太弱** —— 别的检查变红也会被算成通过
⇒ 所以每条变异都记录它的**红集**，并对关键的变异额外断言
「④ 与 ⑤ 的红集**不同**」（独立性）。

⚠️ **为什么它必须入库**（2026-11-16 第七轮核验发现，Low）：
   文档 `docs/design/stage0-support-matrix.md` §2.4 声称「N 条故障注入全部报红」
   （⑨ 之外的表行数 = **10**：① ② ③a ③b ④ ⑤ ⑥ ⑦ ⑧ ⑨ —— ③ 被拆成 ③a / ③b
   ⇒ 圈号只到 ⑨，但**行数是 10**），
   但若 runner 只在开发者机器的 /tmp 里 ⇒ **仓库里没人能重跑**
   ⇒ 那条声称**不可复核** ⇒ 等于没有。
   ⇒ 现在 runner 就在仓库里，`python3 Scripts/stage0/mutation-suite.py` 即可复现。
   ⚠️ **不要在这里手写条数** —— 真值在 ``MUTATIONS``（``len(MUTATIONS)``），
   文档侧的条数由 ``DOC_PHRASE``（机器可校验）兜住。

判据纪律
--------
· baseline 必须先绿（否则「全报红」是假信号）
· 每条变异必须让自测**报红**（退出码非 0）**且能指出红了哪几条**
· 变异在**临时副本**上做 ⇒ 工作区零改动（不碰用户剪贴板、不发任何真实按键）
· 「编译错误 / 加载错误」**不算**「守卫报红」

用法
----
    python3 Scripts/stage0/mutation-suite.py                  # 全量（需要 swiftc）
    python3 Scripts/stage0/mutation-suite.py --shell-only     # 只跑 shell 部分（CI 用这个）

退出码：0 = 全部变异按预期报红；1 = 有变异没被抓住（= 守卫有洞）。
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
STAGE0 = REPO / "Scripts" / "stage0"


# 读文档的那段 AppleScript（三处共用同一段原文 ⇒ 便于做「读最旧 / 读最前」两种变异）
READ_OLD = """    -e 'tell application "TextEdit"' \\
    -e 'set matches to every document whose name is targetName' \\
    -e 'if (count of matches) is not 1 then error "同名文档不唯一：找到 " & (count of matches) & " 份名为 " & targetName & " 的文档 ⇒ 本项不可判定"' \\
    -e 'return text of item 1 of matches' \\
"""

READ_OLDEST = """    -e 'tell application "TextEdit"' \\
    -e 'return text of document (count of documents)' \\
"""

READ_FIRST = """    -e 'tell application "TextEdit"' \\
    -e 'return text of document 1' \\
"""


# ── 变异点定义 ────────────────────────────────────────────────────────────
# (编号, 描述, 相对路径, 旧片段, 新片段)
MUTATIONS: list[tuple[str, str, str, str, str]] = [
    (
        "M1",
        "`check.sh` 恒成功（退出码检查被架空）",
        "check.sh",
        '    out="$("$@" 2>&1)" || rc=$?\n    if [ "$rc" -ne 0 ]; then',
        '    out="$("$@" 2>&1)" || rc=0\n    if [ "$rc" -ne 0 ]; then',
    ),
    (
        "M2",
        "`ime_strict.sh` 不新建文档",
        "ime/ime_strict.sh",
        "    -e 'set newDoc to make new document' \\",
        "    -e 'set newDoc to document 1' \\",
    ),
    (
        "M3a",
        "`ime_test.sh` 只吞**编译**这一步的退出码",
        "ime/ime_test.sh",
        'run_checked "编译 axrows2" swiftc -O -o "$WORK_DIR/axrows2" "$SCRIPT_DIR/../ax/axrows2.swift"',
        'swiftc -O -o "$WORK_DIR/axrows2" "$SCRIPT_DIR/../ax/axrows2.swift" 2>&1 | head -1; true',
    ),
    (
        "M3b",
        "`ime_test.sh` 吞掉**剪贴板判据**这一步的退出码",
        "ime/ime_test.sh",
        'run_checked_contains "剪贴板内容（IME 组合是否已提交）" "$EXPECT" pbpaste',
        'out="$("$EXPECT" 2>/dev/null | pbpaste | head -1)"; RUN_OUT="$out"',
    ),
    (
        "M4",
        "`ime_strict.sh` 的判据改回**读最旧**那份",
        "ime/ime_strict.sh",
        READ_OLD,
        READ_OLDEST,
    ),
    (
        "M5",
        "`ime_strict.sh` 的判据改成读 `document 1`",
        "ime/ime_strict.sh",
        READ_OLD,
        READ_FIRST,
    ),
    (
        "M6",
        "`ime_test.sh` 删掉 ⌘C 之前的剪贴板清空",
        "ime/ime_test.sh",
        'run_checked "清空剪贴板（保证判据新鲜）" osascript -e \'set the clipboard to ""\'\n',
        "",
    ),
    (
        "M7",
        "`ime_strict.sh` 去掉 `count of matches is 1` 的断言",
        "ime/ime_strict.sh",
        "    -e 'if (count of matches) is not 1 then error",
        "    -e 'if (count of matches) is 0 then error",
    ),
    (
        "M8",
        "`ime_strict.sh` 去掉「置前后台**复核**」⇒ 复核失败也照发按键",
        "ime/ime_strict.sh",
        '        run_checked "复核当前前台 App" front\n        if [ "$RUN_OUT" != "TextEdit" ]; then',
        '        if [ "$RUN_OUT" != "TextEdit" ]; then',
    ),
    (
        "M9",
        "**stub 退回旧缺陷**（认不出 `(count of documents)` + 未知表达式静默落回 1）",
        "test-exit-codes.py",
        # ⚠️ 这一处替换**同时恢复两个旧缺陷**（第八轮核验 F8：原先只恢复了前一半，
        #    描述与实际注入对不上 ⇒ 描述不可信）：
        #    ① `document (count of documents)` 认不出 ⇒ 静默落回索引 1（最前那份）
        #    ② 未知索引表达式 ⇒ 静默落回索引 1（而不再是硬失败）
        '    if "(count of documents)" in args:\n'
        '        idx = len(ds)\n'
        '    else:\n'
        '        m = re.search(r"document (\\S+)", args)\n'
        '        if not m:\n'
        '            # ⚠️⚠️ **未知表达式必须硬失败**，不能静默落回 1（第六轮核验 M-2）\n'
        '            #   静默落回 = stub **替被测代码做了决定** ⇒ 被测的「读哪一份」测不出来。\n'
        '            sys.stderr.write("stub: 找不到文档索引表达式 ⇒ 本项不可判定\\n")\n'
        '            sys.exit(1)\n'
        '        expr = m.group(1)\n'
        '        if expr.isdigit():\n'
        '            idx = int(expr)\n'
        '        else:\n'
        '            # ⚠️ **非字面量且不是 `(count of documents)`** ⇒ 不可判定 ⇒ 硬失败。\n'
        '            #   （原先解析成「最后一份」⇒ 掩盖了「表达式根本认不出」这件事。）\n'
        '            sys.stderr.write(\n'
        '                "stub: 不认识的文档索引表达式 %r ⇒ 本项不可判定\\n" % (expr,)\n'
        '            )\n'
        '            sys.exit(1)\n',
        '    if False:\n'
        '        idx = len(ds)\n'
        '    else:\n'
        '        m = re.search(r"document (\\w+)", args)\n'
        '        if not m:\n'
        '            idx = 1\n'
        '        expr = m.group(1)\n'
        '        if expr.isdigit():\n'
        '            idx = int(expr)\n'
        '        else:\n'
        '            idx = 1\n',
    ),
]

#: 独立性断言的条数（**不是**故障注入）。
#:
#: ⚠️ **为什么要把两者分开数**（2026-11-16 第八轮核验 F7）：
#:   本脚本的输出曾写成「11/11」，而 ``MUTATIONS`` 只有 **10** 条 ——
#:   第 11 项是「M4 与 M5 的红集必须不同」这条**独立性断言**，
#:   它**不是**一次故障注入 ⇒ 把两者混在一个分母里 ⇒ 读者以为断言也是变异，
#:   而仓库里只有 10 条 ⇒ 文档与代码对不上。
#: ⇒ 现在分开报，并把「文档里写的条数」做成**机器可校验**的契约（见 ``DOC_CONTRACTS``）。
def _independence_m4_m5(red_sets: dict) -> tuple[str, bool, str, list[str]]:
    """独立性断言：M4（读最旧）与 M5（读最前）必须被**不同的**检查抓住。

    ⇒ 返回 (断言名, 是否成立, 结论行, 明细行)。
    """
    r4, r5 = set(red_sets.get("M4", [])), set(red_sets.get("M5", []))
    if r4 and r5 and r4 != r5:
        detail = [f"M4 独有：{f}" for f in sorted(r4 - r5)]
        detail += [f"M5 独有：{f}" for f in sorted(r5 - r4)]
        return ("M4/M5 独立性", True, "M4 与 M5 的红集**不同** ⇒ 两者相互独立", detail)
    return (
        "M4/M5 独立性",
        False,
        "M4 与 M5 的红集相同或缺失 ⇒ **独立性不成立**",
        [f"M4={sorted(r4)}", f"M5={sorted(r5)}"],
    )


#: 独立性断言清单（**条数从清单长度算** ⇒ 不手写数字）。
#:
#: ⚠️ **为什么要清单化**（2026-11-18 第十八轮核验 M-3 实测）：
#:   原先 `INDEPENDENCE_ASSERTIONS = 1` 是个**裸整数常量**且**从未被比较过**
#:   ⇒ 有人加新独立性断言而忘了改常量 ⇒ 文档与代码**一起**腐烂，
#:   而守卫两边都读同一个错值 ⇒ **恒绿**。
#: ⇒ 现在断言本身是**函数**，清单驱动 ⇒ 条数与实际断言**不可能脱节**。
INDEPENDENCE_CHECKS: tuple[Callable[[dict], tuple[str, bool, str, list[str]]], ...] = (
    _independence_m4_m5,
)
INDEPENDENCE_ASSERTIONS = len(INDEPENDENCE_CHECKS)

#: 文档里必须出现的「条数声明」契约。
#:
#: ⚠️ **为什么要有这一层**（本仓铁律：手写数字当契约必然腐烂）：
#:   「条数」这个数字**真值在脚本里** ⇒ 文档只是它的**可读副本**
#:   ⇒ 副本会腐烂（有人加了新变异却忘了改文档）⇒
#:   ⇒ 所以同一轮就写出机器同步检查：文档里出现这个键时，**条数必须与脚本一致**。
#:
#: 键名固定为 ``退出码自测变异套件：``，后面必须紧跟 ``N 条故障注入 + M 条独立性断言``
#: （N/M 由清单长度算 ⇒ 这里**不手写**数字）。
DOC_CONTRACTS: list[str] = [
    "Scripts/stage0/README.md",
    "AGENTS.md",
    "docs/design/stage0-support-matrix.md",
]

#: 文档里必须逐字出现的条数声明。
DOC_PHRASE = (
    f"退出码自测变异套件：**{len(MUTATIONS)} 条故障注入 + {INDEPENDENCE_ASSERTIONS} 条独立性断言**"
)

#: 变异编号 ↔ 文档表格里的圈号（`docs/design/stage0-support-matrix.md` §2.4 的变异表）。
DOC_ROW_KEYS: dict[str, str] = {
    "M1": "①",
    "M2": "②",
    "M3a": "③a",
    "M3b": "③b",
    "M4": "④",
    "M5": "⑤",
    "M6": "⑥",
    "M7": "⑦",
    "M8": "⑧",
    "M9": "⑨",
}

#: 变异表所在的文档。
DOC_TABLE = "docs/design/stage0-support-matrix.md"


def check_doc_table(red_sets: dict[str, list[str]]) -> list[str]:
    """校验文档变异表里每条的**红集条数**与本次实测一致。

    ⚠️ **为什么要校验**（2026-11-16 第八轮核验 F7）：
       表里的红条数是**手写副本** ⇒ 实测变了（第九轮把 M9 的注入补全 ⇒ 2 → 3）
       而文档没改 ⇒ 读者会拿到一个**错的数字**。
       ⇒ 现在套件**自己**核对 ⇒ 数字腐烂 ⇒ 套件报红。
    """
    problems: list[str] = []
    path = REPO / DOC_TABLE
    if not path.exists():
        return [f"{DOC_TABLE}：不存在 ⇒ 无法校验红集条数"]
    lines = path.read_text(encoding="utf-8").splitlines()
    for mid, key in DOC_ROW_KEYS.items():
        actual = len(red_sets.get(mid, []))
        row = next((ln for ln in lines if ln.strip().startswith(f"| {key} |")), None)
        if row is None:
            problems.append(f"{DOC_TABLE}：找不到变异表里 {key}（{mid}）那一行")
            continue
        cells = [c.strip() for c in row.split("|")]
        # | 圈号 | 描述 | 红集条数 | 变红的检查 |
        if len(cells) < 4:
            problems.append(f"{DOC_TABLE}：{key} 那一行的列数不对 ⇒ {row!r}")
            continue
        stated = cells[3]
        if not stated.isdigit():
            problems.append(f"{DOC_TABLE}：{key} 的「红集条数」不是数字（{stated!r}）")
            continue
        if int(stated) != actual:
            problems.append(
                f"{DOC_TABLE}：{key}（{mid}）写的红集条数是 {stated}，本次实测是 {actual}"
            )
    return problems


def check_docs() -> list[str]:
    """校验「文档里写的条数」与「脚本自己的条数」一致 ⇒ 返回问题列表。"""
    problems: list[str] = []
    for rel in DOC_CONTRACTS:
        path = REPO / rel
        if not path.exists():
            problems.append(f"{rel}：不存在 ⇒ 无法校验条数契约")
            continue
        text = path.read_text(encoding="utf-8")
        if DOC_PHRASE not in text:
            problems.append(
                f"{rel}：缺少（或条数不符于）机器可校验的声明\n"
                f"      必须逐字包含：{DOC_PHRASE}"
            )
    return problems


def run_selftest(root: Path, shell_only: bool) -> tuple[int, str]:
    cmd = [sys.executable, str(root / "Scripts" / "stage0" / "test-exit-codes.py")]
    if shell_only:
        cmd.append("--shell-only")
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    return p.returncode, p.stdout + p.stderr


def failed_checks(out: str) -> list[str]:
    """从自测输出里抽出**失败**的检查名（❌ 开头的行）。

    ⚠️ **必须去重**：自测输出里同一条失败会出现**两次**
      （① 逐条检查的即时打印；② 末尾「失败 N 项」的清单）
      ⇒ 不去重会把**红集条数算成两倍**（实测：去重前 M2 记 6 条，
      去重后 3 条 —— 文档曾照抄未去重的数字 ⇒ 数字是错的）。
    ⇒ 这里按**首次出现顺序**去重。
    """
    names: list[str] = []
    seen: set[str] = set()
    for line in out.split("\n"):
        m = re.search(r"❌\s+(.+?)(?:\s{2,}|$)", line)
        if m:
            name = m.group(1).strip()
            if name not in seen:
                seen.add(name)
                names.append(name)
    return names


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shell-only", action="store_true", help="只跑 shell 部分")
    args = ap.parse_args()

    results: list[tuple[str, bool, list[str]]] = []
    red_sets: dict[str, list[str]] = {}

    # ── 先校验「文档条数 ↔ 脚本条数」⇒ 文档里的数字不是第二个真值 ──
    doc_problems = check_docs()
    if doc_problems:
        print("❌ 文档里的条数声明与脚本不一致：")
        for p in doc_problems:
            print("   · " + p)
        print("   ⇒ 文档里的条数是**手写副本** ⇒ 必须与脚本一致（否则会腐烂）。")
        return 1
    print(f"✅ 文档条数契约一致：{DOC_PHRASE}")
    print()

    with tempfile.TemporaryDirectory(prefix="cm3-mutsuite-") as tmp:
        tmpdir = Path(tmp)

        # ── baseline 必须先绿 ──
        base = tmpdir / "baseline"
        shutil.copytree(REPO / "Scripts", base / "Scripts")
        rc, out = run_selftest(base, args.shell_only)
        if rc != 0:
            print("❌ baseline 不绿 ⇒ 后续变异结果不可信")
            print(out[-3000:])
            return 1
        print("✅ baseline 绿（自测全过）")
        print()

        for key, desc, rel, old, new in MUTATIONS:
            root = tmpdir / f"mut-{key}"
            shutil.copytree(REPO / "Scripts", root / "Scripts")
            path = root / "Scripts" / "stage0" / rel
            src = path.read_text(encoding="utf-8")
            if old not in src:
                print(f"❌ {key} {desc} ⇒ **变异点找不到**（脚本已变？）")
                results.append((f"{key} {desc}", False, []))
                continue
            path.write_text(src.replace(old, new, 1), encoding="utf-8")
            rc, out = run_selftest(root, args.shell_only)
            failed = failed_checks(out)
            ok = rc != 0 and len(failed) > 0
            red_sets[key] = failed
            print(("✅" if ok else "❌") + f" {key} {desc}")
            print(f"     ⇒ {'RED' if rc != 0 else 'GREEN'}，红了 {len(failed)} 条：")
            for f in failed:
                print(f"        · {f}")
            if not ok:
                print("---- 输出尾部 ----")
                print(out[-2000:])
            results.append((f"{key} {desc}", ok, failed))

    # ── 独立性断言（清单驱动 ⇒ 条数与实际断言不可能脱节）──
    print()
    for check in INDEPENDENCE_CHECKS:
        name, ok, headline, detail = check(red_sets)
        if ok:
            print(f"✅ {headline}")
        else:
            print(f"❌ {headline}")
        for line in detail:
            print(f"     {line}")
        results.append((name, ok, []))

    bad = [n for n, ok, _ in results if not ok]
    print()
    if bad:
        print(f"❌ 失败 {len(bad)}/{len(results)}：{bad}")
        return 1
    # ⚠️ **文档变异表里的红条数也要核对** ⇒ 那是手写副本 ⇒ 会腐烂 ⇒ 本套件兜住。
    table_problems = check_doc_table(red_sets)
    if table_problems:
        print("❌ 文档变异表里的红集条数与本次实测不符：")
        for p in table_problems:
            print("   · " + p)
        print("   ⇒ 表里的数字是**手写副本** ⇒ 必须与实测一致（否则会腐烂）。")
        return 1
    print("✅ 文档变异表的红集条数与本次实测一致")
    # ⚠️ **两个计数分开报**（第八轮核验 F7）：故障注入与独立性断言不是一回事。
    mutations_total = len(MUTATIONS)
    print(
        f"✅ 故障注入 {mutations_total}/{mutations_total} 全部按预期报红"
        f" + 独立性断言 {INDEPENDENCE_ASSERTIONS}/{INDEPENDENCE_ASSERTIONS}"
    )
    print(f"   （文档必须逐字写：{DOC_PHRASE}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
