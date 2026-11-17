// cgwin —— 列 ClipMemory 的窗口（按 owner 名匹配）
//
// 用途：只看 ClipMemory 自己的窗口（层、是否在屏、bounds）。
// 用法：swiftc -O -o cgwin cgwin.swift && ./cgwin
// 依赖：macOS；**需要屏幕录制权限**才能拿到窗口名
// 副作用：**只读**
import CoreGraphics
import Foundation
let opts: CGWindowListOption = [.optionAll]
guard let list = CGWindowListCopyWindowInfo(opts, kCGNullWindowID) as? [[String: Any]] else {
    // ⚠️ 原先是**静默失败**（非 0 退出但零原因）⇒ 补 stderr 原因。
    try? FileHandle.standardError.write(
        contentsOf: Data("❌ 拿不到窗口列表（CGWindowListCopyWindowInfo 返回 nil）—— 多半是**屏幕录制权限**没给\n".utf8))
    exit(1)
}
var found = 0
for w in list {
    let owner = w[kCGWindowOwnerName as String] as? String ?? "?"
    if owner.lowercased().contains("clipmemory") {
        let b = w[kCGWindowBounds as String] as? [String: Any] ?? [:]
        let name = w[kCGWindowName as String] as? String ?? "(名称受权限限制)"
        let layer = w[kCGWindowLayer as String] as? Int ?? -1
        let onscreen = w[kCGWindowIsOnscreen as String] as? Bool ?? false
        print("owner=\(owner) layer=\(layer) onscreen=\(onscreen) bounds=\(b) name=\(name)")
        found += 1
    }
}
// ⚠️ 「无窗口」是**失败**（没找到匹配）⇒ 走 stderr + 退出码 2
//   （与同目录的 `winlist` / `winshot` 保持一致 ⇒ 2026-11-16 第八轮独立核验 F5：
//    本文件原先是「零输出 + 退出码 0」⇒ 调用方分不清「没窗口」与「命令坏了」）
if found == 0 {
    try? FileHandle.standardError.write(contentsOf: Data("(无 ClipMemory 窗口)\n".utf8))
    exit(2)
}
exit(0)
