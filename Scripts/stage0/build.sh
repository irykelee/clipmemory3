#!/bin/bash
# build —— 编译 Scripts/stage0/ 下的全部 Swift helper
#
# 用途：这些 helper 是 **Swift 源码**，不是脚本 ⇒ 每次用之前要先编译。
#   ⚠️ 二进制**不入库**（是构建产物）⇒ 输出目录默认在 ${TMPDIR:-/tmp} 下。
# 用法：bash Scripts/stage0/build.sh [输出目录]
#       默认输出目录 = ${TMPDIR:-/tmp}/clipmemory3-helpers
# 依赖：macOS + Xcode 命令行工具（swiftc）
# 副作用：只写输出目录，不改动任何 App、不动剪贴板。
#
# ⚠️ **为什么要有这个脚本**：helper 源码是按 2026-11-16 当时的 SDK 写的，
#   之后 Xcode 升级会让其中几个**编译不过**（Swift 6 的 API 变化、
#   `CGWindowListCreateImage` 被标记 unavailable …）。
#   ⇒ 「能否编译」必须**当场验**，不能靠记忆 ⇒ 本脚本是那一步的机器化。
set -u
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT_DIR="${1:-${TMPDIR:-/tmp}/clipmemory3-helpers}"
mkdir -p "$OUT_DIR"

if ! command -v swiftc >/dev/null 2>&1; then
    echo "❌ 找不到 swiftc —— 需要装 Xcode 命令行工具" >&2
    exit 1
fi

ok=0; fail=0
for src in "$SCRIPT_DIR"/*/*.swift; do
    [ -f "$src" ] || continue
    name="$(basename "$src" .swift)"
    if err=$(swiftc -O -o "$OUT_DIR/$name" "$src" 2>&1); then
        echo "  ✅ $name"
        ok=$((ok + 1))
    else
        # ⚠️ **失败信息一律走 stderr**（stdout 只放成功结果 ⇒ 2026-11-16 第七轮核验 D 项）
        #   ⇒ `bash build.sh | grep "✅"` 不会把失败那几次当成结果。
        printf '  ❌ %s\n' "$name" >&2
        printf '%s\n' "$err" | head -8 | sed 's/^/       /' >&2
        fail=$((fail + 1))
    fi
done

echo
echo "编译完成：成功 $ok 个，失败 $fail 个 → $OUT_DIR"
[ "$fail" -eq 0 ] || exit 1
