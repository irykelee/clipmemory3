// syscolor2 —— macOS 系统语义色的 sRGB 实测（light / dark）
//
// ⚠️ **本脚本的取值方式不可靠** —— `NSColor(named:)` 对**系统色**返回 nil
//   （系统色没有名字资源，只有静态属性）⇒ 那一列会大量打印 `<missing>`。
//   ⇒ **已被 color/syscolor3.swift 取代**（改用静态属性 `.systemGreen` / `.labelColor` …）。
//   本文件保留只为记录当时的取值方式与踩过的坑。
// 用法：swiftc -O -o syscolor2 syscolor2.swift && ./syscolor2
// 依赖：macOS
// 副作用：**只读**（不弹窗、不改任何设置）。
import AppKit

// 只用 NSColor 的动态系统色 + NSAppearance 上下文。
// ⚠️ 不触碰 NSApp（无 GUI 上下文时 NSApp 为 nil ⇒ 隐式解包 ⇒ Swift trap）。

func hex(_ c: NSColor) -> String {
    guard let s = c.usingColorSpace(.sRGB) else { return "???" }
    let r = Int((s.redComponent * 255).rounded())
    let g = Int((s.greenComponent * 255).rounded())
    let b = Int((s.blueComponent * 255).rounded())
    return String(format: "#%02x%02x%02x", r, g, b)
}

let names = ["systemGreen", "systemOrange", "systemRed", "systemYellow",
             "systemBlue", "systemLabelColor", "systemSecondaryLabelColor",
             "systemTertiaryLabelColor", "systemBackgroundColor",
             "systemControlBackgroundColor", "systemSeparatorColor"]

for appearanceName in [NSAppearance.Name.aqua, .darkAqua] {
    guard let ap = NSAppearance(named: appearanceName) else {
        print("no appearance \(appearanceName)")
        continue
    }
    print("=== appearance: \(appearanceName.rawValue) ===")
    ap.performAsCurrentDrawingAppearance {
        for n in names {
            let c = NSColor(named: NSColor.Name(n))
            if let c { print("  \(n): \(hex(c))") } else { print("  \(n): <missing>") }
        }
    }
}
