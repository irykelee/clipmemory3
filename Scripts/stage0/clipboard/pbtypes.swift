// pbtypes —— 打印剪贴板当前有哪些类型、以及纯文本前 40 字符
//
// 用途：快速看剪贴板里**到底有哪几种表示**（纯文本 / HTML / 图片 / 文件 URL …）。
// 用法：swiftc -O -o pbtypes pbtypes.swift && ./pbtypes
// 依赖：macOS
// 副作用：**只读**（会打印前 40 个字符 ⇒ 仅本地看）。
import AppKit
import Foundation
let pb = NSPasteboard.general
print("  types =", pb.types?.map { $0.rawValue } ?? [])
print("  string =", (pb.string(forType: .string) ?? "").prefix(40))
