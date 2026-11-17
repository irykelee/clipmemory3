// axrows —— 读 App 的列表行与侧栏行
//
// 用途：读出 2.x 主窗口的列表（outline[1]）与侧栏（outline[0]）的标签文本。
// 用法：swiftc -O -o axrows axrows.swift && ./axrows <pid>
// 依赖：macOS；**需要辅助功能权限**
// 副作用：**只读**（会打印条目文本 ⇒ 仅本地看）。
import ApplicationServices
import Foundation
// ⚠️ 参数缺失 / 非法 ⇒ **优雅报错**（退出码 2），不是 Swift trap：
//   trap 是 exit 133，而 stdout 是块缓冲 ⇒ 崩了连提示都吐不出来
//   ⇒ 调用方只看到「零输出 + 133」⇒ 静默失败。
//   （2026-11-16 第二轮独立核验在 pxdiff 上抓到过同类问题）
guard CommandLine.arguments.count > 1, let pid = Int32(CommandLine.arguments[1]) else {
    try? FileHandle.standardError.write(contentsOf: Data("用法: axrows <pid>\n".utf8))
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
guard outlines.count > 1 else {
    // ⚠️ **失败信息一律走 stderr**（stdout 只放成功结果 ⇒ 2026-11-16 第七轮核验 D 项）。
    try? FileHandle.standardError.write(contentsOf: Data("没找到列表 outline\n".utf8))
    exit(1)
}
let list = outlines[1]
let rows = kids(list, "AXChildren")
print("列表行数(AXChildren) =", rows.count)
for (i, r) in rows.prefix(3).enumerated() {
    print("── 行[\(i)] role=\(s(r,"AXRole")) title=\"\(s(r,"AXTitle"))\" desc=\"\(s(r,"AXDescription"))\"")
    for c in kids(r, "AXChildren").prefix(6) {
        let v = s(c, "AXValue")
        print("     role=\(s(c,"AXRole")) title=\"\(s(c,"AXTitle"))\" desc=\"\(s(c,"AXDescription"))\" value=\"\(v.count>60 ? String(v.prefix(60))+"…" : v)\"")
    }
}
print("\n=== 侧栏行（outline[0]）===")
for (i, r) in kids(outlines[0], "AXChildren").prefix(8).enumerated() {
    let subs = kids(r, "AXChildren")
    let label = subs.compactMap { s($0, "AXValue").isEmpty ? nil : s($0, "AXValue") }.joined(separator: " | ")
    print("  侧栏[\(i)] role=\(s(r,"AXRole")) title=\"\(s(r,"AXTitle"))\" desc=\"\(s(r,"AXDescription"))\" value=\"\(s(r,"AXValue"))\" 子文本=\"\(label)\"")
}
