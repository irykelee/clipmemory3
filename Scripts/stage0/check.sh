#!/bin/bash
# check —— 被 `source` 进来的小工具：跑命令、验退出码、失败就**响亮**退出
#
# 用途：给 `Scripts/stage0/` 下的 shell helper 提供「退出码不许说谎」的能力。
# 用法：
#   source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/check.sh"
#   run_checked "描述" 命令 [参数...]            # 成功 ⇒ 输出存进全局 $RUN_OUT
#   run_checked_contains "描述" "期望子串" 命令...  # 成功且输出含子串才算通过
#
# ⚠️ **为什么需要这个文件**（2026-11-16 第二轮独立核验发现）：
#   原先的写法 `swiftc ... | grep error | head -3` **把退出码吞掉了** ——
#   管道的退出码取**最后一个**命令（`head`）⇒ **恒为 0**。
#   ⇒ 编译失败 / 二进制缺失 / helper 自身失败，脚本**全都报「成功」** ⇒ **假绿**。
#   核验实测：三种故障注入下脚本退出码**全是 0**，且最后一步零输出。
#   ⇒ 现在：任何关键步骤都必须经由 `run_checked`，
#     退出码由**被测命令本身**决定；失败 ⇒ stderr 打印原因 + 退出码非 0。
#
# 副作用：无（本文件只定义函数，不执行任何命令）。

# ⚠️ 不要在这里写 `set -e` / `set -o pipefail` ——
#   本文件是被 `source` 的，被 source 的脚本各自决定自己的 shell 选项。
#   这里只用「显式取退出码」的方式，不依赖 shell 选项。

# run_checked <描述> <命令...>
#   成功 ⇒ 把 stdout+stderr 合并后存进全局 $RUN_OUT；失败 ⇒ stderr 报错并 exit 1。
run_checked() {
    local desc="$1"
    shift
    local out rc=0
    # ⚠️ `|| rc=$?` 是这里的关键：命令失败时**仍然保留输出**，并取到真实退出码。
    out="$("$@" 2>&1)" || rc=$?
    if [ "$rc" -ne 0 ]; then
        printf '❌ %s 失败（退出码 %s）\n' "$desc" "$rc" >&2
        if [ -n "$out" ]; then
            printf '%s\n' "$out" >&2
        fi
        exit 1
    fi
    RUN_OUT="$out"
}

# check_contains <描述> <期望子串> <文本>
#   文本**含有**期望子串 ⇒ 通过；否则 stderr 报错并 exit 1。
#
# ⚠️ 与 `run_checked_contains` 的区别：这个只看**已有的文本**，
#   不执行命令 —— 用于「上一步的输出是否满足判据」。
check_contains() {
    local desc="$1"
    local needle="$2"
    local text="$3"
    case "$text" in
        *"$needle"*) : ;;
        *)
            printf '❌ %s：内容里**没有**期望的「%s」\n' "$desc" "$needle" >&2
            printf '   实际内容 = [%s]\n' "$text" >&2
            exit 1
            ;;
    esac
}

# run_checked_contains <描述> <期望子串> <命令...>
#   命令**成功**且输出**含有**期望子串 ⇒ 通过；否则 stderr 报错并 exit 1。
#
# ⚠️ 为什么要「成功 + 含子串」两条都要满足：
#   只看「成功」会把「跑完了但什么也没产出」当成通过；
#   只看「含子串」会把「产出了但中途失败过」当成通过。
#   ⇒ 判据必须**能证伪**两种解释。
run_checked_contains() {
    local desc="$1"
    local needle="$2"
    shift 2
    run_checked "$desc" "$@"
    check_contains "$desc" "$needle" "$RUN_OUT"
}
