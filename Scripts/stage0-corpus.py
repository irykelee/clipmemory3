#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ClipMemory 3.0 · 阶段 0 性能语料生成器 / 校验器（G0-6）。

为什么需要它
------------
总纲 §7 G0-6 要求「性能基线含硬件、OS、构建配置与原始数据，**后续候选可复现**」，
§11 的性能预算表要求「**同一基准语料**」，§14 要求每份报告含「**测试语料 hash、
条目数、图片总量**」。

⚠️ **手写数字当契约必然腐烂** ⇒ 语料的 hash 必须是**机器可校验**的，
不能只写在文档里当人读副本。本脚本提供 `verify` 子命令：
重新生成一遍并与入库的 `files.sha256` / `manifest.json` 逐文件比对，
不一致即报红并指出**是哪个文件**漂移。

确定性是怎么保证的（这些点决定了 hash 能不能当契约）
------------------------------------------------------
1. **不用 `random`**：Python 的 `random` 实现细节在版本间可能变。
   本脚本自带 SplitMix64（`Rng`），纯整数运算 ⇒ 任何语言/版本都能复现同一序列。
2. **PNG 不用 `zlib.compress`**：`zlib.compress` 的输出依赖 deflate 实现
   （**zlib-ng 与 zlib 的输出不同**）⇒ 同一份输入在不同机器上可能得到不同字节。
   本脚本自己写 **stored（未压缩）deflate 块** + 自算 CRC32/Adler32
   ⇒ 输出由 PNG 规范完全决定，**跨平台、跨 zlib 实现字节一致**。
   代价：图片**不压缩**，语料体积大于真实 PNG —— 对性能语料这是**特性**
   （字节体积确定，不依赖编码器行为）。
3. **JSON 用固定参数**：`ensure_ascii=True` + `sort_keys=True` + 固定分隔符
   ⇒ 输出为纯 ASCII，与 Python 版本无关。
4. **路径用 `/` 分隔、排序固定**；文件写入显式 `utf-8` + `\n`。

用法
----
    # 生成（写入 out 目录）
    python3 Scripts/stage0-corpus.py generate --out fixtures/perf-10k/out

    # 校验：重新生成并与入库的 manifest/files.sha256 比对（CI 用这个）
    python3 Scripts/stage0-corpus.py verify \
        --manifest fixtures/perf-10k/manifest.json \
        --files    fixtures/perf-10k/files.sha256
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import struct
import sys
import tempfile
import zlib
from pathlib import Path

GENERATOR = "Scripts/stage0-corpus.py"
GENERATOR_VERSION = 1
SCHEMA = "clipmemory3.perf-corpus/1"

DEFAULT_ENTRIES = 10000
DEFAULT_SEED = "clipmemory3-perf-10k-v1"

# 图片尺寸分布（权重之和 = 1000）：与 1000 张图片配对。
# 刻意覆盖「小图为主 + 少量大图」的真实剪贴板形态。
IMAGE_SIZES = (
    (64, 64, 970),
    (256, 256, 25),
    (512, 512, 4),
    (1024, 1024, 1),
)

# 文本语料用的固定词表（多语种 + 少量 emoji + URL 形态）。
# 固定词表是确定性的前提之一 —— 不可从系统词典/网络取。
WORDS = (
    # 中文
    "剪贴板", "历史", "搜索", "标签", "收藏", "回收站", "备份", "设置",
    "隐私", "模式", "暂停", "捕获", "粘贴", "快捷键", "窗口", "主题",
    "笔记", "代码片段", "链接", "文件", "路径", "终端", "日志", "报告",
    # 日本語
    "クリップボード", "履歴", "検索", "タグ", "icha", "メモ", "設定",
    "プライバシー", "貼り付け", "ショートカット", "ウィンドウ",
    # English
    "clipboard", "history", "search", "tag", "snippet", "note", "settings",
    "privacy", "pause", "capture", "paste", "shortcut", "window", "theme",
    "benchmark", "corpus", "manifest", "deterministic", "latency",
    # Español / Français（多语种样本）
    "portapapeles", "historial", "buscar", "ajustes", "privacidad",
    "presse-papiers", "historique", "rechercher", "paramètres", "confidentialité",
    # 符号与形态
    "https://example.com/docs?a=1&b=2", "user@example.com",
    "/Users/example/Documents/report.pdf", "fn() -> Result<(), Error>",
    "🎯", "✅", "🔒", "📋", "⚡️",
)

# 长文本尾部：每 N 条文本里有一条特别长（大文本 / 大段粘贴形态）
#
# ⚠️ `LONG_TAIL_EVERY` 必须与 `DUPLICATE_EVERY` **互质**。
#   否则长文本条目会系统性地落在重复条目上（重复逻辑把文本覆盖成前一条）
#   ⇒ 「长文本条目」这个统计项会**说谎**（本轮初版就踩了：500 是 50 的倍数
#   ⇒ 20 条长文本全被覆盖，manifest 记 20 而实际只剩 1 条）。
LONG_TAIL_EVERY = 499  # 素数 ⇒ 与 50 互质
LONG_TAIL_MIN_WORDS = 200
LONG_TAIL_SPREAD = 800

# 重复条目比例（真实剪贴板历史里同一内容会被反复复制）
DUPLICATE_EVERY = 50  # 每 50 条里 1 条 = 前一条的重复

# 图片条目在历史里的分布：每 IMAGE_EVERY 条里 1 条是图片（10%），
# **交错**排布而不是「先全部文本、再全部图片」⇒ 索引局部性与真实历史一致。
IMAGE_EVERY = 10

# 语言标签（固定表 ⇒ 确定性）
LANGS = ("zh-Hans", "ja", "en", "es", "fr")


class Rng:
    """SplitMix64 —— 纯整数运算，跨语言/跨版本可复现。"""

    MASK = (1 << 64) - 1

    def __init__(self, seed: str) -> None:
        digest = hashlib.sha256(seed.encode("utf-8")).digest()
        self._s = int.from_bytes(digest[:8], "big")

    def next_u64(self) -> int:
        self._s = (self._s + 0x9E3779B97F4A7C15) & self.MASK
        z = self._s
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & self.MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & self.MASK
        return (z ^ (z >> 31)) & self.MASK

    def below(self, n: int) -> int:
        if n <= 0:
            raise ValueError("n must be positive")
        return self.next_u64() % n


def zlib_stored(data: bytes) -> bytes:
    """把字节流包成 zlib 流，但 deflate 部分只用 **stored（未压缩）块**。

    ⇒ 输出只由输入长度决定，**不依赖 deflate 实现**（zlib / zlib-ng / 不同版本
    的压缩结果可能不同 ⇒ 用它们会让「语料 hash」变成假契约）。
    """
    out = bytearray(b"\x78\x01")  # CMF=0x78(CM=8,CINFO=7) FLG=0x01(FCHECK 使 0x7801%31==0)
    i = 0
    n = len(data)
    if n == 0:
        out += b"\x01\x00\x00\xff\xff"
    while i < n:
        chunk = data[i : i + 65535]
        i += len(chunk)
        final = 1 if i >= n else 0
        out.append(final)  # BFINAL(1 bit) + BTYPE=00(stored) ⇒ 0x01 / 0x00
        out += struct.pack("<HH", len(chunk), len(chunk) ^ 0xFFFF)
        out += chunk
    out += struct.pack(">I", zlib.adler32(data) & 0xFFFFFFFF)
    return bytes(out)


def png_chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def make_png(width: int, height: int, pixels: bytes) -> bytes:
    """把 RGBA8 像素打包成 PNG（filter 0 + stored deflate ⇒ 字节确定）。"""
    if len(pixels) != width * height * 4:
        raise ValueError("pixel buffer size mismatch")
    stride = width * 4
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filter type 0 (None) —— 不做启发式滤波
        raw += pixels[y * stride : (y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)  # 8bit RGBA
    return (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", ihdr)
        + png_chunk(b"IDAT", zlib_stored(bytes(raw)))
        + png_chunk(b"IEND", b"")
    )


def make_pixels(rng: Rng, width: int, height: int) -> bytes:
    """生成确定性像素：4 条水平色带（纯 bytes 拼接，不做逐像素 Python 循环）。"""
    bands = []
    for b in range(4):
        y0 = b * height // 4
        y1 = (b + 1) * height // 4
        if y1 <= y0:
            continue
        color = bytes(
            (rng.below(256), rng.below(256), rng.below(256), 255)
        )
        bands.append((color * width) * (y1 - y0))
    return b"".join(bands)


def build_corpus(entries: int, seed: str):
    """生成语料内容。

    返回 (files: dict[relpath -> bytes], stats: dict)。

    随机数消耗：文本条目消耗 8 次，图片条目消耗 8 次 + `make_pixels` 的 12 次
    ⇒ 消耗条数**只取决于该条是文本还是图片**，**不随语料总规模变化**
    ⇒ 「前 N 条的取值不随规模改变」这个性质成立（已实测）。
    """
    rng = Rng(seed)
    draws_per_entry = 8
    # 图片条目数：每 IMAGE_EVERY 条里 1 条 ⇒ 与 IMAGE_EVERY 一致
    image_count = entries // IMAGE_EVERY
    text_count = entries - image_count

    # 图片尺寸按权重展开成一张确定性的尺寸表
    size_table = []
    for w, h, weight in IMAGE_SIZES:
        size_table.extend([(w, h)] * weight)
    if len(size_table) < image_count:
        raise ValueError(
            "IMAGE_SIZES 权重合计 %d < 需要的图片数 %d" % (len(size_table), image_count)
        )

    files: dict[str, bytes] = {}
    lines: list[str] = []
    text_payloads: list[str] = []
    image_bytes_total = 0
    text_bytes_total = 0
    prev_text = ""

    for i in range(entries):
        r = [rng.next_u64() for _ in range(draws_per_entry)]
        created_at = 1700000000 + i * 37  # 确定性时间戳（不是真实时间）
        is_image = (i % IMAGE_EVERY) == (IMAGE_EVERY - 1)
        img_index = i // IMAGE_EVERY

        if not is_image:
            # ⚠️ **重复判定必须在长文本判定之前**：
            #   重复条目会把文本整体覆盖成前一条 ⇒ 若长文本判定在前，
            #   统计项会「记了长文本、实际没有」。
            is_duplicate = i > 0 and i % DUPLICATE_EVERY == 0 and prev_text
            if is_duplicate:
                text = prev_text
            else:
                n_words = 3 + (r[1] % 38)
                if i % LONG_TAIL_EVERY == 0:
                    n_words = LONG_TAIL_MIN_WORDS + (r[2] % LONG_TAIL_SPREAD)
                # ⚠️ 每个词位必须**独立**取值：不能复用同一个 r[3]（那会让整条文本
                # 变成同一个词重复 N 次）。这里按词位做一次整数混合（LCG），
                # 既保证词位间不同，又**不额外消耗随机数**。
                h = r[3]
                picked = []
                for _ in range(n_words):
                    h = (h * 6364136223846793005 + 1442695040888963407) & ((1 << 64) - 1)
                    picked.append(WORDS[(h >> 33) % len(WORDS)])
                text = " ".join(picked)
            prev_text = text
            text_payloads.append(text)
            payload = {
                "created_at": created_at,
                "id": i,
                "kind": "text",
                "lang": LANGS[r[4] % len(LANGS)],
                "text": text,
                "text_bytes": len(text.encode("utf-8")),
            }
            text_bytes_total += payload["text_bytes"]
        else:
            w, h = size_table[img_index]
            png = make_png(w, h, make_pixels(rng, w, h))
            rel = "images/%06d.png" % img_index
            files[rel] = png
            image_bytes_total += len(png)
            payload = {
                "created_at": created_at,
                "height": h,
                "id": i,
                "image": rel,
                "image_bytes": len(png),
                "kind": "image",
                "width": w,
            }

        lines.append(
            json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        )

    files["entries.jsonl"] = ("\n".join(lines) + "\n").encode("utf-8")

    # ⚠️⚠️ **统计项从「内容」派生，不从「分支」计数。**
    #   初版用分支计数（`long_tail_entries += 1`）⇒ 重复逻辑覆盖文本后，
    #   统计项仍记着长文本 ⇒ **manifest 记 20 条而语料里实际只有 1 条**
    #   （核验员实测发现）。⇒ 统计项必须由**最终落盘的内容**反算。
    long_tail_entries = 0
    duplicate_entries = 0
    seen_texts: set[str] = set()
    for text in text_payloads:
        if len(text.split()) >= LONG_TAIL_MIN_WORDS:
            long_tail_entries += 1
        if text in seen_texts:
            duplicate_entries += 1
        else:
            seen_texts.add(text)

    stats = {
        "entries": entries,
        "kind_distribution": {"image": image_count, "text": text_count},
        "image_count": image_count,
        "image_bytes_total": image_bytes_total,
        "text_bytes_total": text_bytes_total,
        "long_tail_text_entries": long_tail_entries,
        "duplicate_entries": duplicate_entries,
    }
    return files, stats


def files_digest(files: dict[str, bytes]) -> str:
    """聚合 hash：对按路径排序的 (path, sha256) 列表求 sha256。"""
    lines = []
    for path in sorted(files):
        lines.append("%s  %s\n" % (hashlib.sha256(files[path]).hexdigest(), path))
    blob = "".join(lines).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def write_files_sha256(files: dict[str, bytes], dest: Path) -> str:
    """写标准 sha256sum 格式（可被 `sha256sum -c` 直接校验），返回其自身的 hash。"""
    lines = []
    for path in sorted(files):
        lines.append("%s  %s\n" % (hashlib.sha256(files[path]).hexdigest(), path))
    blob = "".join(lines).encode("utf-8")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(blob)
    return hashlib.sha256(blob).hexdigest()


def build_manifest(stats: dict, corpus_sha256: str, files_count: int, seed: str) -> dict:
    return {
        "schema": SCHEMA,
        "generator": GENERATOR,
        "generator_version": GENERATOR_VERSION,
        "seed": seed,
        "entries": stats["entries"],
        "kind_distribution": stats["kind_distribution"],
        "image_count": stats["image_count"],
        "image_bytes_total": stats["image_bytes_total"],
        "text_bytes_total": stats["text_bytes_total"],
        "long_tail_text_entries": stats["long_tail_text_entries"],
        "duplicate_entries": stats["duplicate_entries"],
        "files_count": files_count,
        "corpus_sha256": corpus_sha256,
    }


def cmd_generate(args: argparse.Namespace) -> int:
    out = Path(args.out)
    if out.exists() and args.force:
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)

    files, stats = build_corpus(args.entries, args.seed)
    for path in sorted(files):
        dest = out / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(files[path])

    corpus_sha256 = write_files_sha256(files, out / "files.sha256")
    manifest = build_manifest(stats, corpus_sha256, len(files), args.seed)
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    print("语料已生成：%s" % out)
    print("  条目数        : %d" % stats["entries"])
    print("  文本 / 图片   : %d / %d" % (stats["kind_distribution"]["text"], stats["kind_distribution"]["image"]))
    print("  文本字节总量  : %d" % stats["text_bytes_total"])
    print("  图片字节总量  : %d" % stats["image_bytes_total"])
    print("  长文本条目    : %d" % stats["long_tail_text_entries"])
    print("  重复条目      : %d" % stats["duplicate_entries"])
    print("  文件数        : %d" % len(files))
    print("  corpus_sha256 : %s" % corpus_sha256)
    print("\n入库步骤：把 manifest.json 与 files.sha256 复制到 fixtures/perf-10k/，")
    print("          out/ 本身不入库（可确定性重建）。")
    return 0


def content_stats_from_entries(raw):
    """**独立地**按语料内容反算统计项。

    ⚠️ 刻意**不复用** `build_corpus` 的代码路径 —— `verify` 拿它与 manifest 比对，
    目的就是堵住「manifest 的统计项与 `build_corpus` 的 stats **同源自洽**」、
    因而证明不了「统计项与语料的实际内容相符」的那个盲区。

    返回 None 表示内容里没有 `entries.jsonl`。
    """
    if raw is None:
        return None
    long_tail = 0
    duplicates = 0
    text_bytes = 0
    kinds: dict[str, int] = {}
    seen: set[str] = set()
    for line in raw.decode("utf-8").splitlines():
        if not line:
            continue
        obj = json.loads(line)
        kind = obj.get("kind", "unknown")
        kinds[kind] = kinds.get(kind, 0) + 1
        if kind != "text":
            continue
        text = obj.get("text", "")
        text_bytes += obj.get("text_bytes", len(text.encode("utf-8")))
        if len(text.split()) >= LONG_TAIL_MIN_WORDS:
            long_tail += 1
        if text in seen:
            duplicates += 1
        else:
            seen.add(text)
    return {
        "long_tail_text_entries": long_tail,
        "duplicate_entries": duplicates,
        "text_bytes_total": text_bytes,
        "kind_distribution": kinds,
    }


def cmd_verify(args: argparse.Namespace) -> int:
    manifest_path = Path(args.manifest)
    files_path = Path(args.files)
    if not manifest_path.exists():
        print("ERROR: 找不到 manifest：%s" % manifest_path, file=sys.stderr)
        return 1
    if not files_path.exists():
        print("ERROR: 找不到 files.sha256：%s" % files_path, file=sys.stderr)
        return 1

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected = {}
    for line in files_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, _, path = line.partition("  ")
        expected[path] = digest

    seed = manifest.get("seed", DEFAULT_SEED)
    entries = int(manifest.get("entries", DEFAULT_ENTRIES))
    actual_files, stats = build_corpus(entries, seed)

    problems = []

    # 1) 逐文件比对
    missing = sorted(set(expected) - set(actual_files))
    extra = sorted(set(actual_files) - set(expected))
    changed = []
    for path in sorted(set(expected) & set(actual_files)):
        got = hashlib.sha256(actual_files[path]).hexdigest()
        if got != expected[path]:
            changed.append((path, expected[path], got))

    if missing:
        problems.append("缺少文件 %d 个：%s" % (len(missing), ", ".join(missing[:5])))
    if extra:
        problems.append("多出文件 %d 个：%s" % (len(extra), ", ".join(extra[:5])))
    if changed:
        problems.append(
            "内容漂移 %d 个文件：" % len(changed)
            + "; ".join("%s (%s -> %s)" % (p, o[:12], n[:12]) for p, o, n in changed[:5])
        )

    # 2) 聚合计数比对
    for key in (
        "entries",
        "image_count",
        "image_bytes_total",
        "text_bytes_total",
        "long_tail_text_entries",
        "duplicate_entries",
    ):
        want = manifest.get(key)
        got = stats.get(key)
        if want != got:
            problems.append("统计项 %s 不一致：manifest=%r 实际=%r" % (key, want, got))

    want_dist = manifest.get("kind_distribution")
    if want_dist != stats["kind_distribution"]:
        problems.append(
            "kind_distribution 不一致：manifest=%r 实际=%r" % (want_dist, stats["kind_distribution"])
        )

    # 2b) ⚠️⚠️ **内容口径交叉校验（本节存在的全部理由）**
    #
    # 上面第 2 步拿 manifest 的统计项与 `build_corpus()` 返回的 stats 比 ——
    # 而 stats **就是** build_corpus 算出来的 ⇒ 两者**同源** ⇒ 那一步永远自洽，
    # **证明不了「统计项与语料的实际内容相符」**。
    # 初版就因此踩了坑：`long_tail_entries` 用分支计数，而重复逻辑把长文本覆盖掉了
    # ⇒ manifest 记 20 条长文本，语料里实际只有 1 条（核验员实测发现）。
    #
    # ⇒ 这里**独立地**解析重新生成的 `entries.jsonl`，按**内容**反算统计项，
    #    再与 manifest 比对。实现刻意不复用 build_corpus 的代码路径。
    content = content_stats_from_entries(actual_files.get("entries.jsonl"))
    if content is None:
        problems.append("内容交叉校验：重新生成的内容里没有 entries.jsonl")
    else:
        for key, actual_value in content.items():
            want = manifest.get(key)
            if want != actual_value:
                problems.append(
                    "内容交叉校验：%s 与语料**实际内容**不符 —— manifest=%r 按内容反算=%r"
                    % (key, want, actual_value)
                )

    # 3) 聚合 hash 比对（files.sha256 自身 + 由内容重算的聚合值）
    corpus_sha256 = hashlib.sha256(files_path.read_bytes()).hexdigest()
    if manifest.get("corpus_sha256") != corpus_sha256:
        problems.append(
            "corpus_sha256 与 files.sha256 不匹配：manifest=%r 实际=%r"
            % (manifest.get("corpus_sha256"), corpus_sha256)
        )
    recomputed = files_digest(actual_files)
    if recomputed != manifest.get("corpus_sha256"):
        problems.append(
            "重新生成的聚合 hash 与 manifest 不一致：manifest=%r 实际=%r"
            % (manifest.get("corpus_sha256"), recomputed)
        )

    if problems:
        print("语料校验 FAILED：")
        for p in problems:
            print("  - %s" % p)
        print(
            "\n⇒ 语料是**契约**（G0-6 要求「后续候选可复现」、§11 要求「同一基准语料」）。\n"
            "  若这是**有意**的变更：改生成器后重新 `generate`，并把新的 manifest.json 与\n"
            "  files.sha256 一并入库，同时更新支持矩阵 §1 的语料数字 —— 不要只改其中一份。"
        )
        return 1

    print("语料校验 PASS：%d 个文件，%d 条条目，corpus_sha256=%s"
          % (len(actual_files), stats["entries"], manifest.get("corpus_sha256")))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="ClipMemory3 阶段 0 性能语料生成器 / 校验器")
    sub = parser.add_subparsers(dest="cmd", required=True)

    gen = sub.add_parser("generate", help="生成语料")
    gen.add_argument("--out", required=True, help="输出目录")
    gen.add_argument("--entries", type=int, default=DEFAULT_ENTRIES)
    gen.add_argument("--seed", default=DEFAULT_SEED)
    gen.add_argument("--force", action="store_true", help="输出目录已存在时先删除")
    gen.set_defaults(func=cmd_generate)

    ver = sub.add_parser("verify", help="重新生成并与入库的 manifest/files.sha256 比对")
    ver.add_argument("--manifest", required=True)
    ver.add_argument("--files", required=True)
    ver.set_defaults(func=cmd_verify)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
