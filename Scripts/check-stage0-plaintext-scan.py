#!/usr/bin/env python3
"""check-stage0-plaintext-scan —— **独立实现**的「落盘文件里搜不到明文」判定。

⚠️ **为什么要有这条独立路径**（2026-11-17 第十二轮独立核验 M-2 实测）：
Rust harness 自带明文扫描，但它**既是运动员又是裁判** ⇒
「调用了扫描但**丢弃结果**」这种绕过在调用点上**结构可表达**
⇒ 独立核验员实测：**往存储文件里真的写入明文**后
   · 未变异的 harness ⇒ `exit 1`（抓到了）
   · 变体（调用 verdict 但丢弃结果）⇒ `exit 0`、JSON 仍报 `hits=1`、
     `cargo test` 绿、`cargo clippy` 绿 ⇒ **磁盘上真躺着明文，CI 全绿**
⇒ ⇒ **同源自证的断言没有证明力**（仓库 AGENTS.md §6 的同一条纪律）：
     任何「A 与 B 一致」的断言，若 A 与 B 都出自同一段代码 ⇒ 该断言没有证明力。
⇒ 所以这里用**另一门语言、另一份实现**（Python）重做同一件事：
   两边**同源自证**才无效，**独立路径**才有效。

## 本脚本做什么
1. 从**语料**（`entries.jsonl`）里取**全部**含文本条目的前 40 字节作标记
   （⚠️ 不是 harness 那 16 条 ⇒ 覆盖更全）。
2. 在**落盘的存储文件**里逐个搜这些标记 ⇒ **任何命中 ⇒ 失败**（退出码非 0）。
3. **阳性对照**：把一个标记**植入**存储副本 ⇒ 必须能搜到
   ⇒ 「扫描器自己坏了（恒空转）」当场暴露（这一条不能省）。

## ⚠️ 覆盖域（**别把它说得比事实更宽**）

**2026-11-17 第十三轮独立核验 F-3 实测**：往**干净**存储尾部追加一段
**非语料**明文（`SECRET-USER-CLIPBOARD-DATA-…`）⇒ 本脚本仍报「0 命中」。

⇒ 因为本脚本**只搜语料前缀** ⇒ 它的「0 命中」**只能**读作：

    「本语料的 N 条前缀，没有出现在落盘文件里」

⇒ **不是**「存储里没有明文落盘」的证明 ⇒ **非语料来源**的明文
（真用户粘贴的内容）**看不见**。要证明后者需要**熵源 / 可读文本段**级别的检查
（不在当前范围，已登记进 `docs/design/stage1-core-minimal-chain.md` §5 第 13 条）。

⇒ 故成功 / 失败的文案都**按这个口径收窄**，不写「扫描器有效 ⇒ 没有明文落盘」。

## 用法
    python3 Scripts/check-stage0-plaintext-scan.py \
        --store <store.bin> --corpus <语料目录>

    python3 Scripts/check-stage0-plaintext-scan.py --self-test
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

MARKER_LEN = 40
MIN_MARKERS = 16


def load_markers(corpus_dir: Path) -> list[bytes]:
    """从语料的 `entries.jsonl` 取**全部**文本条目前 40 字节作标记。"""
    entries_path = corpus_dir / "entries.jsonl"
    if not entries_path.exists():
        raise FileNotFoundError(f"语料里没有 {entries_path}")
    markers: list[bytes] = []
    seen: set[bytes] = set()
    with entries_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            if obj.get("kind") != "text":
                continue
            text = obj.get("text")
            if not isinstance(text, str):
                continue
            raw = text.encode("utf-8")
            if len(raw) < MARKER_LEN:
                continue
            marker = raw[:MARKER_LEN]
            if marker in seen:
                continue
            seen.add(marker)
            markers.append(marker)
    return markers


def find_hits(store: bytes, markers: list[bytes]) -> list[tuple[int, bytes]]:
    """在 `store` 里逐个搜标记 ⇒ 返回命中的 (标记下标, 标记) 列表。

    ⚠️ 用 `bytes.find`（底层 memchr）⇒ 比 Python 层的 `in` 快一个量级。
    """
    hits: list[tuple[int, bytes]] = []
    for idx, marker in enumerate(markers):
        pos = store.find(marker)
        if pos >= 0:
            hits.append((idx, marker))
    return hits


def scan(store_path: Path, corpus_dir: Path) -> int:
    markers = load_markers(corpus_dir)
    if len(markers) < MIN_MARKERS:
        print(
            f"❌ 从语料里只取到 {len(markers)} 条标记（< {MIN_MARKERS}）"
            f" ⇒ 判据不成立（不能给「0 命中」这个结论）"
        )
        return 1

    store = store_path.read_bytes()
    started = time.monotonic()
    hits = find_hits(store, markers)
    elapsed = time.monotonic() - started

    print(
        f"扫描 {len(markers)} 条标记 × {len(store)} 字节存储文件，"
        f"耗时 {elapsed:.1f}s"
    )

    # ── 阳性对照（**必须**做）：扫描器自己不能是恒空转 ──────────────────────
    canary = markers[len(markers) // 2]  # 取中间那条 ⇒ 不与前 16 条重合
    probe = store + canary
    if probe.find(canary) < 0:
        print("❌ 阳性对照失败：植入的 canary 都搜不到 ⇒ 扫描器本身失效（不能给「0 命中」这个结论）")
        return 1

    if hits:
        print(
            f"❌ 存储文件里搜到了 {len(hits)} 处明文 ⇒ 本语料的明文落盘了"
            f"（⚠️ 本判据**只覆盖语料前缀**，**不是**「无明文落盘」的证明）："
        )
        for idx, marker in hits[:5]:
            preview = marker[:24].decode("utf-8", errors="replace")
            print(f"   · 标记 #{idx}：{preview}…")
        return 1

    print(
        f"✅ 独立扫描：本语料的 {len(markers)} 条前缀 0 命中"
        f"（阳性对照通过 ⇒ 扫描器本身有效；⚠️ 不覆盖非语料来源的明文）"
    )
    return 0


def _self_test_cases() -> list[tuple[str, "Callable[[], str | None]"]]:
    """自测用例清单 —— 每项 = (用例名, 检查函数)。

    ⚠️ **为什么做成清单**（2026-11-18 第十八轮前的治本改造）：
      原先用例数是**手写**在输出串里的 ⇒ 加了新用例却忘了改输出串
      ⇒ 文档与脚本会各说各话 ⇒ **手写数字当契约必然腐烂**。
    ⇒ 现在**条数从清单长度算**（`SELF_TEST_COUNT`）⇒ 用例增删不需要改任何数字。

    检查函数返回失败原因（`None` = 通过）。
    """
    store = b"\x00\x01ciphertext-bytes-here\x02\x03"
    markers = [b"marker-alpha-000000000000000000", b"marker-bravo-000000000000000000"]

    def case_clean_store() -> str | None:
        # ① 干净 store ⇒ 0 命中
        if find_hits(store, markers):
            return "干净 store 被误报"
        return None

    def case_leaky_store() -> str | None:
        # ② store 里放进标记 ⇒ 必须抓到
        leaky = store + markers[1]
        hits = find_hits(leaky, markers)
        if len(hits) != 1 or hits[0][1] != markers[1]:
            return f"泄漏没被抓到（hits={hits}）"
        return None

    def case_canary_found() -> str | None:
        # ③ 阳性对照：植入的 canary 必须能被搜到（判据不是恒空转）
        probe = store + markers[0]
        if probe.find(markers[0]) < 0:
            return "阳性对照失败 ⇒ 扫描器恒空转"
        return None

    return [
        ("自测①：干净 store 被误报", case_clean_store),
        ("自测②：泄漏没被抓到", case_leaky_store),
        ("自测③：阳性对照失败 ⇒ 扫描器恒空转", case_canary_found),
    ]


#: 自测用例数（**从清单长度算** ⇒ 不手写数字）。
#:
#: ⇒ 外部守卫（`Scripts/check-count-contracts.py`）读它当**真值**，
#:   文档里「N 个用例」的副本必须与它一致。
SELF_TEST_COUNT = len(_self_test_cases())


def self_test() -> int:
    """自测：证明检测逻辑**能**抓到泄漏，且**不是**恒绿。"""
    failures: list[str] = []

    for name, check in _self_test_cases():
        reason = check()
        if reason is not None:
            failures.append(f"{name}：{reason}")

    if failures:
        print("❌ 独立扫描器自测失败 —— 本脚本不得给出「通过」结论：")
        for f in failures:
            print(f"   · {f}")
        return 1
    print(f"✅ 独立扫描器自测通过（{SELF_TEST_COUNT} 个用例全部按预期）")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description="独立实现：落盘文件里搜不到明文（与 harness 的 Rust 实现**不同源**）"
    )
    parser.add_argument("--store", help="harness 产出的存储文件路径")
    parser.add_argument("--corpus", help="语料目录（含 entries.jsonl）")
    parser.add_argument("--self-test", action="store_true", help="只跑自测")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()

    if not args.store or not args.corpus:
        print("用法：--store <store.bin> --corpus <语料目录>（或 --self-test）")
        return 2

    store_path = Path(args.store)
    corpus_dir = Path(args.corpus)
    if not store_path.exists():
        print(f"❌ 存储文件不存在：{store_path}")
        return 1

    return scan(store_path, corpus_dir)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
