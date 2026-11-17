// syscolor —— macOS 系统语义色的 sRGB 实测（**旧版，含已知坑**）
//
// ⚠️⚠️ **本脚本会触碰 `NSApp`** —— 无 GUI 上下文时 `NSApp` 为 nil ⇒ 隐式解包 ⇒ **Swift trap**
//   （不是崩溃退出，是直接 trap，退出码 134 / SIGABRT）。
//   ⇒ **已被 color/syscolor3.swift 取代**（用静态属性 + `performAsCurrentDrawingAppearance`，
//      完全不碰 `NSApp`）。本文件保留只为记录当时的取值方式与踩过的坑。
// 用法：swiftc -O -o syscolor syscolor.swift && ./syscolor
// 依赖：macOS
// 副作用：**只读**（不弹窗、不改任何设置）。
import AppKit
import Foundation
// 实测 macOS 系统语义色在浅色/深色下的 sRGB 值（不靠记忆）
func hex(_ c: NSColor) -> String {
    guard let s = c.usingColorSpace(.sRGB) else { return "?" }
    let r = Int((s.redComponent * 255).rounded()), g = Int((s.greenComponent * 255).rounded()), b = Int((s.blueComponent * 255).rounded())
    return String(format: "#%02X%02X%02X", r, g, b)
}
let names: [(String, NSColor)] = [
    ("systemRed", .systemRed), ("systemOrange", .systemOrange), ("systemYellow", .systemYellow),
    ("systemGreen", .systemGreen), ("systemBlue", .systemBlue), ("systemGray", .systemGray),
]
print("外观 = \(NSApp.effectiveAppearance.name.rawValue)")
for (n, c) in names { print("  \(n) = \(hex(c))") }
print("\n--- 切到深色外观后同读 ---")
NSApp.appearance = NSAppearance(named: .darkAqua)
for (n, c) in names { print("  \(n) = \(hex(c))") }
