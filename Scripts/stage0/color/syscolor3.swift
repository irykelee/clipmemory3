// syscolor3 —— macOS 系统语义色的 sRGB 实测（light / dark，**正确版**）
//
// 用途：实测 macOS 系统语义色在浅色 / 深色下的 sRGB 值（**不靠记忆**），
//       为 3.0 的「状态色由平台原生语义色承担」提供可核对的取值。
// 用法：swiftc -O -o syscolor3 syscolor3.swift && ./syscolor3
// 依赖：macOS
// 副作用：**只读**（不弹窗、不改任何设置）。
// ⚠️ 两个必须遵守的写法（否则读出来的是 nil 或直接 trap）：
//   ① **不触碰 `NSApp`**（无 GUI 上下文时它是 nil ⇒ 隐式解包 ⇒ Swift trap）
//      ⇒ 用 `NSAppearance(named:)` + `performAsCurrentDrawingAppearance`；
//   ② **不用 `NSColor(named:)`** 取系统色（对系统色返回 nil）
//      ⇒ 用**静态属性**（`.systemGreen` / `.labelColor` / `.separatorColor` …）。
import AppKit

// macOS 系统语义色实测（light / dark）。
// ⚠️ 不触碰 NSApp（无 GUI 上下文时 NSApp 为 nil ⇒ 隐式解包 ⇒ Swift trap）。
// ⚠️ NSColor(named:) 对系统色返回 nil —— 必须用静态属性。

func hex(_ c: NSColor) -> String {
    guard let s = c.usingColorSpace(.sRGB) else { return "???" }
    let r = Int((s.redComponent * 255).rounded())
    let g = Int((s.greenComponent * 255).rounded())
    let b = Int((s.blueComponent * 255).rounded())
    return String(format: "#%02x%02x%02x", r, g, b)
}

let pairs: [(String, NSColor)] = [
    ("systemGreen", .systemGreen),
    ("systemOrange", .systemOrange),
    ("systemRed", .systemRed),
    ("systemYellow", .systemYellow),
    ("systemBlue", .systemBlue),
    ("systemLabelColor", .labelColor),
    ("systemSecondaryLabelColor", .secondaryLabelColor),
    ("systemTertiaryLabelColor", .tertiaryLabelColor),
    ("systemBackgroundColor", .windowBackgroundColor),
    ("systemControlBackgroundColor", .controlBackgroundColor),
    ("systemSeparatorColor", .separatorColor),
]

for appearanceName in [NSAppearance.Name.aqua, .darkAqua] {
    guard let ap = NSAppearance(named: appearanceName) else { continue }
    print("=== appearance: \(appearanceName.rawValue) ===")
    ap.performAsCurrentDrawingAppearance {
        for (n, c) in pairs { print("  \(n): \(hex(c))") }
    }
}
