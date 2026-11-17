#!/bin/bash
# ⚠️⚠️ 合成按键脚本 —— 见文件头说明。
#
# ime_test —— IME 组合态端到端实测（TextEdit 拼音输入 ⇒ 复制 ⇒ 看 2.x 捕获到什么）
#
# 用法：bash ime_test.sh
# 依赖：macOS；TextEdit 已安装；2.x（ClipMemory.app）正在运行；辅助功能权限
# 副作用：⚠️⚠️ **会发合成按键**（System Events key code）⇒ 落在**当时的前台 App**。
#   ⇒ 本脚本会先把 TextEdit 置前再发键；跑之前**不要**占用别的 App 的输入框。
#   ⚠️ 合成 IME 组合必须走**会话级**投递（CGEvent.postToPid 会绕过输入法）⇒ 只能用 key code。
#   ⚠️ 判据必须用「提交后的产物」（文档里出现「你好」），不能用「文档看起来没变」——
#      后者无法区分「组合待提交」与「按键根本没送到」。
#
# ⚠️ **退出码约定**（2026-11-16 第二轮独立核验后收紧）：
#   0 = 全部通过（IME 组合提交成功 **且** 2.x 捕获到了「你好」）
#   非 0 = 任一步失败（原因打印在 **stderr**）
#   ⇒ 原先这个脚本**永远退出 0**（`| grep … | head` 把退出码吞了）⇒ 假绿。
set -u
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK_DIR="${TMPDIR:-/tmp}/clipmemory3-g18"
mkdir -p "$WORK_DIR"

# ⚠️ 共享的「退出码不许说谎」工具（见该文件头说明）。
# shellcheck source=../check.sh
source "$SCRIPT_DIR/../check.sh"

# 判据要用的字符串（拼音 n-i-h-a-o + 空格 ⇒ 「你好」）。
EXPECT="你好"

echo "=== ① 打开 TextEdit 新文档并聚焦 ==="
run_checked "打开 TextEdit 新文档（需要辅助功能权限）" osascript \
    -e 'tell application "TextEdit" to activate' \
    -e 'tell application "TextEdit" to make new document'
sleep 2
run_checked "读取当前前台 App" osascript \
    -e 'tell application "System Events" to return name of first process whose frontmost is true'
echo "  当前前台 App: $RUN_OUT"

echo "=== ② 发送原始按键 n i h a o（System Events key code，走输入法组合）==="
for kc in 45 34 4 0 31; do
    run_checked "发送按键 key code $kc" osascript \
        -e "tell application \"System Events\" to key code $kc"
    sleep 0.25
done
sleep 1
echo "  按下空格提交组合"
run_checked "发送空格提交组合" osascript -e 'tell application "System Events" to key code 49'
sleep 1.5

echo "=== ③ 全选 + 复制 ==="
run_checked "全选（⌘A）" osascript \
    -e 'tell application "System Events" to keystroke "a" using command down'
sleep 0.5
# ⚠️ **复制前先清空剪贴板**（保证判据有新鲜度）：
#   若 ⌘C 实际没生效，剪贴板里可能还留着**上一次**的「你好」⇒ 判据假绿。
#   ⇒ 先清空 ⇒ ⌘C 没生效时剪贴板是空的 ⇒ 判据必然失败（报出来，而不是骗人）。
#   ⚠️ 用 AppleScript 而**不是** `pbcopy`（`pbcopy` 无输入会等 stdin ⇒ 交互式终端里会挂住）。
run_checked "清空剪贴板（保证判据新鲜）" osascript -e 'set the clipboard to ""'
sleep 0.3
run_checked "复制（⌘C）" osascript \
    -e 'tell application "System Events" to keystroke "c" using command down'
sleep 1.5

# ⚠️ **判据 ①**：剪贴板里必须出现「你好」。
#   这是「提交后的产物」⇒ 能区分「组合待提交」与「按键根本没送到」。
run_checked_contains "剪贴板内容（IME 组合是否已提交）" "$EXPECT" pbpaste
echo "  剪贴板现在 = [$RUN_OUT]"

echo "=== ④ 唤起 ClipMemory 主窗口并读取最新条目的明文（AXStaticText）==="
run_checked "唤起 ClipMemory（⌘⇧V）" osascript \
    -e 'tell application "System Events" to keystroke "v" using {command down, shift down}'
sleep 2.5

PID="$(pgrep -f "ClipMemory.app/Contents/MacOS/ClipMemory" | head -1)"
if [ -z "$PID" ]; then
    printf '❌ 找不到 ClipMemory.app 进程（2.x 没在跑？）⇒ 判据②无法执行\n' >&2
    exit 1
fi

# ⚠️ **必须先编译**：二进制不入库（`build.sh` 输出到 ${TMPDIR:-/tmp}/clipmemory3-helpers）
#   ⇒ 直接调 `../ax/axrows2` 会「文件不存在」。
#   ⇒ 现场编译一次最省事；**编译失败必须让脚本失败**（原先 `| grep error | head -3`
#      把退出码吞了 ⇒ 编译失败也算「成功」⇒ 假绿）。
run_checked "编译 axrows2" swiftc -O -o "$WORK_DIR/axrows2" "$SCRIPT_DIR/../ax/axrows2.swift"

# ⚠️ `axrows2` 自身失败（找不到窗口 / 无权限）⇒ **必须让脚本失败**。
run_checked "读取 ClipMemory 窗口的 AX 文本" "$WORK_DIR/axrows2" "$PID"

# ⚠️⚠️ **判据必须绑定到「被判的那一步」的输出**（2026-11-16 第六轮独立核验 L-2）：
#   原先判据读的是**全局** `$RUN_OUT` ⇒ 它会被**后续任何一步**覆盖
#   ⇒ 若 AX 读取那一步的输出被吞掉、后面又有别的 `run_checked`，
#     判据读到的就是**上一步的残留** ⇒ 判据与被测步骤**脱钩** ⇒ 假绿。
# ⇒ 读完**立刻**存进局部变量，后续判据只用它。
AX_TEXT="$RUN_OUT"

echo "  AX 读取到的相关行："
printf '%s\n' "$AX_TEXT" | grep -E "AXStaticText|行\[|value=" | head -6

# ⚠️ **判据 ②**：2.x 的窗口里必须能看到「你好」⇒ 证明它真的捕获到了。
check_contains "ClipMemory 窗口的 AX 文本（2.x 是否捕获到）" "$EXPECT" "$AX_TEXT"

echo
echo "✅ 通过：IME 组合提交成功，2.x 捕获到了「$EXPECT」"
