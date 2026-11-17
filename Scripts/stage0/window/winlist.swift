// winlist —— 列某个 owner 的屏上窗口
//
// 用法：swiftc -O -o winlist winlist.swift && ./winlist <owner 关键词（大小写不敏感）>
// 依赖：macOS；**需要屏幕录制权限**才能拿到窗口名
// 副作用：**只读**
import CoreGraphics
import Foundation
// ⚠️ 参数缺失 / 非法 ⇒ **优雅报错**（退出码 2），不是 Swift trap：
//   trap 是 exit 133，而 stdout 是块缓冲 ⇒ 崩了连提示都吐不出来
//   ⇒ 调用方只看到「零输出 + 133」⇒ 静默失败。
//   （2026-11-16 第二轮独立核验在 pxdiff 上抓到过同类问题）
guard CommandLine.arguments.count > 1 else {
    try? FileHandle.standardError.write(contentsOf: Data("用法: winlist <owner 关键词（大小写不敏感）>\n".utf8))
    exit(2)
}
let owner = CommandLine.arguments[1]

guard let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] else {
    // ⚠️ 原先是**静默失败**（非 0 退出但零原因）⇒ 补 stderr 原因。
    try? FileHandle.standardError.write(
        contentsOf: Data("❌ 拿不到窗口列表（CGWindowListCopyWindowInfo 返回 nil）—— 多半是**屏幕录制权限**没给\n".utf8))
    exit(1)
}
var found = 0
for w in list {
    let o = w[kCGWindowOwnerName as String] as? String ?? ""
    if o.lowercased().contains(owner.lowercased()) {
        let b = w[kCGWindowBounds as String] as? [String: Any] ?? [:]
        let layer = w[kCGWindowLayer as String] as? Int ?? -1
        let name = w[kCGWindowName as String] as? String ?? "(无名)"
        let x = b["X"] as? Double ?? 0, y = b["Y"] as? Double ?? 0
        let ww = b["Width"] as? Double ?? 0, hh = b["Height"] as? Double ?? 0
        print("name=\(name) layer=\(layer) rect=\(Int(x)),\(Int(y)),\(Int(ww)),\(Int(hh))")
        found += 1
    }
}
// ⚠️ 「无窗口」是**失败**（没找到匹配）⇒ 走 stderr + 退出码 2
//   （与 `winshot` 的「无窗口 ⇒ exit 2」保持一致 ⇒ 2026-11-16 第七轮核验 D/F 项）。
if found == 0 {
    try? FileHandle.standardError.write(contentsOf: Data("(无窗口)\n".utf8))
    exit(2)
}
