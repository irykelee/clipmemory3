// axfocus —— 把键盘焦点打进指定 App 的文本输入区
//
// 用途：给「合成按键」准备落点 —— 只有目标控件真的拿到 AXFocused，按键才会落在它身上。
// 用法：swiftc -O -o axfocus axfocus.swift && ./axfocus <bundle id>
//       退出码：0 = 找到并聚焦了至少一个文本区；2 = 一个都没找到；
//               1 = App 未运行 **或** 找到了文本区但**一个都没聚焦成功**
// 依赖：macOS；**需要辅助功能权限**
// 副作用：⚠️ **会改变前台 App 的键盘焦点**。
//   ⚠️ 合成按键是**会话级**投递 ⇒ 落到「当时的前台 App」，无视本脚本设的目标。
//   ⇒ 设完焦点后**必须确认前台 App 仍是目标**，再发按键。
import AppKit
import ApplicationServices
import Foundation
// 找到指定 App 的文本输入区并把键盘焦点打进去（AX 已授权）
// ⚠️ 参数缺失 / 非法 ⇒ **优雅报错**（退出码 2），不是 Swift trap：
//   trap 是 exit 133，而 stdout 是块缓冲 ⇒ 崩了连提示都吐不出来
//   ⇒ 调用方只看到「零输出 + 133」⇒ 静默失败。
//   （2026-11-16 第二轮独立核验在 pxdiff 上抓到过同类问题）
guard CommandLine.arguments.count > 1 else {
    try? FileHandle.standardError.write(contentsOf: Data("用法: axfocus <bundle id>\n".utf8))
    exit(2)
}
let bundle = CommandLine.arguments[1]

func s(_ e: AXUIElement, _ k: String) -> String {
    var v: CFTypeRef?
    guard AXUIElementCopyAttributeValue(e, k as CFString, &v) == .success else { return "" }
    return (v as? String) ?? ""
}
func kids(_ e: AXUIElement) -> [AXUIElement] {
    var v: CFTypeRef?
    guard AXUIElementCopyAttributeValue(e, "AXChildren" as CFString, &v) == .success, let arr = v as? [AnyObject] else { return [] }
    return arr.map { unsafeBitCast($0, to: AXUIElement.self) }
}
let apps = NSWorkspace.shared.runningApplications
guard let app = apps.first(where: { $0.bundleIdentifier == bundle }) else {
    // ⚠️ **失败信息一律走 stderr**（stdout 只放成功结果 ⇒ 2026-11-16 第七轮核验 D 项）。
    try? FileHandle.standardError.write(contentsOf: Data("App 未运行：\(bundle)\n".utf8))
    exit(1)
}
let ax = AXUIElementCreateApplication(app.processIdentifier)
var targets: [AXUIElement] = []
func walk(_ e: AXUIElement, _ d: Int) {
    if d > 12 { return }
    let r = s(e, "AXRole")
    if r == "AXTextArea" || r == "AXTextField" { targets.append(e) }
    for k in kids(e) { walk(k, d+1) }
}
walk(ax, 0)
// ⚠️ **stdout 只放成功结果** ⇒ 「一个都没找到」是**失败** ⇒ 原因走 stderr + 退出码 2
//   （2026-11-16 第八轮独立核验 F1：原先 `print("找到文本输入区 0 个")` 走 stdout
//    ⇒ 失败路径的 stdout 里也混着结果 ⇒ 下游 `cmd | grep` 可能把失败当成成功 ⇒ 假绿）
if targets.isEmpty {
    try? FileHandle.standardError.write(
        contentsOf: Data("找到文本输入区 0 个：\(bundle) 没有 AXTextField / AXTextArea\n".utf8))
    exit(2)
}
print("找到文本输入区 \(targets.count) 个")
var focused = 0
for (i, t) in targets.enumerated() {
    let ok = AXUIElementSetAttributeValue(t, kAXFocusedAttribute as CFString, true as CFBoolean)
    if ok == .success {
        focused += 1
        print("  focus[\(i)] role=\(s(t,"AXRole")) ⇒ 已聚焦")
    } else {
        // ⚠️ **失败原因走 stderr**（stdout 只放成功结果）
        try? FileHandle.standardError.write(
            contentsOf: Data("  focus[\(i)] role=\(s(t,"AXRole")) ⇒ 聚焦失败(\(ok.rawValue))\n".utf8))
    }
}
// ⚠️ 找到了控件却**一个都没聚焦成功** ⇒ 也是失败（退出码不许说谎）
if focused == 0 {
    try? FileHandle.standardError.write(
        contentsOf: Data("找到文本输入区 \(targets.count) 个，但**一个都没聚焦成功** ⇒ 不能发按键\n".utf8))
    exit(1)
}
exit(0)
