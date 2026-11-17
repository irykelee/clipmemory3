// im —— 列出 / 切换键盘输入源（拼音类）
//
// 用法：swiftc -O -o im im.swift
//       ./im                 # 打印当前输入源 + 可用的中文/拼音输入源
//       ./im <inputSourceID> # 切换到指定的输入源
//       退出码：0 = 切换成功；1 = 切换**失败**（TISSelectInputSource 报错）；
//                 2 = 列表里没有该输入源
// 依赖：macOS
// 副作用：⚠️ 切换**系统键盘输入源**（影响用户当前输入）。
import Carbon
import Foundation
func prop(_ src: TISInputSource, _ key: CFString) -> String {
    guard let p = TISGetInputSourceProperty(src, key) else { return "" }
    return Unmanaged<CFString>.fromOpaque(p).takeUnretainedValue() as String
}
let cur = TISCopyCurrentKeyboardInputSource().takeRetainedValue()
if CommandLine.arguments.count > 1 {
    let want = CommandLine.arguments[1]
    if let arr = TISCreateInputSourceList(nil, false)?.takeRetainedValue() as? [TISInputSource] {
        for s in arr where prop(s, kTISPropertyInputSourceID) == want {
            let st = TISSelectInputSource(s)
            // ⚠️⚠️ **退出码必须区分「成功」与「失败」**（2026-11-16 第五轮核验 M1）：
            //   原先无条件 `exit(0)` ⇒ 切换失败也报「成功」⇒ 假绿。
            // ⚠️ **失败信息走 stderr**（2026-11-16 第六轮核验 L1）：stdout 只放成功结果。
            if st == noErr {
                print("切换到 \(prop(s, kTISPropertyLocalizedName)) ⇒ 成功")
                exit(0)
            }
            try? FileHandle.standardError.write(
                contentsOf: Data("❌ 切换失败（OSStatus \(st)）：\(prop(s, kTISPropertyLocalizedName))\n".utf8))
            exit(1)
        }
    }
    // ⚠️ 失败信息走 **stderr**（stdout 只放成功结果）。
    try? FileHandle.standardError.write(contentsOf: Data("❌ 列表中无 \(want)\n".utf8))
    exit(2)
}
// ⚠️ **「当前输入源」这行只在「列出」模式下打印**（2026-11-16 第九轮核验 Low-3）：
//   原先它在参数分支**之前** ⇒ 切换失败（退出码 1 / 2）时 stdout 里仍留着这一行
//   ⇒ stdout 不再是「只放成功结果」⇒ 与姊妹 helper `imsrc` **不一致**（同模式漏改）。
print("当前键盘输入源: \(prop(cur, kTISPropertyLocalizedName))  [\(prop(cur, kTISPropertyInputSourceID))]")
print("可用的中文/拼音输入源：")
if let arr = TISCreateInputSourceList(nil, false)?.takeRetainedValue() as? [TISInputSource] {
    for s in arr {
        let id = prop(s, kTISPropertyInputSourceID), name = prop(s, kTISPropertyLocalizedName)
        if id.contains("SCIM") || id.contains("doubao") || name.contains("拼音") || name.contains("豆包") || name.contains("简拼") {
            print("  \(name)  [\(id)]")
        }
    }
}
