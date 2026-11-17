// axprobe —— 探 App 的列表（AXOutline）结构
//
// 用途：摸清某 App 的列表是用 AXOutline 还是 AXTable 表达的、可见子项有哪些。
// 用法：swiftc -O -o axprobe axprobe.swift && ./axprobe <pid>
// 依赖：macOS；**需要辅助功能权限**
// 副作用：**只读**
import ApplicationServices
import Foundation
// ⚠️ 参数缺失 / 非法 ⇒ **优雅报错**（退出码 2），不是 Swift trap：
//   trap 是 exit 133，而 stdout 是块缓冲 ⇒ 崩了连提示都吐不出来
//   ⇒ 调用方只看到「零输出 + 133」⇒ 静默失败。
//   （2026-11-16 第二轮独立核验在 pxdiff 上抓到过同类问题）
guard CommandLine.arguments.count > 1, let pid = Int32(CommandLine.arguments[1]) else {
    try? FileHandle.standardError.write(contentsOf: Data("用法: axprobe <pid>\n".utf8))
    exit(2)
}

func s(_ e: AXUIElement, _ k: String) -> String {
    var v: CFTypeRef?
    guard AXUIElementCopyAttributeValue(e, k as CFString, &v) == .success else { return "" }
    return (v as? String) ?? ""
}
func kids(_ e: AXUIElement, _ k: String) -> [AXUIElement] {
    var v: CFTypeRef?
    guard AXUIElementCopyAttributeValue(e, k as CFString, &v) == .success, let arr = v as? [AnyObject] else { return [] }
    return arr.map { unsafeBitCast($0, to: AXUIElement.self) }
}
let app = AXUIElementCreateApplication(pid)
var outlines: [AXUIElement] = []
func walk(_ e: AXUIElement, _ d: Int) {
    if d > 8 { return }
    if s(e, "AXRole") == "AXOutline" { outlines.append(e) }
    for k in kids(e, "AXChildren") { walk(k, d+1) }
}
walk(app, 0)
print("找到 AXOutline 数 =", outlines.count)
for (i, o) in outlines.enumerated() {
    let ch = kids(o, "AXChildren")
    let vis = kids(o, "AXVisibleChildren")
    print("outline[\(i)] AXChildren=\(ch.count) AXVisibleChildren=\(vis.count) rows=\(s(o,"AXRows")=="" ? "?" : s(o,"AXRows"))")
    // 列出前 6 个可见子项的角色与标签
    for (j, c) in vis.prefix(6).enumerated() {
        print("   visible[\(j)] role=\(s(c,"AXRole")) title=\"\(s(c,"AXTitle"))\" desc=\"\(s(c,"AXDescription"))\" value=\"\(String(s(c,"AXValue").prefix(40)))\" children=\(kids(c,"AXChildren").count)")
        for (k2, c2) in kids(c, "AXChildren").prefix(5).enumerated() {
            print("      child[\(k2)] role=\(s(c2,"AXRole")) title=\"\(s(c2,"AXTitle"))\" desc=\"\(s(c2,"AXDescription"))\" value=\"\(String(s(c2,"AXValue").prefix(40)))\"")
        }
    }
}
