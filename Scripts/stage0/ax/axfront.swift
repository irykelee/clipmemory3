// axfront —— 列出「前台 App」的所有文本输入区当前值
//
// 用途：确认前台是谁、它的输入框里现在有什么（发合成按键前的必查项）。
// 用法：swiftc -O -o axfront axfront.swift && ./axfront
// 依赖：macOS；**需要辅助功能权限**
// 副作用：**只读**（但会打印用户输入框里的内容 ⇒ 输出不要进日志、不要入库）。
import AppKit
import ApplicationServices
import Foundation
// 列出「前台 App」的所有文本输入区当前值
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
guard let front = NSWorkspace.shared.frontmostApplication else {
    // ⚠️ 原先是**静默失败**（非 0 退出但零原因）⇒ 补 stderr 原因。
    try? FileHandle.standardError.write(contentsOf: Data("❌ 拿不到前台 App（NSWorkspace 返回 nil）\n".utf8))
    exit(1)
}
print("前台 App: \(front.localizedName ?? "?") (\(front.bundleIdentifier ?? "?")) pid=\(front.processIdentifier)")
let ax = AXUIElementCreateApplication(front.processIdentifier)
var n = 0
func walk(_ e: AXUIElement, _ d: Int) {
    if d > 16 { return }
    let r = s(e, "AXRole")
    if r == "AXTextField" || r == "AXTextArea" || r == "AXSearchField" {
        let v = s(e, "AXValue"), t = s(e, "AXTitle"), p = s(e, "AXPlaceholderValue")
        n += 1
        print("  \(r) title=\"\(t)\" placeholder=\"\(p)\" value=[\(v.prefix(100))]")
    }
    for k in kids(e) { walk(k, d+1) }
}
walk(ax, 0)
print("文本区总数 =", n)
