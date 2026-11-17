// axwin —— 列 App 的 AXWindow 及其 focused / main 状态
//
// 用途：确认哪个窗口是主窗口、哪个正在被键盘事件命中（焦点契约的取证）。
// 用法：swiftc -O -o axwin axwin.swift && ./axwin <pid>
// 依赖：macOS；**需要辅助功能权限**
// 副作用：**只读**
import AppKit
import ApplicationServices
import Foundation
// ⚠️ 参数缺失 / 非法 ⇒ **优雅报错**（退出码 2），不是 Swift trap：
//   trap 是 exit 133，而 stdout 是块缓冲 ⇒ 崩了连提示都吐不出来
//   ⇒ 调用方只看到「零输出 + 133」⇒ 静默失败。
//   （2026-11-16 第二轮独立核验在 pxdiff 上抓到过同类问题）
guard CommandLine.arguments.count > 1, let pid = Int32(CommandLine.arguments[1]) else {
    try? FileHandle.standardError.write(contentsOf: Data("用法: axwin <pid>\n".utf8))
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
let app = AXUIElementCreateApplication(pid)
var wins: [AXUIElement] = []
func walk(_ e: AXUIElement, _ d: Int) {
    if d > 6 { return }
    if s(e, "AXRole") == "AXWindow" { wins.append(e) }
    for k in kids(e) { walk(k, d+1) }
}
walk(app, 0)
print("AXWindow 数 =", wins.count)
for (i, w) in wins.enumerated() {
    var focused: CFTypeRef?
    let isFocus = AXUIElementCopyAttributeValue(w, kAXFocusedAttribute as CFString, &focused) == .success
    let main = AXUIElementCopyAttributeValue(w, kAXMainAttribute as CFString, &focused) == .success
    print("  win[\(i)] title=\"\(s(w,"AXTitle"))\" subrole=\"\(s(w,"AXSubrole"))\" focused=\(isFocus) main=\(main) children=\(kids(w).count)")
}
