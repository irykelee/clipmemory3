// axprompt —— 触发一次系统的辅助功能授权弹窗
//
// 用途：让系统弹出「是否允许控制本 App」的授权请求（授权后 AX 树才读得到）。
// 用法：swiftc -O -o axprompt axprompt.swift && ./axprompt
// 依赖：macOS
// 副作用：⚠️ **会弹系统授权窗**（归属「责任进程」= 调用它的终端 / agent 宿主）。
//   ⇒ 需要人工点「允许」；本脚本**不能**自己点。
import ApplicationServices
import Foundation
// 触发一次系统的辅助功能授权弹窗（归属「责任进程」= MiniMax Code）
let opts = [kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary
let trusted = AXIsProcessTrustedWithOptions(opts)
print("AXIsProcessTrustedWithOptions(prompt=true) =", trusted)
if !trusted { print("⇒ 系统应已弹出授权请求，点「允许」后我重测即可解锁 1/2/3/6/7/10") }
