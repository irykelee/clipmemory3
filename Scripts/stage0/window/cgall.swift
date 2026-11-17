// cgall —— 窗口总览 + 状态栏层（layer 24/25/26）窗口
//
// 用途：枚举屏幕上的窗口，并单独列出**状态栏层**的窗口 ——
//       用来实证「状态栏项是真实存在的独立窗口」而不是画在主窗口上。
// 用法：swiftc -O -o cgall cgall.swift && ./cgall
// 依赖：macOS；**需要屏幕录制权限**才能拿到窗口名（否则名字显示为「受权限限制」）
// 副作用：**只读**
import CoreGraphics
import Foundation
guard let list = CGWindowListCopyWindowInfo([.optionAll], kCGNullWindowID) as? [[String: Any]] else {
    // ⚠️ **失败原因走 stderr**（stdout 只放成功结果）
    //   （2026-11-16 第八轮独立核验 F2：同款 guard 的 `cgwin.swift` 早就改了，
    //    本文件**同模式漏改** ⇒ 失败原因当时还在 stdout）
    try? FileHandle.standardError.write(
        contentsOf: Data("❌ 拿不到窗口列表（CGWindowListCopyWindowInfo 返回 nil）—— 多半是**屏幕录制权限**没给\n".utf8))
    exit(1)
}
print("窗口总数 =", list.count)
var owners = [String: Int]()
for w in list {
    let o = w[kCGWindowOwnerName as String] as? String ?? "?"
    owners[o, default: 0] += 1
}
let top = owners.sorted { $0.value > $1.value }.prefix(12)
for (k, v) in top { print(String(format: "%5d  %@", v, k)) }
print("--- layer=25（状态栏层）附近的窗口 ---")
for w in list {
    let layer = w[kCGWindowLayer as String] as? Int ?? -1
    if layer == 25 || layer == 24 || layer == 26 {
        let owner = w[kCGWindowOwnerName as String] as? String ?? "?"
        let b = w[kCGWindowBounds as String] as? [String: Any] ?? [:]
        print("layer=\(layer) owner=\(owner) bounds=\(b)")
    }
}
