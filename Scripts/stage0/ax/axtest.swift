// axtest —— 检查当前进程是否已获辅助功能授权
//
// 用途：动手前先确认权限状态（不然 AX 树全是空，结论会错）。
// 用法：swiftc -O -o axtest axtest.swift && ./axtest
//       输出 AXIsProcessTrusted / AXIsProcessTrustedWithPrompt(prompt=false)
// 依赖：macOS
// 副作用：**只读**（prompt=false ⇒ **不会**弹授权窗；要弹窗用 axprompt）。
import ApplicationServices
import Foundation
print("AXIsProcessTrusted =", AXIsProcessTrusted())
print("AXIsProcessTrustedWithPrompt =", AXIsProcessTrustedWithOptions([kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: false] as CFDictionary))
