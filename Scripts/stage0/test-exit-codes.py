#!/usr/bin/env python3
"""test-exit-codes —— 「退出码不许说谎」的机器化自测。

用途
----
`Scripts/stage0/` 下的 helper 曾三次栽在同一个坑上：**失败也报成功**：

1. `cmd | grep … | head` 取的是管道**最后一个**命令的退出码（`head`）⇒ **恒为 0**
   ⇒ `ime_test.sh` / `ime_strict.sh` 编译失败 / 二进制缺失 / helper 失败时**全都报「成功」**。
2. `NSImage(contentsOfFile:)!` 等**强制解包** ⇒ 参数缺失 / 文件缺失时 **Swift trap
   （exit 133）**，而 stdout 是块缓冲 ⇒ 崩了连提示都吐不出来 ⇒ 调用方只看到「零输出 + 133」。
3. `restore.swift` 的 `CFPreferencesAppSynchronize` 失败时只 `print` ⇒ **退出码仍是 0**
   ⇒ 而它写的是**用户真实的 2.x 偏好域**。

⇒ 本脚本把「失败必须非 0 退出」变成**可复现的机器判据**：
用 stub 替换掉会动用户环境的东西（`osascript` / `pbpaste` / `pgrep` / `swiftc` /
`sleep` / `screencapture`），
逐个注入故障，断言**退出码非 0 且 stderr 有原因**。

⚠️ **绝不发合成按键、绝不动真实剪贴板**：全部外部依赖都是 stub。

用法
----
    python3 Scripts/stage0/test-exit-codes.py            # 全量（Swift 部分需要 macOS + swiftc）
    python3 Scripts/stage0/test-exit-codes.py --shell-only   # 只跑 shell 部分（任何 OS）

退出码：0 = 全部通过；非 0 = 有检查未通过（明细打印在 stdout）。
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
STAGE0 = REPO / "Scripts" / "stage0"

# ── stub 实现（用 Python 写，方便做有状态模拟）──────────────────────────────
# osascript stub：按参数里的关键字决定行为。
#   STUB_MODE=happy  ⇒ 按键「生效」（模拟 IME 提交成功）
#   STUB_MODE=noop   ⇒ 按键**不生效**（模拟按键没送到）
#   STUB_MODE=stale  ⇒ 按键不生效，且文档列表里**预置**一份含「你好」的旧文档
OSASCRIPT_STUB = r'''#!/usr/bin/env python3
import os, re, sys
args = " ".join(sys.argv[1:])
state = os.environ["STUB_STATE"]
docs_path = os.path.join(state, "docs.txt")
clip_path = os.path.join(state, "clipboard.txt")
mode = os.environ.get("STUB_MODE", "happy")
front_path = os.path.join(state, "frontapp.txt")
keys_path = os.path.join(state, "keys_sent.txt")

# ── 前台 App 模型（2026-11-16 第六轮独立核验 M-4）─────────────────────
# ⚠️ 原先 stub 的 `frontmost` 恒返回 "TextEdit"
#   ⇒ `send_key` 里「前台不是 TextEdit ⇒ 置前 ⇒ 复核 ⇒ 还是不对 ⇒ 不发按键」
#     那条分支**结构性不可达** ⇒ 零覆盖（穷举 64 种 STUB_* 组合也走不到）。
# ⇒ 现在前台 App 记在 state 目录里，可被 `activate` 改写。
def front_app():
    if os.path.exists(front_path):
        with open(front_path, encoding="utf-8") as f:
            return f.read().strip()
    return os.environ.get("STUB_FRONT_APP", "TextEdit")

def set_front_app(name):
    with open(front_path, "w", encoding="utf-8") as f:
        f.write(name)

# ── 按键发送计数（2026-11-16 第六轮独立核验 M-4）───────────────────────
# ⚠️ 用来断言「置前后台不对时**一个键都没发**」—— 光看退出码不够。
def keys_sent():
    if not os.path.exists(keys_path):
        return 0
    with open(keys_path, encoding="utf-8") as f:
        return len([l for l in f.read().split("\n") if l.strip()])

def note_key_sent():
    with open(keys_path, "a", encoding="utf-8") as f:
        f.write("key\n")

# ⚠️ **activate 语义**：真实 AppleScript 的 `activate` 会把目标 App 置前
#   ⇒ 置前成功 ⇒ 之后的 frontmost 查询返回 TextEdit。
#   ⇒ `STUB_ACTIVATE_FAILS=1` ⇒ 模拟「置前失败」（权限不足 / 被别的窗口抢焦点）。
if "activate" in args and os.environ.get("STUB_ACTIVATE_FAILS", "0") != "1":
    set_front_app("TextEdit")

# 文档模型：[名字, 文本] 的列表（名字用于「按名字回读」）。
def docs():
    if not os.path.exists(docs_path):
        return []
    out = []
    with open(docs_path, encoding="utf-8") as f:
        for line in f.read().split("\n"):
            if not line:
                continue
            name, _, text = line.partition("\t")
            out.append([name, text])
    return out

def save(ds):
    with open(docs_path, "w", encoding="utf-8") as f:
        f.write("\n".join("%s\t%s" % (n, t) for n, t in ds))

if "make new document" in args:
    # ⚠️⚠️ **真实 TextEdit：新文档落在「最前」（索引 1）**，不是列表末尾 ——
    #   实测依据：2026-11-16 第四轮独立核验（`documents` 列表按**窗口层级序**，
    #   不是创建序）。stub 若追加到末尾 ⇒ 它会为**方向反了的修复**背书
    #   （第四轮核验的 F-M1）⇒ 这里必须**置前**。
    ds = docs()
    # ⚠️⚠️ **同名碰撞模型**（2026-11-16 第五轮独立核验 H1）：
    #   真实 TextEdit 的未命名文档标题由 **AppKit** 生成 ⇒ 「新文档名是否唯一」
    #   在本机**无法只读验证**（`sdef` 只说 `name` 是 `pnam`）。
    #   ⇒ stub 之前**永远生成唯一名字** ⇒ 对「同名」这种失效模式**结构性失明**。
    #   ⇒ 现在 STUB_DUP_NAME=1 时**故意重名** ⇒ 脚本必须靠
    #   `count of matches is 1` 的断言把它挡下来（而不是读到旧那份 ⇒ 假绿）。
    if os.environ.get("STUB_DUP_NAME", "0") == "1" and ds:
        name = ds[0][0]
    else:
        name = "stubdoc%d" % (len(ds) + 1)
    ds.insert(0, [name, ""])
    save(ds)
    print(name)  # 脚本会 `return name of newDoc`
elif "every document whose name is" in args:
    # 按**名字**回读（脚本的判据路径）；名字取最后一个 argv
    # ⚠️⚠️⚠️ **stub 必须忠实模拟 AppleScript 的语义**（第五轮核验 H1）：
    #   真实脚本是
    #       set matches to every document whose name is targetName
    #       if (count of matches) is not 1 then error "..."
    #       return text of item 1 of matches
    #   ⇒ **「命中数 ≠ 1 ⇒ 报错」这条守卫是脚本自己写的**。
    #   ⇒ 若 stub 无条件执行这个检查，它就**替脚本做了守卫**
    #   ⇒ 把脚本里的 `is not 1` 删掉，stub 照样挡住 ⇒ **脚本的断言测不出来**
    #   ⇒ 这正是「stub 为错误的修复背书」的同款陷阱（第四轮核验 F-M1）。
    #   ⇒ stub 现在**看脚本内容**决定行为：
    #     · 脚本**有**断言 ⇒ 命中数 ≠ 1 时报错（与真实一致）
    #     · 脚本**没有**断言 ⇒ 返回**第一份**命中（真实 AppleScript 的
    #       `text of item 1 of matches` 行为）⇒ 脚本会**读到旧文档** ⇒ 假绿
    want = sys.argv[-1] if len(sys.argv) > 1 else ""
    matches = [(n, t) for n, t in docs() if n == want]
    script_has_guard = "is not 1" in args
    if script_has_guard and len(matches) != 1:
        sys.stderr.write(
            "stub: 同名文档不唯一：找到 %d 份名为 %r 的文档 ⇒ 本项不可判定\n"
            % (len(matches), want)
        )
        sys.exit(1)
    if not matches:
        # 真实 AppleScript：`text of item 1 of matches` 在空列表上会**报错**。
        sys.stderr.write("stub: 找不到文档 %r\n" % (want,))
        sys.exit(1)
    # ⚠️ 取**第一份**命中（与 `item 1 of matches` 一致）
    print(matches[0][1])
    sys.exit(0)
elif "text of document" in args:
    # 按**索引**回读（`document N` ⇒ 第 N 份，1-based）。
    # ⚠️ 必须尊重索引，否则「判据读错文档」这种回归**无人报警**（F-L1）。
    ds = docs()
    idx = None
    # ⚠️⚠️ `(count of documents)` —— AppleScript 的「最后一份」（= 最旧那份）
    #   ⚠️ 第六轮核验 M-2：原先用 `document (\w+)` 匹配 ⇒ **匹配不上**这个表达式
    #   ⇒ 静默落回 idx=1（**最前**那份）
    #   ⇒ 「读最旧」与「读最前」两种变异**表现完全一样**
    #   ⇒ §2.4 的「7 项变异逐条对应」**不成立**（红集相同 ⇒ 并非独立）。
    #   ⇒ 现在**显式支持**它（= 最后一份 = 最旧那份）。
    if "(count of documents)" in args:
        idx = len(ds)
    else:
        m = re.search(r"document (\S+)", args)
        if not m:
            # ⚠️⚠️ **未知表达式必须硬失败**，不能静默落回 1（第六轮核验 M-2）
            #   静默落回 = stub **替被测代码做了决定** ⇒ 被测的「读哪一份」测不出来。
            sys.stderr.write("stub: 找不到文档索引表达式 ⇒ 本项不可判定\n")
            sys.exit(1)
        expr = m.group(1)
        if expr.isdigit():
            idx = int(expr)
        else:
            # ⚠️ **非字面量且不是 `(count of documents)`** ⇒ 不可判定 ⇒ 硬失败。
            #   （原先解析成「最后一份」⇒ 掩盖了「表达式根本认不出」这件事。）
            sys.stderr.write(
                "stub: 不认识的文档索引表达式 %r ⇒ 本项不可判定\n" % (expr,)
            )
            sys.exit(1)
    if idx is not None and 1 <= idx <= len(ds):
        print(ds[idx - 1][1])
        sys.exit(0)
    sys.stderr.write("stub: 索引 %s 越界\n" % (idx,))
    sys.exit(1)
elif "count of documents" in args:
    print(len(docs()))
elif "set the clipboard" in args:
    open(clip_path, "w", encoding="utf-8").write("")
elif "frontmost" in args:
    # ⚠️ **必须能表示「前台不是 TextEdit」**（第六轮核验 M-4）
    #   ⇒ 否则「置前 + 复核 + 不发按键」那条分支永远走不到。
    print(front_app())
elif 'keystroke "a"' in args:
    pass  # 全选：对剪贴板无影响
elif 'keystroke "c"' in args:
    # 复制：把**当前文档**（最前那份）的内容放进剪贴板。
    # ⚠️ STUB_COPY_EFFECTIVE=0 ⇒ 模拟「⌘C 实际没生效」（F-L2 的关键场景）。
    if os.environ.get("STUB_COPY_EFFECTIVE", "1") == "1":
        ds = docs()
        open(clip_path, "w", encoding="utf-8").write(ds[0][1] if ds else "")
elif "key code" in args or "keys.applescript" in args or "keystroke" in args:
    # ⚠️⚠️ **按键发送计数**（第六轮核验 M-4）：
    #   用来断言「置前后台不对 ⇒ **一个键都没发**」—— 只看退出码不够。
    #   ⚠️ 只统计 **IME 组合键**（keys.applescript / key code），
    #   不统计 ⌘A / ⌘C / ⌘⇧V 这类别的按键（它们走前面的分支）。
    is_ime_key = ("keys.applescript" in args) or ("key code" in args)
    if is_ime_key:
        note_key_sent()
    # 模拟 IME 组合提交 ⇒ 只有 happy 模式才生效（noop = 按键没送到）。
    # ⚠️ `keys.applescript` 的 key code 在**脚本文件里**、不在 argv 里
    #   ⇒ 判据必须同时认 "key code" 与 "keys.applescript"。
    # ⚠️ 按键只改**文档**、**不动剪贴板**（真实行为如此）——
    #   否则「⌘C 没生效时剪贴板还留着旧内容」这一场景无法建模（F-L2）。
    if mode == "happy":
        ds = docs()
        if ds:
            ds[0][1] = "你好"
            save(ds)
    # ⚠️⚠️ **窗口层级漂移模型**（2026-11-16 第四轮核验）：
    #   真实 TextEdit 的 `documents` 列表按**窗口层级序**（z-order）排列 ——
    #   实测：把另一个窗口提到最前，列表顺序就变了。
    #   ⇒ 提交组合之后若**另一个窗口被提到最前**，`document 1` 读到的
    #     **就不再是刚建的那份** ⇒ 判据必须按**名字**读，不能按索引读。
    #   ⇒ 这里在「空格提交键」之后模拟这次漂移：把最前那份挪到末尾。
    #   ⇒ 于是「按索引读」的写法会被自测抓住，「按名字读」的写法不受影响。
    if os.environ.get("STUB_REORDER", "0") == "1" and re.search(r"(^|\s)49(\s|$)", args):
        ds = docs()
        if len(ds) > 1:
            ds.append(ds.pop(0))
            save(ds)
    # ⚠️⚠️ **前台漂移模型**（第六轮核验 M-4）：
    #   真实场景：跑到一半，用户切走了前台 App ⇒ 后续按键会落到别的 App 上。
    #   ⇒ `STUB_FRONT_APP_FLIP_AFTER_KEYS=N` ⇒ 发完第 N 个 IME 键之后，
    #     前台变成 `STUB_FLIP_TO`（默认 Safari）。
    #   ⇒ 只在**恰好第 N 个键**时翻一次（之后 `activate` 会把它改回 TextEdit）。
    flip_after = os.environ.get("STUB_FRONT_APP_FLIP_AFTER_KEYS", "")
    if is_ime_key and flip_after.isdigit() and keys_sent() == int(flip_after):
        set_front_app(os.environ.get("STUB_FLIP_TO", "Safari"))
sys.exit(int(os.environ.get("STUB_OSASCRIPT_RC", "0")))
'''

# swiftc stub：解析 -o，写一个「假二进制」；可用 STUB_SWIFTC_RC 模拟编译失败。
SWIFTC_STUB = r'''#!/usr/bin/env python3
import os, sys
if os.environ.get("STUB_SWIFTC_RC", "0") != "0":
    sys.stderr.write("error: fake compile failure\n")
    sys.exit(int(os.environ["STUB_SWIFTC_RC"]))
out = None
argv = sys.argv[1:]
i = 0
while i < len(argv):
    if argv[i] == "-o":
        out = argv[i + 1]
        i += 2
        continue
    i += 1
if not out:
    sys.exit(1)
body = os.environ.get("STUB_FAKE_BIN", "#!/bin/sh\nexit 0\n")
with open(out, "w", encoding="utf-8") as f:
    f.write(body)
os.chmod(out, 0o755)
sys.exit(0)
'''

PBPaste_STUB = r'''#!/usr/bin/env python3
import os, sys
state = os.environ["STUB_STATE"]
path = os.path.join(state, "clipboard.txt")
if os.path.exists(path):
    sys.stdout.write(open(path, encoding="utf-8").read())
sys.exit(0)
'''

PGREP_STUB = r'''#!/bin/sh
echo 4242
'''

SLEEP_STUB = r'''#!/bin/sh
exit 0
'''

SCREENCAPTURE_STUB = r'''#!/bin/sh
exit 0
'''

# 「假 axrows2」：把 AX 读到的行打印出来。
FAKE_AXROWS2_OK = '#!/bin/sh\necho "列表行数 = 1"\necho \'      role=AXStaticText value="你好"\'\nexit 0\n'
FAKE_AXROWS2_EMPTY = "#!/bin/sh\nexit 0\n"
FAKE_AXROWS2_NO_YOU = (
    '#!/bin/sh\necho "列表行数 = 1"\necho \'      role=AXStaticText value="abc"\'\nexit 0\n'
)
FAKE_AXROWS2_FAIL = "#!/bin/sh\necho '找不到列表' >&2\nexit 1\n"


class Failure(Exception):
    pass


_results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    _results.append((name, ok, detail))
    print(("  ✅ " if ok else "  ❌ ") + name + (("  —— " + detail) if detail and not ok else ""))


def _write_stub(dirpath: Path, name: str, body: str) -> None:
    p = dirpath / name
    p.write_text(body, encoding="utf-8")
    p.chmod(0o755)


def _make_env(stub_dir: Path, state_dir: Path, **extra: str) -> dict:
    env = dict(os.environ)
    env["PATH"] = f"{stub_dir}:{env.get('PATH', '')}"
    env["TMPDIR"] = str(state_dir)
    env["STUB_STATE"] = str(state_dir)
    env.update(extra)
    return env


def _seed_state(
    state_dir: Path,
    docs: list[str],
    clipboard: str,
    front_app: str = "TextEdit",
) -> None:
    """预置文档、剪贴板与**前台 App**。

    ⚠️ 文档模型是 `[名字, 文本]`，与 stub 的读写格式一致（名字 + TAB + 文本）。
    ⚠️ 顺序即**索引顺序**（1-based）⇒ 第 0 个 = 索引 1 = **最前**那份
    （真实 TextEdit 的 `make new document` 也落在最前 —— 第四轮核验实测）。
    """
    lines = []
    for i, text in enumerate(docs):
        lines.append("seed%d\t%s" % (i + 1, text))
    (state_dir / "docs.txt").write_text("\n".join(lines), encoding="utf-8")
    (state_dir / "clipboard.txt").write_text(clipboard, encoding="utf-8")
    # ⚠️ 前台 App 的初值（第六轮核验 M-4）⇒ stub 才能表示「前台不是 TextEdit」。
    (state_dir / "frontapp.txt").write_text(front_app, encoding="utf-8")


def _run_ime(
    script: str,
    seed_docs: list[str] | None = None,
    seed_clipboard: str = "",
    **extra: str,
) -> tuple[int, str, str, int]:
    """在 stub 环境里跑一个 IME 脚本 ⇒ (退出码, stdout, stderr, **按键发送次数**)。

    ⚠️ 「按键发送次数」是 2026-11-16 第六轮核验 M-4 追加的返回值：
      它让「置前后台不对 ⇒ **一个键都没发**」这条断言**可判定**
      （只看退出码 ⇒ 「没发键」与「发了键但脚本自己判失败」无法区分）。
    """
    with tempfile.TemporaryDirectory(prefix="cm3-exitcode-") as tmp:
        base = Path(tmp)
        stub_dir = base / "bin"
        state_dir = base / "state"
        stub_dir.mkdir()
        state_dir.mkdir()
        _write_stub(stub_dir, "osascript", OSASCRIPT_STUB)
        _write_stub(stub_dir, "swiftc", SWIFTC_STUB)
        _write_stub(stub_dir, "pbpaste", PBPaste_STUB)
        _write_stub(stub_dir, "pgrep", PGREP_STUB)
        _write_stub(stub_dir, "sleep", SLEEP_STUB)
        _write_stub(stub_dir, "screencapture", SCREENCAPTURE_STUB)
        _seed_state(
            state_dir,
            seed_docs or [],
            seed_clipboard,
            front_app=extra.get("STUB_FRONT_APP", "TextEdit"),
        )
        env = _make_env(stub_dir, state_dir, **extra)
        r = subprocess.run(
            ["bash", str(STAGE0 / "ime" / script)],
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        sent = 0
        keys_file = state_dir / "keys_sent.txt"
        if keys_file.exists():
            sent = len([l for l in keys_file.read_text(encoding="utf-8").split("\n") if l.strip()])
        return r.returncode, r.stdout, r.stderr, sent


def _run_osascript_stub(args: str, seed_docs: list[str], **extra: str) -> tuple[int, str, str]:
    """**直接**跑 osascript stub ⇒ (退出码, stdout, stderr)。

    ⚠️ **为什么要直接测 stub**（2026-11-16 第六轮核验 M-2）：
      stub 自身的两条行为 ——
      ① ``document (count of documents)`` ⇒ **最后一份**（最旧那份）
      ② **未知**索引表达式 ⇒ **硬失败**（不许静默落回索引 1）
      —— 原先**零自测覆盖** ⇒ stub 一旦退回旧缺陷（``document (\\w+)`` + 静默落回 1），
      **全部自测照样全绿**；实测「旧 stub + ④」时 ④ 的红集与 ⑤ **完全相同**
      ⇒ 文档声称的「④⑤ 独立性」被**静默摧毁**而无人报警。
      ⇒ 现在直接测 stub 的这三条行为 ⇒ stub 退化 ⇒ 立刻报红。
    """
    with tempfile.TemporaryDirectory(prefix="cm3-stub-") as tmp:
        base = Path(tmp)
        stub_dir = base / "bin"
        state_dir = base / "state"
        stub_dir.mkdir()
        state_dir.mkdir()
        _write_stub(stub_dir, "osascript", OSASCRIPT_STUB)
        _seed_state(
            state_dir,
            seed_docs,
            "",
            front_app=extra.get("STUB_FRONT_APP", "TextEdit"),
        )
        env = _make_env(stub_dir, state_dir, **extra)
        r = subprocess.run(
            ["osascript", args],
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        return r.returncode, r.stdout, r.stderr


def stub_part() -> None:
    """守住 **stub 自己的行为**（第六轮核验 M-2：原先零覆盖）。

    ⚠️ 这段的意义：自测全绿**证明不了** stub 还是对的 ——
      stub 退化了（认不出 `(count of documents)`、未知表达式静默落回 1），
      所有「读最旧 vs 读最前」的用例会**表现一致** ⇒ 独立性假象 ⇒ 无声退化。
    """
    print("▶ stub 自身的行为（第六轮核验 M-2：原先零覆盖）")

    # 索引 1 = **最前**那份；索引 N = **最旧**那份（真实 TextEdit 的窗口层级序）。
    seed = ["最前那份", "最旧那份"]

    rc, out, err = _run_osascript_stub("text of document (count of documents)", seed)
    check(
        "stub: `document (count of documents)` ⇒ 返回**最后一份**（最旧）",
        rc == 0 and out.strip() == "最旧那份",
        f"rc={rc} stdout={out.strip()[:60]!r} stderr={err.strip()[:60]!r}",
    )

    rc, out, err = _run_osascript_stub("text of document 1", seed)
    check(
        "stub: `document 1` ⇒ 返回**第一份**（最前）",
        rc == 0 and out.strip() == "最前那份",
        f"rc={rc} stdout={out.strip()[:60]!r} stderr={err.strip()[:60]!r}",
    )

    # ⚠️ 上面两条**必须给出不同结果** ⇒ 「读最旧」与「读最前」才可区分
    #   ⇒ 变异 ④ 与 ⑤ 才能各自被不同的检查抓住（文档 §2.4 的独立性主张）。
    rc_a, out_a, _ = _run_osascript_stub("text of document (count of documents)", seed)
    rc_b, out_b, _ = _run_osascript_stub("text of document 1", seed)
    check(
        "stub: 「读最旧」与「读最前」必须给出**不同**结果（否则 ④⑤ 无法区分）",
        rc_a == 0 and rc_b == 0 and out_a.strip() != out_b.strip(),
        f"最旧={out_a.strip()[:40]!r} 最前={out_b.strip()[:40]!r}",
    )

    rc, out, err = _run_osascript_stub("text of document zzzUnknownExpr", seed)
    check(
        "stub: **未知**索引表达式 ⇒ **硬失败**（退出非 0 + stderr 说明不可判定）",
        rc != 0 and "不可判定" in err,
        f"rc={rc} stdout={out.strip()[:60]!r} stderr={err.strip()[:60]!r}",
    )


def shell_part() -> None:
    print("▶ shell 部分（语法 + 两个 IME 脚本的退出码）")

    # ① 所有 shell 脚本必须过语法检查
    for sh in sorted(STAGE0.rglob("*.sh")):
        r = subprocess.run(["bash", "-n", str(sh)], capture_output=True, text=True)
        check(f"bash -n {sh.relative_to(REPO)}", r.returncode == 0, r.stderr.strip())

    # ② ime_test.sh
    rc, out, err, _sent = _run_ime("ime_test.sh", STUB_MODE="happy", STUB_FAKE_BIN=FAKE_AXROWS2_OK)
    check("ime_test.sh happy path ⇒ 退出 0", rc == 0, f"rc={rc} stderr={err.strip()[:120]}")

    rc, out, err, _sent = _run_ime(
        "ime_test.sh", STUB_MODE="noop", STUB_FAKE_BIN=FAKE_AXROWS2_OK
    )
    check(
        "ime_test.sh IME 没提交 ⇒ 退出非 0 且 stderr 有原因",
        rc != 0 and err.strip() != "",
        f"rc={rc} stderr={err.strip()[:120]}",
    )

    rc, out, err, _sent = _run_ime(
        "ime_test.sh", STUB_MODE="happy", STUB_FAKE_BIN=FAKE_AXROWS2_OK, STUB_SWIFTC_RC="1"
    )
    check(
        "ime_test.sh 编译失败 ⇒ 退出非 0",
        rc != 0,
        f"rc={rc} stderr={err.strip()[:120]}",
    )
    # ⚠️⚠️ **第六轮核验 M-3**：只断言「退出非 0」**抓不住**「只吞编译一步」的变异 ——
    #   那种变异下编译失败被吞掉、脚本继续跑到 AX 读取那一步才失败
    #   ⇒ 退出码照样非 0 ⇒ 上一条检查**照样绿** ⇒ 变异不被抓。
    # ⇒ 追加断言：**stderr 必须点名是「编译」那一步**（而不是后续步骤顶替）。
    check(
        "ime_test.sh 编译失败 ⇒ stderr 指明是**编译**那一步（不许被后续步骤顶替）",
        rc != 0 and "编译 axrows2" in err,
        f"rc={rc} stderr={err.strip()[:160]}",
    )

    rc, out, err, _sent = _run_ime(
        "ime_test.sh", STUB_MODE="happy", STUB_FAKE_BIN=FAKE_AXROWS2_FAIL
    )
    check(
        "ime_test.sh axrows2 失败 ⇒ 退出非 0",
        rc != 0,
        f"rc={rc} stderr={err.strip()[:120]}",
    )

    rc, out, err, _sent = _run_ime(
        "ime_test.sh", STUB_MODE="happy", STUB_FAKE_BIN=FAKE_AXROWS2_EMPTY
    )
    check(
        "ime_test.sh axrows2 零输出 ⇒ 退出非 0（不许静默通过）",
        rc != 0,
        f"rc={rc} stderr={err.strip()[:120]}",
    )

    rc, out, err, _sent = _run_ime(
        "ime_test.sh", STUB_MODE="happy", STUB_FAKE_BIN=FAKE_AXROWS2_NO_YOU
    )
    check(
        "ime_test.sh axrows2 没有「你好」⇒ 退出非 0",
        rc != 0,
        f"rc={rc} stderr={err.strip()[:120]}",
    )

    rc, out, err, _sent = _run_ime(
        "ime_test.sh", STUB_MODE="happy", STUB_FAKE_BIN=FAKE_AXROWS2_OK, STUB_OSASCRIPT_RC="1"
    )
    check(
        "ime_test.sh osascript 失败 ⇒ 退出非 0",
        rc != 0,
        f"rc={rc} stderr={err.strip()[:120]}",
    )

    # ③ ime_strict.sh
    rc, out, err, _sent = _run_ime("ime_strict.sh", STUB_MODE="happy", STUB_FAKE_BIN=FAKE_AXROWS2_OK)
    check("ime_strict.sh happy path ⇒ 退出 0", rc == 0, f"rc={rc} stderr={err.strip()[:120]}")

    # ⚠️ **残留假绿的回归测试**（2026-11-16 第三轮独立核验发现）：
    #   旧文档里已经有「你好」，而这次按键**根本没落地**
    #   ⇒ 判据必须**失败**（新建文档 ⇒ 读的是空的新文档）。
    rc, out, err, _sent = _run_ime(
        "ime_strict.sh",
        seed_docs=["你好"],
        STUB_MODE="noop",
        STUB_FAKE_BIN=FAKE_AXROWS2_OK,
    )
    check(
        "ime_strict.sh 旧文档含「你好」且按键没落地 ⇒ 退出非 0（判据要有新鲜度）",
        rc != 0,
        f"rc={rc} stderr={err.strip()[:120]}",
    )

    rc, out, err, _sent = _run_ime(
        "ime_strict.sh",
        seed_docs=["你好"],
        STUB_MODE="happy",
        STUB_FAKE_BIN=FAKE_AXROWS2_OK,
    )
    check(
        "ime_strict.sh 旧文档含「你好」但按键落地 ⇒ 退出 0",
        rc == 0,
        f"rc={rc} stderr={err.strip()[:120]}",
    )

    # ⚠️⚠️ **F-H1 的回归测试**（2026-11-16 第四轮核验）：
    #   真实 TextEdit 的 `documents` 列表按**窗口层级序** ⇒ `make new document`
    #   把新文档放在**最前（索引 1）**，而 `document (count of documents)` 读的是
    #   **最旧**那份 ⇒ 旧文档含「你好」+ 按键没落地 ⇒ 判**绿**（假绿）。
    #   ⇒ 判据必须按**名字**回读 ⇒ 本用例（stub 里新文档置前）能抓住那种回归。
    #   若把判据改回「按索引读最旧那份」⇒ 本用例会**判绿** ⇒ 用例失败 ⇒ 报红。
    rc, out, err, _sent = _run_ime(
        "ime_strict.sh",
        seed_docs=["你好"],
        STUB_MODE="noop",
        STUB_REORDER="1",
        STUB_FAKE_BIN=FAKE_AXROWS2_OK,
    )
    check(
        "ime_strict.sh 判据读最旧那份 / 读索引 ⇒ 会被本用例抓住（回归防护）",
        rc != 0,
        f"rc={rc} stderr={err.strip()[:120]}",
    )

    # ⚠️⚠️ **H1 的回归测试**（2026-11-16 第五轮独立核验）：
    #   新文档与已有文档**同名** —— 真实 TextEdit 的未命名标题由 **AppKit** 生成，
    #   「新文档名是否唯一」在本机**无法只读验证**（`sdef` 只说 `name` 是 `pnam`）。
    #   ⇒ 按名字回读会命中**多份** ⇒ 若取第一份，就是读到**旧**文档 ⇒ **假绿**。
    #   ⇒ 判据必须**响亮失败**（报「不可判定」），不猜。
    #   ⚠️ 这条用例的存在意义：让 stub **能表示**同名 ⇒ 否则守卫对这种失效模式失明。
    rc, out, err, _sent = _run_ime(
        "ime_strict.sh",
        seed_docs=["你好"],
        STUB_MODE="happy",
        STUB_DUP_NAME="1",
        STUB_FAKE_BIN=FAKE_AXROWS2_OK,
    )
    check(
        "ime_strict.sh 新旧文档同名 ⇒ 退出非 0 且 stderr 说明不可判定（不许读旧文档）",
        rc != 0 and "不可判定" in err,
        f"rc={rc} stderr={err.strip()[:160]}",
    )

    # ⚠️⚠️ **H1 的第二个用例：同名 + 层级漂移 ⇒ 读到的可能是**旧**文档**
    #   场景：新文档与旧文档**同名**；旧文档含「你好」；按键**没落地**（新文档是空的）；
    #   且窗口层级**漂移**（旧文档排到前面）。
    #   ⇒ 若脚本没有「命中数必须为 1」的断言，`text of item 1 of matches`
    #      读到的是**旧文档**的「你好」⇒ 判据**通过** ⇒ **假绿**。
    #   ⇒ 断言必须把它挡下来（报「不可判定」）⇒ 退出非 0。
    rc, out, err, _sent = _run_ime(
        "ime_strict.sh",
        seed_docs=["你好"],
        STUB_MODE="noop",
        STUB_REORDER="1",
        STUB_DUP_NAME="1",
        STUB_FAKE_BIN=FAKE_AXROWS2_OK,
    )
    check(
        "ime_strict.sh 同名 + 层级漂移 + 按键没落地 ⇒ 退出非 0（不许读到旧文档的「你好」）",
        rc != 0,
        f"rc={rc} stderr={err.strip()[:160]}",
    )

    # ⚠️ **F-L2 的回归测试**：⌘C 实际没生效 **且** 剪贴板里还留着上一次的「你好」
    #   ⇒ 判据必须**失败**（否则会把「没复制到」当成「复制到了」）。
    #   ⇒ 依赖 ime_test.sh 在 ⌘C **之前**清空剪贴板。
    rc, out, err, _sent = _run_ime(
        "ime_test.sh",
        seed_clipboard="你好",
        STUB_COPY_EFFECTIVE="0",
        STUB_MODE="happy",
        STUB_FAKE_BIN=FAKE_AXROWS2_OK,
    )
    check(
        "ime_test.sh ⌘C 没生效且剪贴板有残留 ⇒ 退出非 0（判据要有新鲜度）",
        rc != 0,
        f"rc={rc} stderr={err.strip()[:120]}",
    )

    rc, out, err, _sent = _run_ime(
        "ime_strict.sh", STUB_MODE="happy", STUB_FAKE_BIN=FAKE_AXROWS2_OK, STUB_SWIFTC_RC="1"
    )
    check(
        "ime_strict.sh 编译失败 ⇒ 退出非 0",
        rc != 0,
        f"rc={rc} stderr={err.strip()[:120]}",
    )

    rc, out, err, _sent = _run_ime(
        "ime_strict.sh", STUB_MODE="happy", STUB_FAKE_BIN=FAKE_AXROWS2_OK, STUB_OSASCRIPT_RC="1"
    )
    check(
        "ime_strict.sh osascript 失败 ⇒ 退出非 0",
        rc != 0,
        f"rc={rc} stderr={err.strip()[:120]}",
    )

    # ⚠️⚠️⚠️ **第六轮核验 M-4：置前 + 复核 + 不发按键**这条分支原先**零覆盖**。
    #   原先 stub 的 `frontmost` 恒返回 "TextEdit"
    #   ⇒ `send_key` 里「前台不是 TextEdit ⇒ 置前 ⇒ 复核 ⇒ 还是不对 ⇒ 不发按键」
    #     那条分支**结构性不可达** ⇒ 穷举 64 种 STUB_* 组合也走不到。
    # ⇒ 现在 stub 能表示「前台不是 TextEdit」⇒ 两条用例：
    #   ① 置前后都**不是** TextEdit ⇒ 退出非 0 且**一个键都没发**
    #      （⚠️ 必须断言**按键发送次数 = 0**：只看退出码的话，
    #        「没发键」与「发了键但脚本自己判失败」区分不开）
    #   ② 置前**成功** ⇒ 正常发键、判据照常通过
    rc, out, err, sent = _run_ime(
        "ime_strict.sh",
        STUB_FRONT_APP="Safari",
        STUB_ACTIVATE_FAILS="1",
        STUB_MODE="happy",
        STUB_FAKE_BIN=FAKE_AXROWS2_OK,
    )
    check(
        "ime_strict.sh 置前后台都不是 TextEdit ⇒ 退出非 0 且**一个键都没发**",
        rc != 0 and sent == 0 and "不发按键" in err,
        f"rc={rc} sent={sent} stderr={err.strip()[:160]}",
    )

    rc, out, err, sent = _run_ime(
        "ime_strict.sh",
        STUB_FRONT_APP_FLIP_AFTER_KEYS="2",
        STUB_FLIP_TO="Safari",
        STUB_MODE="happy",
        STUB_FAKE_BIN=FAKE_AXROWS2_OK,
    )
    check(
        "ime_strict.sh 中途前台漂移但置前成功 ⇒ 正常发键（5 个字母键 + 1 个空格）",
        rc == 0 and sent == 6,
        f"rc={rc} sent={sent} stderr={err.strip()[:160]}",
    )


def swift_part() -> None:
    print("▶ Swift 部分（pxdiff 的退出码 + helper 的参数校验）")
    if shutil.which("swiftc") is None:
        print("  ⚠️ 没有 swiftc ⇒ 跳过 Swift 部分（非 macOS 环境）")
        return

    with tempfile.TemporaryDirectory(prefix="cm3-swift-") as tmp:
        outdir = Path(tmp) / "bin"
        outdir.mkdir()
        r = subprocess.run(
            ["bash", str(STAGE0 / "build.sh"), str(outdir)],
            capture_output=True,
            text=True,
            timeout=900,
        )
        check("build.sh 全部 helper 编译通过", r.returncode == 0, r.stdout[-400:])

        # ① 参数缺失 / 非法 ⇒ 退出码 2（**不是** Swift trap 的 133）
        # ⚠️ **列表必须完整**（2026-11-16 第九轮核验 Low-6）：
        #   原先只列了 9 个 ⇒ `pxdiff` / `pbtool` / `restore` 的「无参数 ⇒ 2」
        #   **没有自测守护** ⇒ 将来被改坏不会有任何用例变红。
        #   ⇒ 实测这 3 个当前行为正确（rc=2 + stderr）⇒ 补进守护列表。
        for helper in [
            "raise",
            "axrows",
            "axrows2",
            "axwin",
            "axprobe",
            "winlist",
            "winshot",
            "axfields",
            "axfocus",
            "pxdiff",
            "pbtool",
            "restore",
        ]:
            exe = outdir / helper
            if not exe.exists():
                check(f"{helper} 已编译", False, "二进制不存在")
                continue
            r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
            check(
                f"{helper} 无参数 ⇒ 退出 2（不是 133）",
                r.returncode == 2 and r.stderr.strip() != "",
                f"rc={r.returncode} stderr={r.stderr.strip()[:80]}",
            )

        # ② axdump 的用法提示必须走 stderr
        axdump = outdir / "axdump"
        if axdump.exists():
            r = subprocess.run([str(axdump)], capture_output=True, text=True, timeout=60)
            check(
                "axdump 无参数 ⇒ 退出 2 且用法走 stderr",
                r.returncode == 2 and r.stderr.strip() != "" and r.stdout.strip() == "",
                f"rc={r.returncode} stdout={r.stdout.strip()[:40]!r}",
            )

        # ③ restore.swift：文件缺失 ⇒ 退出 1（不是 133），且**不写**任何偏好
        restore = outdir / "restore"
        if restore.exists():
            r = subprocess.run(
                [str(restore), "cm3-probe-key", "/nonexistent/cm3-no-such-file"],
                capture_output=True,
                text=True,
                timeout=60,
            )
            check(
                "restore 文件缺失 ⇒ 退出 1（不是 133）",
                r.returncode == 1 and r.stderr.strip() != "",
                f"rc={r.returncode} stderr={r.stderr.strip()[:80]}",
            )

        # ③′ **输入源切换 helper 的退出码必须说真话**（2026-11-16 第五轮核验 M1）：
        #   `imsrc` 原先「列表里没有」只 print 就继续往下走，最后**退出 0**
        #   ⇒ 「没找到」与「切换成功」在退出码上**无法区分** ⇒ 假绿。
        #   ⇒ 这里用**一个不存在的输入源 id** 实测（**只读路径**：找不到就不会切）。
        for helper in ["imsrc", "im"]:
            exe = outdir / helper
            if not exe.exists():
                check(f"{helper} 已编译", False, "二进制不存在")
                continue
            r = subprocess.run(
                [str(exe), "cm3-no-such-input-source-xyz"],
                capture_output=True,
                text=True,
                timeout=60,
            )
            check(
                f"{helper} 找不到输入源 ⇒ 退出 2（不是 0）",
                r.returncode == 2,
                f"rc={r.returncode} stdout={r.stdout.strip()[:80]!r}",
            )

        # ④′ **pbtool restore 的退出码 4 必须有自测守护**（第六轮核验 L-4）：
        #   manifest 里含**结构不合法**的条目（缺 `file`）⇒ 必须退出 4
        #   且失败清单走 stderr（不许走 stdout ⇒ 否则 grep 会被骗）。
        #   ⚠️⚠️ **必须用私有 pasteboard**（第三个参数）
        #   ⇒ 否则 `restore` 会 **clear 掉用户真实的剪贴板**！
        pbtool = outdir / "pbtool"
        if pbtool.exists():
            pb_name = "cm3-selftest-pasteboard"
            bad_dir = Path(tmp) / "badmanifest"
            bad_dir.mkdir()
            # 故意缺 `file` 字段 ⇒ 结构不合法
            (bad_dir / "manifest.json").write_text(
                '[{"type": "public.utf8-plain-text"}]', encoding="utf-8"
            )
            r = subprocess.run(
                [str(pbtool), "restore", str(bad_dir), pb_name],
                capture_output=True,
                text=True,
                timeout=60,
            )
            check(
                "pbtool restore manifest 结构不合法 ⇒ 退出 4 且失败清单在 stderr",
                r.returncode == 4 and "条目结构不合法" in r.stderr,
                f"rc={r.returncode} stderr={r.stderr.strip()[:120]!r}",
            )
            # ⚠️ 失败时**不许**在 stdout 出现「restore ok」（那句话在失败时是假的）
            check(
                "pbtool restore 失败 ⇒ stdout 里**没有**「restore ok」",
                "restore ok" not in r.stdout,
                f"stdout={r.stdout.strip()[:120]!r}",
            )

            # 正向路径：合法 manifest ⇒ 退出 0 且 stdout 有「restore ok」
            good_dir = Path(tmp) / "goodmanifest"
            good_dir.mkdir()
            (good_dir / "item.txt").write_text("hello", encoding="utf-8")
            (good_dir / "manifest.json").write_text(
                '[{"type": "public.utf8-plain-text", "file": "item.txt"}]', encoding="utf-8"
            )
            r = subprocess.run(
                [str(pbtool), "restore", str(good_dir), pb_name],
                capture_output=True,
                text=True,
                timeout=60,
            )
            check(
                "pbtool restore 合法 manifest ⇒ 退出 0 且 stdout 有「restore ok」",
                r.returncode == 0 and "restore ok" in r.stdout,
                f"rc={r.returncode} stdout={r.stdout.strip()[:120]!r} stderr={r.stderr.strip()[:80]!r}",
            )

        # ④ pxdiff：失败路径必须退出 1 且说明走 stderr；成功路径退出 0
        pxdiff = outdir / "pxdiff"
        if not pxdiff.exists():
            check("pxdiff 已编译", False, "二进制不存在")
            return

        img_dir = Path(tmp) / "imgs"
        img_dir.mkdir()
        gray = img_dir / "gray.png"
        rgba = img_dir / "rgba.png"
        small = img_dir / "small.png"
        notimg = img_dir / "notimage.txt"
        _write_png(gray, 16, 16, "L")
        _write_png(rgba, 16, 16, "RGBA")
        _write_png(small, 8, 8, "L")
        notimg.write_text("not an image", encoding="utf-8")

        cases = [
            ("pxdiff 缺文件 ⇒ 退出 1 + stderr", [str(pxdiff), str(img_dir / "nope.png"), str(gray)], 1),
            ("pxdiff 非图片 ⇒ 退出 1 + stderr", [str(pxdiff), str(notimg), str(gray)], 1),
            ("pxdiff 位深不同 ⇒ 退出 1 + stderr", [str(pxdiff), str(gray), str(rgba)], 1),
            ("pxdiff 尺寸不同 ⇒ 退出 1 + stderr", [str(pxdiff), str(gray), str(small)], 1),
            ("pxdiff 同图 ⇒ 退出 0", [str(pxdiff), str(gray), str(gray)], 0),
        ]
        for name, argv, expect in cases:
            r = subprocess.run(argv, capture_output=True, text=True, timeout=60)
            ok = r.returncode == expect
            if expect != 0:
                ok = ok and r.stderr.strip() != ""
            else:
                ok = ok and r.stdout.strip() != ""
            check(name, ok, f"rc={r.returncode} stderr={r.stderr.strip()[:80]}")


def _write_png(path: Path, w: int, h: int, mode: str) -> None:
    """造一张最小 PNG（不依赖 PIL ⇒ 任何环境都能跑）。"""
    import struct
    import zlib

    if mode == "L":
        channels, raw = 1, bytes([0] * (w * h))
    else:
        channels, raw = 4, bytes([0] * (w * h * 4))
    stride = w * channels
    scan = b"".join(b"\x00" + raw[y * stride : (y + 1) * stride] for y in range(h))
    color_type = 0 if channels == 1 else 6

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, color_type, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(scan, 9))
    png += chunk(b"IEND", b"")
    path.write_bytes(png)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--shell-only",
        action="store_true",
        help="只跑 shell 部分（跳过需要 swiftc 的 Swift 部分）",
    )
    args = ap.parse_args()

    stub_part()
    shell_part()
    if not args.shell_only:
        swift_part()

    failed = [n for n, ok, _ in _results if not ok]
    print()
    print(f"共 {len(_results)} 项检查，失败 {len(failed)} 项")
    if failed:
        for n in failed:
            print("  ❌ " + n)
        return 1
    if args.shell_only or shutil.which("swiftc") is None:
        # ⚠️ **不许说「全部通过」** —— Swift 部分没跑（2026-11-16 第四轮核验 F-L4：
        #   这正是本仓反复禁止的「退出码/总结语说谎」同型问题）。
        print("✅ 已跑的部分全部通过（shell 部分）；Swift 部分**未跑**，不算「全部通过」")
        return 0
    print("✅ 全部通过：失败路径的退出码与原因都诚实")
    return 0


if __name__ == "__main__":
    sys.exit(main())
