-- keys.applescript —— 发送一个 key code（**合成按键**）
--
-- 用途：IME 端到端测试里按字符键（走输入法组合态）。
-- 用法：osascript keys.applescript <keycode>
--       例：osascript keys.applescript 45     # n
-- 依赖：macOS；**需要辅助功能权限**
-- 副作用：⚠️⚠️ **向当前前台 App 发送真实按键**。
--   ⇒ 是**会话级**投递 ⇒ 落在**当时的前台 App**，无视调用方的意图。
--   ⇒ **发之前必须先确认前台 App 是目标**（见 axfront）。
--   ⇒ 误发的代价：用户的聊天框 / 编辑器里会凭空多出字符（真实发生过）。
on run argv
  set kc to item 1 of argv
  tell application "System Events" to key code (kc as integer)
end run
