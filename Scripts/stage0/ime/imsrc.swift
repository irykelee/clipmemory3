// imsrc —— 列出 / 切换键盘输入源（通用版）
//
// 用法：swiftc -O -o imsrc imsrc.swift
//       ./imsrc                # 当前输入源 + 全部可用输入源
//       ./imsrc <id 或名称>    # 切换
//       退出码：0 = 切换成功；1 = 切换**失败**（TISSelectInputSource 报错）；
//                 2 = 列表里没有该输入源
// 依赖：macOS
// 副作用：⚠️ 切换**系统键盘输入源**（影响用户当前输入）。
import Carbon
import Foundation
// 列出/切换当前键盘输入源
func currentSource() -> TISInputSource? {
    TISCopyCurrentKeyboardInputSource().takeRetainedValue()
}
func listSources() -> [(String, String)] {
    let props = [kTISPropertyInputSourceID as String: true] as CFDictionary
    guard let arr = TISCreateInputSourceList(props, false)?.takeRetainedValue() as? [TISInputSource] else { return [] }
    return arr.compactMap { src in
        guard let idPtr = TISGetInputSourceProperty(src, kTISPropertyInputSourceID) else { return nil }
        let id = Unmanaged<CFString>.fromOpaque(idPtr).takeUnretainedValue() as String
        let namePtr = TISGetInputSourceProperty(src, kTISPropertyLocalizedName)
        let name = namePtr.map { Unmanaged<CFString>.fromOpaque($0).takeUnretainedValue() as String } ?? id
        return (id, name)
    }
}
if CommandLine.arguments.count > 1 {
    let want = CommandLine.arguments[1]
    if let src = listSources().first(where: { $0.0 == want || $0.1 == want }) {
        let props = [kTISPropertyInputSourceID as String: true] as CFDictionary
        let arr = TISCreateInputSourceList(props, false)?.takeRetainedValue() as? [TISInputSource] ?? []
        for s in arr {
            if let p = TISGetInputSourceProperty(s, kTISPropertyInputSourceID) {
                // ⚠️ `UnsafePointer(p)` 在 Swift 6 下**不再匹配**（p 已经是 UnsafePointer<CFString>）
                // ⇒ 直接用 p。
                let idPtr = p
                if Unmanaged<CFString>.fromOpaque(idPtr).takeUnretainedValue() as String == src.0 {
                    let ok = TISSelectInputSource(s)
                    // ⚠️⚠️ **退出码必须区分「成功」与「失败」**（2026-11-16 第五轮核验 M1）：
                    //   原先这里**无条件** `exit(0)` ⇒ 切换失败也报「成功」
                    //   ⇒ 任何按退出码判断的调用方都会把失败当成功
                    //   （与本项目要消灭的「失败也报成功」完全同型）。
                    // ⚠️ **失败信息走 stderr**（2026-11-16 第六轮核验 L1）：
                    //   stdout 只放成功结果 ⇒ `grep "成功"` 不会命中失败那一次。
                    if ok == noErr {
                        print("切换到 \(src.1) [\(src.0)] ⇒ 成功")
                        exit(0)
                    }
                    try? FileHandle.standardError.write(
                        contentsOf: Data("❌ 切换失败（OSStatus \(ok)）：\(src.1) [\(src.0)]\n".utf8))
                    exit(1)
                }
            }
        }
        // ⚠️ 失败信息走 **stderr**（stdout 只放成功结果）。
        try? FileHandle.standardError.write(
            contentsOf: Data("❌ 未找到可切换的源：\(want)\n".utf8))
        exit(2)
    }
    // ⚠️⚠️ **找不到就必须退出非 0**（2026-11-16 第五轮核验 M1）：
    //   原先这里只 `print` 就**继续往下走**，最后**退出 0**
    //   ⇒ 「列表里没有」与「切换成功」在退出码上**无法区分** ⇒ 假绿。
    //   ⇒ 退出码 2 = 没找到（与文件头约定一致）。
    // ⚠️ 失败信息走 **stderr**（stdout 只放成功结果）。
    try? FileHandle.standardError.write(
        contentsOf: Data("❌ 列表里没有：\(want)\n".utf8))
    exit(2)
}
print("当前输入源：")
if let c = currentSource() {
    // ⚠️ `TISGetInputSourceProperty` **没有** out-param 重载 ⇒ 不能再传 `&idPtr`。
    let idPtr = TISGetInputSourceProperty(c, kTISPropertyInputSourceID)
    let id = idPtr.map { Unmanaged<CFString>.fromOpaque($0).takeUnretainedValue() as String } ?? "?"
    let namePtr = TISGetInputSourceProperty(c, kTISPropertyLocalizedName)
    let name = namePtr.map { Unmanaged<CFString>.fromOpaque($0).takeUnretainedValue() as String } ?? "?"
    print("  \(name)  [\(id)]")
}
print("\n可用输入源：")
for (id, name) in listSources() { print("  \(name)  [\(id)]") }
