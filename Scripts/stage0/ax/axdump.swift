// axdump —— AX（辅助功能）树转储
//
// 用途：① dump 指定 App 的 AX 树；② 转储系统菜单栏（含状态栏项）并按关键词命中。
// 用法：swiftc -O -o axdump axdump.swift
//       ./axdump app <pid>
//       ./axdump system [关键词]        # 默认关键词 "ClipMemory"
// 依赖：macOS；**需要辅助功能权限**（AXIsProcessTrusted）
// 副作用：**只读** —— 不改动任何 App 的状态、不发按键。
// 证据用途：G0-1 第 3 项（菜单栏）、第 7 项（辅助功能 AX 树）的取证工具。
import AppKit
import ApplicationServices
import Foundation

let args = CommandLine.arguments
// ⚠️ 用法提示走 **stderr**（与其它 helper 一致）⇒ `cmd | grep` 场景不会混进结果流。
guard args.count >= 2 else {
    try? FileHandle.standardError.write(
        contentsOf: Data("用法: axdump app <pid> | axdump system [关键词]\n".utf8))
    exit(2)
}
let mode = args[1]

func strAttr(_ e: AXUIElement, _ key: String) -> String {
    var v: CFTypeRef?
    guard AXUIElementCopyAttributeValue(e, key as CFString, &v) == .success else { return "" }
    if let s = v as? String { return s }
    return ""
}
func elemAttr(_ e: AXUIElement, _ key: String) -> AXUIElement? {
    var v: CFTypeRef?
    guard AXUIElementCopyAttributeValue(e, key as CFString, &v) == .success, v != nil else { return nil }
    return unsafeBitCast(v, to: AXUIElement.self)
}
func children(_ e: AXUIElement) -> [AXUIElement] {
    var v: CFTypeRef?
    guard AXUIElementCopyAttributeValue(e, "AXChildren" as CFString, &v) == .success,
          let arr = v as? [AnyObject] else { return [] }
    return arr.map { unsafeBitCast($0, to: AXUIElement.self) }
}
func dumpTree(_ e: AXUIElement, _ depth: Int, _ out: inout [String], _ maxDepth: Int) {
    if depth > maxDepth { return }
    let role = strAttr(e, "AXRole")
    var line = String(repeating: "  ", count: depth) + "[\(role.isEmpty ? "?" : role)]"
    for (k, label) in [("AXTitle", "title"), ("AXDescription", "desc"), ("AXIdentifier", "id"), ("AXValue", "value")] {
        let s = strAttr(e, k)
        if !s.isEmpty && s.count < 120 { line += " \(label)=\"\(s)\"" }
    }
    out.append(line)
    for k in children(e) { dumpTree(k, depth + 1, &out, maxDepth) }
}

switch mode {
case "app":
    // ⚠️ 参数缺失 / 非法 ⇒ **优雅报错**（退出码 2），不是 Swift trap（exit 133 + 零输出）。
    guard args.count > 2, let pid = Int32(args[2]) else {
        try? FileHandle.standardError.write(contentsOf: Data("用法: axdump app <pid> | axdump system [关键词]\n".utf8))
        exit(2)
    }

    var out = ["=== App AX 树 (pid \(pid)) ==="]
    dumpTree(AXUIElementCreateApplication(pid), 0, &out, 6)
    print(out.joined(separator: "\n"))
case "system":
    let key = args.count > 2 ? args[2] : "ClipMemory"
    let sys = AXUIElementCreateSystemWide()
    var out = ["=== 系统菜单栏（含状态栏项）==="]
    if let mb = elemAttr(sys, "AXMenuBar") {
        dumpTree(mb, 0, &out, 3)
    } else {
        out.append("（拿不到系统 AXMenuBar —— 可能没有辅助功能权限）")
    }
    let hit = out.filter { $0.lowercased().contains(key.lowercased()) }
    out.append("\n=== 命中 \"\(key)\" ===")
    out.append(hit.isEmpty ? "（无命中）" : hit.joined(separator: "\n"))
    print(out.joined(separator: "\n"))
default:
    // ⚠️ 原先是**静默失败**（exit 2 但零原因）⇒ 补 stderr 原因。
    try? FileHandle.standardError.write(contentsOf: Data("❌ 未知模式：\(mode)\n".utf8))
    exit(2)
}
