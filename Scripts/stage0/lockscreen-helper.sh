#!/bin/bash
# ClipMemory 3.0 · G0-1 第 8 项「锁屏唤醒」测试辅助（已入库，可复现）
#
# ⚠️ **为什么需要判据 A**
#   原始 `08-lockscreen-wake.log` 的步骤有个**不可判定的漏洞**：
#   如果锁屏期间那次复制**根本没落到剪贴板上**，
#   「ClipMemory 没捕获到」就分不清是
#     (a) App 丢了复制（真实缺陷）   还是   (b) 剪贴板本身没变（不是 App 的缺陷）。
#   ⇒ 必须先判定「剪贴板在锁屏期有没有保住内容」，再谈 App 的行为。
#
# 用法（两步）
#   1) 安排写入：bash Scripts/stage0/lockscreen-helper.sh schedule 30
#      —— 后台等 30 秒后把一段**可识别的标记文本**写入剪贴板（只 pbcopy）。
#      —— 趁等待期间 ⌃⌘Q 锁屏 → 等它自己写入 → 唤醒解锁。
#   2) 判定剪贴板：bash Scripts/stage0/lockscreen-helper.sh check
#      —— 输出三种结论之一（见下方退出码），并给出「本项是否可判定」。
#   3) 再 ⌘⇧V 唤起 QuickBar，看 ClipMemory 有没有捕获那条标记。
#      —— 只有判据 A 判定为「标记仍在剪贴板」时，第 3 步的结果才可判定。
#
# ⚠️ **本脚本只做 pbcopy / pbpaste**（读写剪贴板），**不发送任何合成按键**
#    ⇒ 不会误触其它 App 的输入框（2026-11-16 早前踩过这个坑：
#    合成按键打到了当时真正的前台 App，把用户聊天输入框的内容 ⌘A/⌘C 复制走了）。
# ⚠️ 它会**覆盖你当前的剪贴板**。这是测试的一部分；标记文本可识别，
#    需要时用 ClipMemory 自己的历史取回原内容。
#
# 退出码（`check` 模式，供机器判读）
#   0 = 标记【仍在剪贴板】 ⇒ 本项**可判定**：若 ClipMemory 没捕获 ⇒ App 锁屏期丢复制 = 真实缺陷
#   2 = 剪贴板【为空】       ⇒ 本项**不可判定**（锁屏期剪贴板被清空/换会话）——不得据此说 App 丢了复制
#   3 = 剪贴板被【其它内容】覆盖 ⇒ 本项**不可判定**
#   1 = 用法错误 / 还没跑过 schedule
#
# 标记文件目录（`schedule` 与 `check` 必须指向同一个）：
#   默认 ${TMPDIR:-/tmp}/clipmemory3-g18 ；可用环境变量 CLIPMEMORY_G18_DIR 覆盖。
set -uo pipefail

MARKER_DIR="${CLIPMEMORY_G18_DIR:-${TMPDIR:-/tmp}/clipmemory3-g18}"
MARKER_FILE="$MARKER_DIR/lock-marker.txt"
RUNS_LOG="$MARKER_DIR/lockcopy-runs.log"

usage() {
  cat <<'EOF'
用法:
  lockscreen-helper.sh schedule <秒数>   后台等 <秒数> 后把标记文本写入剪贴板
  lockscreen-helper.sh check             判据 A：判定标记是否还在剪贴板
EOF
}

case "${1:-}" in
  schedule)
    DELAY="${2:-30}"
    case "$DELAY" in
      ''|*[!0-9]*) echo "用法错误：<秒数> 必须是正整数（收到：'$DELAY'）" >&2; usage >&2; exit 1 ;;
    esac
    mkdir -p "$MARKER_DIR" || exit 1
    MARK="CLIPMEMORY-LOCKSCREEN-TEST $(date '+%Y-%m-%d %H:%M:%S')"
    printf '%s' "$MARK" > "$MARKER_FILE" || exit 1
    echo "已安排：${DELAY} 秒后把标记写入剪贴板。"
    echo "  标记: $MARK"
    echo "  标记文件: $MARKER_FILE"
    echo "现在请立刻 ⌃⌘Q 锁屏，然后等它自己写入，再唤醒解锁。"
    (
      sleep "$DELAY"
      printf '%s' "$MARK" | pbcopy
      echo "[lockcopy] $(date '+%H:%M:%S') 标记已写入剪贴板" >> "$RUNS_LOG"
    ) &
    echo "  （后台 PID $!）"
    ;;
  check)
    # ⚠️ **stdout 只放成功结果** ⇒ 失败路径（退出码 1 / 2 / 3）的**全部**输出
    #   （含 banner 与判定）一律走 **stderr**。
    #   （2026-11-16 第九轮核验 Low-1：原先 exit 2 / 3 的判定文本走 stdout
    #    ⇒ `check | grep "判定"` 在不可判定时**照样命中** ⇒ 假绿风险；
    #    而同一脚本 exit 1 的原因却走 stderr ⇒ 脚本内部自身也不一致。）
    if [ ! -f "$MARKER_FILE" ]; then
      {
        echo "=== 锁屏唤醒测试 · 判据 A（剪贴板本身是否保住了标记）==="
        echo "  ❌ 找不到标记文件 $MARKER_FILE ⇒ 还没跑过 schedule"
      } >&2
      exit 1
    fi
    MARK="$(cat "$MARKER_FILE")"
    CUR_FULL="$(pbpaste 2>/dev/null)"
    CUR="${CUR_FULL:0:200}"
    if [ "$CUR_FULL" = "$MARK" ]; then
      {
        echo "=== 锁屏唤醒测试 · 判据 A（剪贴板本身是否保住了标记）==="
        echo "  写入的标记: $MARK"
        echo "  当前剪贴板: ${CUR}"
        echo "  ⇒ 判定: 标记【仍在剪贴板】。"
        echo "     ⇒ 第 3 步若 ClipMemory 没捕获到 ⇒ 是【App 锁屏期丢复制】，"
        echo "        属真实缺陷（不是测试机制问题）。"
      }
      exit 0
    elif [ -z "$CUR_FULL" ]; then
      {
        echo "=== 锁屏唤醒测试 · 判据 A（剪贴板本身是否保住了标记）==="
        echo "  写入的标记: $MARK"
        echo "  当前剪贴板: ${CUR}"
        echo "  ⇒ 判定: 当前剪贴板【为空】。剪贴板内容在锁屏期间被清空/换会话 ⇒"
        echo "     【本项测试不可判定】(不能据此说 App 丢了复制)。请换方案后重试。"
      } >&2
      exit 2
    else
      {
        echo "=== 锁屏唤醒测试 · 判据 A（剪贴板本身是否保住了标记）==="
        echo "  写入的标记: $MARK"
        echo "  当前剪贴板: ${CUR}"
        echo "  ⇒ 判定: 剪贴板已被【其它内容】覆盖 ⇒ 本项测试不可判定。"
        echo "     （被覆盖说明锁屏后有别的程序写过剪贴板，例如恢复旧剪贴板的机制）"
      } >&2
      exit 3
    fi
    ;;
  *)
    usage >&2
    exit 1
    ;;
esac
