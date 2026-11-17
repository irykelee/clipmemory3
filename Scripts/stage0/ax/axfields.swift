// axfields —— 列出指定 App 所有文本输入区的当前值
//
// 用途：检查「我是否在用户的输入框里留下了残留」（探针误触的体检工具）。
// 用法：swiftc -O -o axfields axfields.swift && ./axfields <App 名或 bundle id 片段>
// 依赖：macOS；**需要辅助功能权限**
// 副作用：**只读**（但会打印用户输入框里的内容 ⇒ 输出不要进日志、不要入库）。
// ⚠️ 输出含用户文本 ⇒ 仅在本地终端看，不要贴进仓库或 issue。
import AppKit
import ApplicationServices
import Foundation
// 列出指定 App 所有文本输入区的当前值（用于检查我是否在用户输入框留下了残留）
// ⚠️ 参数缺失 / 非法 ⇒ **优雅报错**（退出码 2），不是 Swift trap：
//   trap 是 exit 133，而 stdout 是块缓冲 ⇒ 崩了连提示都吐不出来
//   ⇒ 调用方只看到「零输出 + 133」⇒ 静默失败。
//   （2026-11-16 第二轮独立核验在 pxdiff 上抓到过同类问题）
guard CommandLine.arguments.count > 1 else {
    try? FileHandle.standardError.write(contentsOf: Data("用法: axfields <App 名或 bundle id 片段>\n".utf8))
    exit(2)
}
let target = CommandLine.arguments[1]

let apps = NSWorkspace.shared.runningApplications
// ⚠️ **零输出 + 退出码 0 = 静默失败**（2026-11-16 第八轮独立核验 F3）：
//   调用方分不清「该 App 没有输入框」与「App 压根没运行」⇒ 两种情况都要有**可区分**的输出与退出码。
var matchedApps = 0
var fieldCount = 0
for app in apps where app.localizedName?.contains(target) == true || app.bundleIdentifier?.contains(target) == true {
    matchedApps += 1
    let ax = AXUIElementCreateApplication(app.processIdentifier)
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
    var found: [(String, String, AXUIElement)] = []
    func walk(_ e: AXUIElement, _ d: Int) {
        if d > 14 { return }
        let r = s(e, "AXRole")
        if r == "AXTextField" || r == "AXTextArea" {
            found.append((r, s(e, "AXValue"), e))
        }
        for k in kids(e) { walk(k, d+1) }
    }
    walk(ax, 0)
    for (r, v, _) in found where !v.isEmpty {
        print("  \(app.localizedName ?? "?") / \(r) 值=[\(v.prefix(120))]")
        fieldCount += 1
    }
}
// ⚠️ 没匹配到 App ⇒ **失败**（App 可能没运行 / 名字写错了）⇒ 原因走 stderr + 非 0 退出码
if matchedApps == 0 {
    try? FileHandle.standardError.write(
        contentsOf: Data("没有匹配的 App：\(target)（App 未运行，或名字/标识写错了）\n".utf8))
    exit(1)
}
// ⚠️ 匹配到了 App 但**一个非空输入框都没有** ⇒ 合法结果，但**必须显式说出来**
//   （否则仍是「零输出 + 退出码 0」⇒ 调用方仍分不清 ⇒ 静默失败）
if fieldCount == 0 {
    print("（匹配到 \(matchedApps) 个 App，但**没有非空的文本输入区**）")
}
exit(0)
