#!/bin/bash
# ime_strict —— IME 组合态端到端实测（严格版：每键之前校验前台 App）
#
# 与 ime_test.sh 的差别：**逐键校验前台 App**，发现前台不是 TextEdit 就先重新置前。
#   ⇒ 避免「合成按键落到用户正在用的聊天框」（真实踩过：合成按键误投到用户输入框）。
# 用法：bash ime_strict.sh
# 依赖：macOS；TextEdit 已安装；2.x（ClipMemory.app）正在运行；辅助功能权限
# 副作用：⚠️⚠️ **会发合成按键**（key code）⇒ 落在**当时的前台 App**。
#   ⚠️ 截图会写到 ${TMPDIR:-/tmp}/clipmemory3-g18/（屏幕内容 ⇒ 按隐私数据对待）。
#   ⚠️ 合成 IME 组合必须走**会话级**投递（CGEvent.postToPid 会绕过输入法）。
#   ⚠️ **本脚本不关新建的文档** ⇒ 每次运行都会**留下一份未命名文档**（留给用户自己关）。
#     原因：对有改动的文档调 `close` 会弹**保存对话框** ⇒ osascript 永久卡住（实测踩过）。
#   ⚠️ **每一键（含提交组合的空格）都先校验前台 App**；置前后**必须复核**，
#     复核不过就**不发按键**（宁可判「不可判定」，也不能把按键误投到别的 App）。
#
# ⚠️ **退出码约定**（2026-11-16 第二轮独立核验后收紧）：
#   0 = 全部通过（IME 组合提交成功，TextEdit 文档里出现「你好」）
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

front() { osascript -e 'tell application "System Events" to return name of first process whose frontmost is true'; }

echo "=== ① TextEdit 置前 + 窗口抬起 ==="
run_checked "把 TextEdit 置前" osascript -e 'tell application "TextEdit" to activate'
sleep 1.2
run_checked "读取当前前台 App" front
echo "  前台 = $RUN_OUT"

# ⚠️⚠️ **判据必须有「新鲜度」，且必须按「名字」回读**（2026-11-16 第四轮独立核验）：
#   ① 原先本脚本**不新建文档**，直接读 `document 1` ⇒ 若 TextEdit 里已有一份含
#      「你好」的旧文档，则「按键根本没落地」也会被判成通过 ⇒ **残留假绿**。
#   ② 修成「新建文档 + 读 `document (count of documents)`」**方向反了**：
#      TextEdit 的 `documents` 列表按**窗口层级序**（z-order），**不是创建序** ——
#      实测：`make new document` 把新文档放在**索引 1（最前）**，
#      而 `document (count of documents)` 读的是**最旧**那份 ⇒
#      旧文档含「你好」+ 按键没落地 ⇒ 判**绿**（假绿残留）；
#      按键正常落地到新文档 + 旧文档为空 ⇒ 判**红**（误报失败）。
#   ⇒ 现在：**新建时把新文档的 `name` 记下来**，判据按**名字**回读
#      ⇒ 与「它在列表里的位置」彻底解耦 ⇒ 两种顺序下都判对。
# ⚠️ 本脚本**不关**新建的文档：`close` 一个有改动的文档会弹**保存对话框**
#   ⇒ osascript 会**卡住**（实测踩过）⇒ 留给用户自己关。
run_checked "新建 TextEdit 文档（保证判据有新鲜度）" osascript \
    -e 'tell application "TextEdit"' \
    -e 'set newDoc to make new document' \
    -e 'return name of newDoc' \
    -e 'end tell'
DOC_NAME="$RUN_OUT"
echo "  新建的文档名 = [$DOC_NAME]"

# 复用 window/ 下的共用 helper（不再内嵌一份 raise.swift —— 避免两份实现漂移）
# ⚠️ 编译失败必须让脚本失败（原先 `| grep error | head -3` 把退出码吞了 ⇒ 假绿）。
run_checked "编译 raise" swiftc -O -o "$WORK_DIR/raise" "$SCRIPT_DIR/../window/raise.swift"
run_checked "编译 winlist" swiftc -O -o "$WORK_DIR/winlist" "$SCRIPT_DIR/../window/winlist.swift"

TEPID="$(pgrep -x TextEdit | head -1)"
if [ -z "$TEPID" ]; then
    printf '❌ 找不到 TextEdit 进程 ⇒ 无法执行\n' >&2
    exit 1
fi
run_checked "抬起 TextEdit 窗口" "$WORK_DIR/raise" "$TEPID"
sleep 1
run_checked "列出 TextEdit 在屏窗口" "$WORK_DIR/winlist" TextEdit
echo "  TextEdit 在屏窗口: $RUN_OUT"
run_checked "读取当前前台 App" front
echo "  前台 = $RUN_OUT"

echo "=== ② 逐键发送（每键前校验前台）==="
# ⚠️⚠️ **每一键（含提交组合的空格）都必须先校验前台**（2026-11-16 第五轮独立核验）：
#   原先 5 个字母键有校验，但**真正提交组合的那一击（空格）没有** ——
#   而它才是「IME 组合是否真的落地」的决定性一步 ⇒ 最关键的一击反而裸奔。
#   ⇒ 现在所有键（含空格）走**同一条**「校验 → 必要时置前 → **复核** → 才发」的路径。
send_key() {
    local kc="$1" label="$2"
    run_checked "读取当前前台 App" front
    if [ "$RUN_OUT" != "TextEdit" ]; then
        run_checked "把 TextEdit 重新置前" osascript -e 'tell application "TextEdit" to activate'
        sleep 0.8
        # ⚠️ **激活后必须复核** —— 激活可能失败（辅助功能权限不足 / 被别的窗口抢焦点）
        #   ⇒ 不复核就盲发 ⇒ 合成按键可能又落到用户正在用的 App 上。
        run_checked "复核当前前台 App" front
        if [ "$RUN_OUT" != "TextEdit" ]; then
            printf '❌ 置前后台仍是 [%s]（不是 TextEdit）⇒ **不发按键**（宁可不可判定，也不能误投）\n' "$RUN_OUT" >&2
            exit 1
        fi
    fi
    run_checked "发送按键 $label" osascript "$SCRIPT_DIR/keys.applescript" "$kc"
}

for kc in 45 34 4 0 31; do
    send_key "$kc" "key code $kc"
    sleep 0.35
done
echo "  组合态截图..."
run_checked "截屏（组合态）" screencapture -x -R 0,0,2560,1440 "$WORK_DIR/ime-compose.png"
# ⚠️ **提交键同样要走前台校验**（见 `send_key` 上面的说明）。
send_key 49 "空格提交组合"
sleep 1.5

echo "=== ③ 判据 ==="
# ⚠️ **判据**：**刚新建的那份文档**（按**名字**回读）里必须出现「你好」。
#   这是「提交后的产物」⇒ 能区分「组合待提交」与「按键根本没送到」。
#   不能用「文档看起来没变」—— 那种判据两种解释都成立 ⇒ 等于没测。
#   ⚠️ 按**名字**读，不按索引读 —— 索引会随窗口层级漂移（见上面的实测）。
# ⚠️⚠️ **同名必须判失败，不能猜**（2026-11-16 第五轮独立核验，High）：
#   「未命名文档名是否唯一」在本机**无法只读验证**（TextEdit 的标题由 AppKit 生成），
#   而按名字回读若命中**多份**同名文档，就会读到**旧**那份 ⇒ **假绿**。
#   ⇒ 这里显式断言「命中数必须恰好为 1」；否则**响亮失败**（报「不可判定」），不猜。
run_checked "读取 TextEdit 新文档内容" osascript \
    -e 'on run argv' \
    -e 'set targetName to item 1 of argv' \
    -e 'tell application "TextEdit"' \
    -e 'set matches to every document whose name is targetName' \
    -e 'if (count of matches) is not 1 then error "同名文档不唯一：找到 " & (count of matches) & " 份名为 " & targetName & " 的文档 ⇒ 本项不可判定"' \
    -e 'return text of item 1 of matches' \
    -e 'end tell' \
    -e 'end run' \
    "$DOC_NAME"
echo "  TextEdit 新文档内容 = [$RUN_OUT]"
check_contains "TextEdit 新文档内容（IME 组合是否已提交）" "$EXPECT" "$RUN_OUT"

echo
echo "✅ 通过：IME 组合提交成功，文档里出现「$EXPECT」"
