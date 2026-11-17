// imsrc2 —— 打印当前输入源 + 当前 ASCII 输入源
//
// 用途：IME 组合态测试前，确认「当前是拼音、ASCII 源是哪个」——
//       组合态是否成立取决于这两者。
// 用法：swiftc -O -o imsrc2 imsrc2.swift && ./imsrc2
// 依赖：macOS
// 副作用：**只读**
import Carbon
import Foundation
func prop(_ src: TISInputSource, _ key: CFString) -> String {
    guard let p = TISGetInputSourceProperty(src, key) else { return "" }
    return Unmanaged<CFString>.fromOpaque(p).takeUnretainedValue() as String
}
let cur = TISCopyCurrentKeyboardInputSource().takeRetainedValue()
print("当前键盘输入源: \(prop(cur, kTISPropertyLocalizedName))  [\(prop(cur, kTISPropertyInputSourceID))]")
let ascii = TISCopyCurrentASCIICapableKeyboardInputSource().takeRetainedValue()
print("当前 ASCII 输入源: \(prop(ascii, kTISPropertyLocalizedName))  [\(prop(ascii, kTISPropertyInputSourceID))]")
