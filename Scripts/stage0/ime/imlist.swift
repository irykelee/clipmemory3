// imlist —— 列出所有拼音 / 豆包 / SCIM 类输入源
//
// 用法：swiftc -O -o imlist imlist.swift && ./imlist
// 依赖：macOS
// 副作用：**只读**
import Carbon
import Foundation
func prop(_ src: TISInputSource, _ key: CFString) -> String {
    guard let p = TISGetInputSourceProperty(src, key) else { return "" }
    return Unmanaged<CFString>.fromOpaque(p).takeUnretainedValue() as String
}
// ⚠️ `kTISCategoryAll` 在当前 SDK（Xcode 27.2 / Swift 6.4）里**取不到** ⇒ 编译失败。
//   ⇒ 改用 `nil`（= 不按类别过滤 = 全部），过滤在下面按 id / 名称做。
if let arr = TISCreateInputSourceList(nil, false)?.takeRetainedValue() as? [TISInputSource] {
    for s in arr {
        let id = prop(s, kTISPropertyInputSourceID)
        let name = prop(s, kTISPropertyLocalizedName)
        if id.contains("SCIM") || id.contains("doubao") || id.contains("Pinyin") || name.contains("拼音") || name.contains("豆包") {
            print("  \(name)  [\(id)]")
        }
    }
}
