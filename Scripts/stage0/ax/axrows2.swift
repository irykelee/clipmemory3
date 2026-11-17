// axrows2 —— 读 App 列表行的更深一层（cell → 子元素）
//
// 用途：axrows 的加强版 —— 逐层下钻到 AXStaticText 那一层，取到条目的**明文**。
// 用法：swiftc -O -o axrows2 axrows2.swift && ./axrows2 <pid>
// 依赖：macOS；**需要辅助功能权限**
// 副作用：**只读**（会打印条目明文 ⇒ 仅本地看，不要入库）。
import ApplicationServices
import Foundation
// ⚠️ 参数缺失 / 非法 ⇒ **优雅报错**（退出码 2），不是 Swift trap：
//   trap 是 exit 133，而 stdout 是块缓冲 ⇒ 崩了连提示都吐不出来
//   ⇒ 调用方只看到「零输出 + 133」⇒ 静默失败。
//   （2026-11-16 第二轮独立核验在 pxdiff 上抓到过同类问题）
guard CommandLine.arguments.count > 1, let pid = Int32(CommandLine.arguments[1]) else {
    try? FileHandle.standardError.write(contentsOf: Data("用法: axrows2 <pid>\n".utf8))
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
    if d > 10 { return }
    if s(e, "AXRole") == "AXOutline" { outlines.append(e) }
    for k in kids(e, "AXChildren") { walk(k, d+1) }
}
walk(app, 0)
guard outlines.count > 1 else {
    // ⚠️ 原先是**静默失败**（非 0 退出但零原因）⇒ 调用方只看到「退出码 1」。
    // ⇒ 补 stderr 原因（stdout 只放成功结果 ⇒ 2026-11-16 第七轮核验 D 项）。
    try? FileHandle.standardError.write(contentsOf: Data("没找到列表 outline\n".utf8))
    exit(1)
}
let rows = kids(outlines[1], "AXChildren")
print("列表行数 =", rows.count)
for (i, r) in rows.prefix(2).enumerated() {
    print("── 行[\(i)] role=\(s(r,"AXRole"))")
    for c in kids(r, "AXChildren") {
        print("   cell role=\(s(c,"AXRole"))")
        for d in kids(c, "AXChildren") {
            let v = s(d, "AXValue"), t = s(d, "AXTitle"), de = s(d, "AXDescription")
            print("      role=\(s(d,"AXRole")) title=\"\(t)\" desc=\"\(de)\" value=\"\(v.count>50 ? String(v.prefix(50))+"…" : v)\"")
            for e in kids(d, "AXChildren") {
                print("         └ role=\(s(e,"AXRole")) desc=\"\(s(e,"AXDescription"))\" title=\"\(s(e,"AXTitle"))\" value=\"\(String(s(e,"AXValue").prefix(40)))\"")
            }
        }
    }
}
