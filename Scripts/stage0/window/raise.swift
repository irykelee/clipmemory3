// raise —— 取消最小化并 raise 某个 App 的全部窗口
//
// 用途：把目标 App 的窗口抬到最前（IME 端到端测试的前置步骤）。
// 用法：swiftc -O -o raise raise.swift && ./raise <pid>
// 依赖：macOS；**需要辅助功能权限**
// 副作用：⚠️ **会改变窗口层级与前台 App**（把目标窗口抬起来）。
import AppKit
import ApplicationServices
import Foundation
// ⚠️ 参数缺失 / 非法 ⇒ **优雅报错**（退出码 2），不是 Swift trap：
//   trap 是 exit 133，而 stdout 是块缓冲 ⇒ 崩了连提示都吐不出来
//   ⇒ 调用方只看到「零输出 + 133」⇒ 静默失败。
//   （2026-11-16 第二轮独立核验在 pxdiff 上抓到过同类问题）
guard CommandLine.arguments.count > 1, let pid = Int32(CommandLine.arguments[1]) else {
    try? FileHandle.standardError.write(contentsOf: Data("用法: raise <pid>\n".utf8))
    exit(2)
}

func s(_ e: AXUIElement, _ k: String) -> String {
    var v: CFTypeRef?
    guard AXUIElementCopyAttributeValue(e, k as CFString, &v) == .success else { return "" }
    return (v as? String) ?? ""
}
func kids(_ e: AXUIElement) -> [AXUIElement] {
    var v: CFTypeRef?
    guard AXUIElementCopyAttributeValue(e, "AXChildren" as CFString, &v) == .success, let arr = v as? [AnyObject] else { return [] }
    return arr.map { unsafeBitCast($0, to: AXUIElement.self) }
}
let ax = AXUIElementCreateApplication(pid)
// ⚠️ **零输出 + 退出码 0 = 静默失败**（2026-11-16 第八轮独立核验 F4）：
//   调用方分不清「抬起了 3 个窗口」与「pid 是错的 / App 没窗口」⇒ 必须可区分。
var raised = 0
func walk(_ e: AXUIElement, _ d: Int) {
    if d > 8 { return }
    if s(e, "AXRole") == "AXWindow" {
        AXUIElementSetAttributeValue(e, kAXMinimizedAttribute as CFString, false as CFBoolean)
        AXUIElementPerformAction(e, kAXRaiseAction as CFString)
        raised += 1
        print("  窗口 \"\(s(e,"AXTitle"))\" 已 raise/unminimize")
    }
    for k in kids(e) { walk(k, d+1) }
}
walk(ax, 0)
// ⚠️ 一个窗口都没抬起来 ⇒ **失败** ⇒ 原因走 stderr + 非 0 退出码
if raised == 0 {
    try? FileHandle.standardError.write(
        contentsOf: Data("pid \(pid) 下**没有找到任何窗口**（App 未运行 / 没有窗口 / 辅助功能权限没给）\n".utf8))
    exit(1)
}
exit(0)
