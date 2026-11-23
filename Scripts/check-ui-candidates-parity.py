#!/usr/bin/env python3
"""两个 UI 候选的「**同一条链路、同一份输出**」对比（阶段 1 B 线第 3 步的完成判据）。

⚠️ **这个脚本比对的是什么**（口径必须说清，否则会被误读成「两个 UI 看起来一样」）：
   · 两个候选跑**同一条链路**（命令 → 单写者 → 快照 → 会话 → 视图 → **各自的渲染结构**）
     与**同一条输入序列**（bridge 的 standard_trace）⇒ 状态转移必然一致。
   · 比对分**两层**：
     ① **状态层**：两边各自产出的**视图 JSON** 逐字节比对（bridge 的 `to_json`，字段序固定）
        ⇒ 抓「两个候选到达的**状态**不同」。
     ② **渲染层**：两边**各自的渲染结构**导出的**规范化文本**逐字节比对
        ⇒ 抓「同一个视图，两个候选映射成自己的东西时出现差异」
        （漏字段 / 选中态算错 / 顺序不同 / 截断不同）。
   · **抓不到**：某个候选内部「结构对了但画错了」（HTML/CSS 层面的视觉差异）
     ⇒ 那是 G1-2 的**人工并排样稿**环节的事，本脚本不冒充。

⚠️ **「没跑成」不等于「跑成了」**（第三十五轮收尾独立核验 Low-1 实测）：
   候选二进制缺失时**默认失败**（退出码 **3**）⇒ 不是「SKIP 但绿」
   ⇒ 唯一例外是**显式**设 `CM3_ALLOW_SKIP=1`（必须写在 job 配置里 ⇒ 看得见）。

⚠️ **反向对照（证明比对逻辑有牙齿）**：
   脚本在真实比对之后，**故意**把一边的输出改坏（改的是内容，不保证只改一个字节）
   ⇒ 然后**真的再跑一遍比对逻辑** ⇒ 必须**报出差异**
   ⇒ 否则「永远相等」只能说明脚本没在比。
   ⚠️ **第三十五轮修法**：原版只「确认字符串变了」就宣布「反向对照有效」
     ⇒ 那是**自证**（比对逻辑本身**从未被执行**）
     ⇒ 现已改成**真的执行比对逻辑**并要求它报出差异。
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAND = os.path.join(ROOT, "apps", "ui-candidates")
TOKENS_CSS = os.path.join(ROOT, "design", "tokens.css")

SLINT_BIN = "clipmem-slint"
TAURI_BIN = "clipmem-tauri"

# ⚠️ **不能锚定行首**（tokens.css 里声明是缩进的）⇒ 也不能逐行匹配
#   （一行有多个声明 ⇒ 逐行会漏）⇒ 与 Rust 侧 parse_vars 同口径：**全文扫声明对**
TOKEN_NAME_RE = re.compile(r"(--[a-z0-9-]+)\s*:\s*([^;]+);")
COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)


def find_binary(name: str, env_var: str) -> str:
    override = os.environ.get(env_var)
    if override:
        # ⚠️ 覆盖路径**也要验存在** ⇒ 路径写错时报「缺二进制」而不是崩在 subprocess
        if os.path.isfile(override) and os.access(override, os.X_OK):
            return override
        return ""
    for candidate in (
        os.path.join(CAND, "target", "debug", name),
        os.path.join(CAND, "target", "release", name),
    ):
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return ""


def run(cmd: list[str]) -> tuple[int, str, str]:
    # ⚠️ **必须带超时** —— 候选若落进 GUI 模式会**永远不退出**
    #   （第一版没带超时 ⇒ 对比脚本整个挂住 ⇒ CI 上就是一轮红）
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return 124, "", "子进程 60 秒未退出（可能落进了 GUI 模式）"
    return proc.returncode, proc.stdout, proc.stderr


def parse_tokens_css(path: str) -> dict[str, str]:
    """从 tokens.css 现解析（**独立于两个候选** ⇒ 才有外部锚点）。"""
    text = open(path, encoding="utf-8").read()
    # 注释里可能有看起来像声明的东西 ⇒ 先剥掉
    text = COMMENT_RE.sub(" ", text)
    start = text.find(":root {")
    if start < 0:
        raise ValueError("tokens.css 里找不到 :root 块")
    # ⚠️ depth 必须从 **1** 开始（我们已经站在 `:root {` 的**里面**了）
    #   ⇒ 第一版写成 0 ⇒ 永远等不到 depth==0 ⇒ 一路扫到文件末尾
    #   ⇒ **深色块的值把浅色块的值盖掉了**（实测：26 个颜色角色值不符）
    depth = 1
    i = text.index("{", start)
    j = i + 1
    while j < len(text):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                break
        j += 1
    body = text[i + 1 : j]
    out: dict[str, str] = {}
    for name, value in TOKEN_NAME_RE.findall(body):
        out[name] = value.strip()
    return out


def parse_token_dump(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip() or "=" not in line:
            continue
        name, _, value = line.partition("=")
        out[name.strip()] = value.strip()
    return out


def compare_text(a: str, b: str) -> list[str]:
    """**逐行**比对两份文本 ⇒ 返回差异描述列表（空列表 = 一致）。

    ⚠️ **反向对照与真实比对走的是同一个函数**
      ⇒ 反向对照才是「比对逻辑真的被执行过」的证据（第三十五轮修法）。
    """
    la = a.splitlines()
    lb = b.splitlines()
    diffs: list[str] = []
    for index in range(max(len(la), len(lb))):
        x = la[index] if index < len(la) else "<缺这一行>"
        y = lb[index] if index < len(lb) else "<缺这一行>"
        if x != y:
            diffs.append(f"第 {index + 1} 行不同：\n  slint: {x}\n  tauri: {y}")
    return diffs


def break_it(text: str) -> str:
    """故意把文本改坏（用于反向对照）。

    ⚠️ **「改坏」≠「改一个字节」**（第三十五轮独立核验 L-4 实测）：
      实际改法有三种，**改的字符数与改的行数都不一样**：
      ① 在 "count=" 后插入 **2 个字符**（"count=" → "count=0#"）；
      ② 把 '"rows"' 改成 '"rowsX"'（插入 **1 个字符**，长度也变）；
      ③ 兜底：整段**追加 1 个字符**（text + "x" ⇒ **多出一行**）。
      ⇒ 文档里写「改坏一个字节」是**不准确**的描述 ⇒ 这里如实写清三种改法。
    """
    broken = text.replace("count=", "count=0#", 1)
    if broken == text:
        broken = text.replace('"rows"', '"rowsX"', 1)
    if broken == text:
        broken = text + "x"
    return broken


def main() -> int:
    slint_bin = find_binary(SLINT_BIN, "CM3_SLINT_BIN")
    tauri_bin = find_binary(TAURI_BIN, "CM3_TAURI_BIN")
    missing = [n for n, p in ((SLINT_BIN, slint_bin), (TAURI_BIN, tauri_bin)) if not p]
    if missing:
        # ⚠️ **「SKIP」不是「通过」**（第三十五轮收尾独立核验 Low-1 实测）：
        #   原版在这里 `return 0` ⇒ **退出码 0 = 绿**，可实际上**一个断言都没跑**。
        #   ⇒ 一旦按 §8 第 1 条补上候选的 CI job，那一步若 build 失败或被缓存跳过
        #   ⇒ 整个 job 就会「全绿」，而两个候选**一次都没被比对过**。
        # ⇒ 现在：**默认失败**（退出码 3 = 「没跑成」，不是「跑成了」）。
        # ⇒ 唯一的例外是**显式**环境变量 `CM3_ALLOW_SKIP=1`
        #   （必须写在 job 配置里 ⇒ 看得见 ⇒ 不会悄悄放行）。
        message = (
            "候选二进制不存在（" + ", ".join(missing) + "）"
            "⇒ 先在 apps/ui-candidates 下 cargo build。"
        )
        if os.environ.get("CM3_ALLOW_SKIP") == "1":
            print("SKIP（**显式放行** CM3_ALLOW_SKIP=1）: " + message)
            print("⚠️ 本次**一个断言都没跑** ⇒ 不得当作「对比通过」。")
            return 0
        print("FAIL: " + message)
        print("   ⇒ 这是「**没跑成**」，不是「跑成了」⇒ 退出码 3（不是 0）")
        print("   ⇒ 若确实要在无二进制的环境里跳过，须显式设 CM3_ALLOW_SKIP=1。")
        return 3

    problems: list[str] = []

    # —— 1. 状态层：视图 JSON 逐字节比对 ——
    #   ⚠️ **为什么必须有这一层**（第三十五轮实测抓到的真 bug）：
    #     规范化文本只覆盖**渲染层** ⇒ 两个候选**渲染前**的状态若不同，它**抓不到**
    #     （实测：Tauri 的 `--gui` 没跑 trace ⇒ 窗口停在初始态；Slint 停在轨迹终态）
    #   ⇒ 状态层必须**单独**比一次。
    rc_s, json_s, err_s = run([slint_bin, "--dump-json"])
    rc_t, json_t, err_t = run([tauri_bin, "--dump-json"])
    if rc_s != 0:
        problems.append(f"slint --dump-json 退出码 {rc_s}：{err_s.strip()}")
    if rc_t != 0:
        problems.append(f"tauri --dump-json 退出码 {rc_t}：{err_t.strip()}")
    if not problems:
        diffs = compare_text(json_s, json_t)
        if diffs:
            problems.append("两候选的**视图 JSON** 不一致（状态层不同）：\n" + diffs[0])
        else:
            print(
                f"OK: 两候选的视图 JSON 一致（状态层相同，"
                f"{len(json_s.encode('utf-8'))} 字节 / {len(json_s)} 字符）"
            )

    # —— 2. 渲染层：规范化文本逐字节比对 ——
    #   ⚠️ **两个候选用同一个参数名**（`--dump`）⇒「形状一致」这句话**被脚本实际执行**，
    #     而不是只写在文档里。
    rc_s, out_s, err_s = run([slint_bin, "--dump"])
    rc_t, out_t, err_t = run([tauri_bin, "--dump"])
    if rc_s != 0:
        problems.append(f"slint --dump 退出码 {rc_s}：{err_s.strip()}")
    if rc_t != 0:
        problems.append(f"tauri --dump 退出码 {rc_t}：{err_t.strip()}")
    if not problems:
        diffs = compare_text(out_s, out_t)
        if diffs:
            problems.append("两候选的规范化文本**不一致**：\n" + diffs[0])
        else:
            print(f"OK: 两候选规范化文本一致（{len(out_s.splitlines())} 行）")

    # —— 2b. 渲染层（**预览打开态**）——
    #   ⚠️ **为什么必须多这一层**：标准 trace 的终态是**预览已关**（Esc 递进把它关掉了）
    #     ⇒ 只比终态的话，第三十八轮新增的 §preview_preview= 那行**永远是 -**
    #     ⇒ 那一行**根本没被比到** ⇒ 判据没有牙齿。
    #   ⇒ 两个候选都有 --preview-open ⇒ 在**预览打开**的状态下再比一次。
    rc_s, out_sp, err_s = run([slint_bin, "--dump", "--preview-open"])
    rc_t, out_tp, err_t = run([tauri_bin, "--dump", "--preview-open"])
    if rc_s != 0:
        problems.append(f"slint --dump --preview-open 退出码 {rc_s}：{err_s.strip()}")
    if rc_t != 0:
        problems.append(f"tauri --dump --preview-open 退出码 {rc_t}：{err_t.strip()}")
    if not problems:
        diffs = compare_text(out_sp, out_tp)
        if diffs:
            problems.append(
                "两候选在**预览打开态**的规范化文本不一致：" + chr(10) + diffs[0]
            )
        else:
            print(
                f"OK: 两候选在预览打开态的规范化文本一致（{len(out_sp.splitlines())} 行）"
            )
        # ⚠️ **判据自身要有牙齿**：这一层必须真的比到了**内容**（不是两边的 -）
        #   ⇒ 若两边都是 -，说明「预览打开」没生效 ⇒ 这一层等于没跑
        if "preview_preview=-" in out_sp:
            problems.append(
                "预览打开态里 §preview_preview= 仍是 `-` ⇒ 这一层**没比到内容**"
                "（判据没牙齿）"
            )

    # —— 3. 反向对照（**真的再跑一遍比对逻辑**）——
    #   ⚠️ 第三十五轮修法：原版只「确认字符串变了」就宣布有效 ⇒ **比对逻辑从未被执行**
    #   ⇒ 现在要求：**改坏一边后，比对逻辑必须报出差异**。
    if not problems:
        for label, good, other in (
            ("状态层", json_s, json_t),
            ("渲染层", out_s, out_t),
            ("预览打开态", out_sp, out_tp),
        ):
            broken = break_it(other)
            if broken == other:
                problems.append(f"反向对照（{label}）无法构造坏样本 ⇒ 比对逻辑可疑")
                continue
            diffs = compare_text(good, broken)
            if not diffs:
                problems.append(
                    f"反向对照（{label}）**无效**：把一边改坏后，比对逻辑**没有**报出差异"
                )
            else:
                print(f"OK: 反向对照（{label}）有效（改坏一边后比对逻辑报出差异）")

    # —— 4. 令牌值比对（两个候选 vs tokens.css 现解析）——
    rc_s, out_s, _ = run([slint_bin, "--tokens"])
    rc_t, out_t, _ = run([tauri_bin, "--tokens"])
    if rc_s != 0 or rc_t != 0:
        problems.append(f"--tokens 退出码 slint={rc_s} tauri={rc_t}")
    else:
        expected = parse_tokens_css(TOKENS_CSS)
        for label, dumped in (("slint", out_s), ("tauri", out_t)):
            got = parse_token_dump(dumped)
            if got != expected:
                only_expected = sorted(set(expected) - set(got))
                only_got = sorted(set(got) - set(expected))
                differing = sorted(k for k in set(expected) & set(got) if expected[k] != got[k])
                problems.append(
                    f"{label} 的令牌与 tokens.css 不一致 —— "
                    f"缺 [{', '.join(only_expected)}] 多 [{', '.join(only_got)}] "
                    f"值不同 [{', '.join(differing)}]"
                )
            else:
                print(f"OK: {label} 的令牌与 tokens.css 逐项一致（{len(expected)} 个角色）")

    if problems:
        for p in problems:
            print(f"FAIL: {p}")
        return 1
    print("PASS: 两个 UI 候选同链路、同状态、同令牌、同输出")
    return 0


if __name__ == "__main__":
    sys.exit(main())
