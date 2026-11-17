// winshot —— 列某个 owner 的窗口并按**窗口**截图
//
// 用途：只截目标窗口（不拍用户屏幕上的其它内容 ⇒ 隐私）。
// 用法：swiftc -O -o winshot winshot.swift && ./winshot <owner> [输出 PNG 路径]
//       退出码：0 = 截到了；2 = 没有匹配的窗口；1 = 参数不足 / 截图失败
// 依赖：macOS；**需要屏幕录制权限**
// 副作用：写一个 PNG 文件；**不改动**被截的 App。
//
// ⚠️ **stdout / stderr 约定**（2026-11-16 第六轮独立核验 L-5）：
//   stdout **只放成功结果** ⇒ `cmd | grep 成功标志` 不会把失败信息当结果。
//   · 列表模式（不给输出路径）⇒ 窗口清单走 stdout（它就是成功结果）
//   · 截图模式（给了输出路径）⇒ 窗口清单是**诊断信息** ⇒ 走 stderr
//     （否则截图失败时 stdout 里已经躺着窗口清单 ⇒ grep 会误判成功）
//
// ⚠️ **为什么用 `screencapture -l<窗口号>` 而不是 `CGWindowListCreateImage`**：
//   `CGWindowListCreateImage` 在当前 SDK（Xcode 27.2 / macOS 27）里被标记为
//   **unavailable**（"Please use ScreenCaptureKit instead"）⇒ **编译不过**。
//   ⇒ 改用系统自带的 `screencapture -l<windowID>`：按**窗口号**截，
//     同样只截那一个窗口 ⇒ 达到「不拍到用户其它内容」的目的。
//   ⚠️ 差异：原实现用 `.optionIncludingWindow` 且截的是**区域**；
//     新实现按窗口号截，窗口被遮挡时也能拿到它，但**不再裁到窗口区域**。
//   ⚠️ 若将来要换成 ScreenCaptureKit（SCStream / SCContentFilter），那是异步 API，
//     需要重写整个截图流程 —— 见 `Scripts/stage0/README.md` 的「已知缺口」。
import AppKit
import CoreGraphics
import Foundation

// ⚠️ 参数缺失 / 非法 ⇒ **优雅报错**（退出码 2），不是 Swift trap：
//   trap 是 exit 133，而 stdout 是块缓冲 ⇒ 崩了连提示都吐不出来
//   ⇒ 调用方只看到「零输出 + 133」⇒ 静默失败。
//   （2026-11-16 第二轮独立核验在 pxdiff 上抓到过同类问题）
guard CommandLine.arguments.count > 1 else {
    try? FileHandle.standardError.write(contentsOf: Data("用法: winshot <owner> [输出 PNG 路径]\n".utf8))
    exit(2)
}
let owner = CommandLine.arguments[1]

let outPath = CommandLine.arguments.count > 2 ? CommandLine.arguments[2] : ""

// ⚠️⚠️ **失败必须说清原因**（2026-11-16 第六轮独立核验 L-5）：
//   原先这里 `else { exit(1) }` ⇒ **静默失败**（无 stdout、无 stderr、无原因）
//   ⇒ 调用方只看到「退出码 1」⇒ 不知道是权限问题还是别的。
guard let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] else {
    try? FileHandle.standardError.write(
        contentsOf: Data("❌ 拿不到窗口列表（CGWindowListCopyWindowInfo 返回 nil）—— 多半是**屏幕录制权限**没给\n".utf8))
    exit(1)
}

var wins: [(name: String, layer: Int, id: Int, bounds: [String: Any])] = []
for w in list {
    let o = w[kCGWindowOwnerName as String] as? String ?? ""
    if o.lowercased().contains(owner.lowercased()) {
        let layer = w[kCGWindowLayer as String] as? Int ?? -1
        let name = w[kCGWindowName as String] as? String ?? "(无名)"
        let wid = w[kCGWindowNumber as String] as? Int ?? -1
        let b = w[kCGWindowBounds as String] as? [String: Any] ?? [:]
        wins.append((name, layer, wid, b))
    }
}

func describeWindow(_ w: (name: String, layer: Int, id: Int, bounds: [String: Any])) -> String {
    "窗口: name=\(w.name) layer=\(w.layer) id=\(w.id) bounds=\(w.bounds)"
}

if outPath.isEmpty {
    // ── 列表模式：窗口清单就是**成功结果** ⇒ stdout ──
    for w in wins { print(describeWindow(w)) }
    if wins.isEmpty {
        try? FileHandle.standardError.write(contentsOf: Data("（无窗口）\n".utf8))
        exit(2)
    }
    exit(0)
}

// ── 截图模式：窗口清单是**诊断信息** ⇒ stderr（stdout 只留给成功结果）──
for w in wins {
    try? FileHandle.standardError.write(contentsOf: Data((describeWindow(w) + "\n").utf8))
}
guard let target = wins.first(where: { $0.id > 0 }) else {
    try? FileHandle.standardError.write(contentsOf: Data("（无可截的窗口 —— 拿不到窗口号）\n".utf8))
    exit(2)
}

// ⚠️ `screencapture -l` 按窗口号截 ⇒ 不会把屏幕上的其它内容拍进来。
let proc = Process()
proc.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")
proc.arguments = ["-x", "-l\(target.id)", outPath]
do {
    try proc.run()
    proc.waitUntilExit()
} catch {
    // ⚠️ 失败信息走 **stderr**（stdout 只放成功结果）。
    try? FileHandle.standardError.write(contentsOf: Data("screencapture 启动失败: \(error)\n".utf8))
    exit(1)
}
if proc.terminationStatus == 0 {
    // ⚠️⚠️⚠️ **退出码 0 不等于「截到了图」**（2026-11-16 第六轮独立核验 M-1，Med）：
    //   `screencapture` 在**目标路径不可写**时（目录不存在 / 无权限）会
    //   **自己退出 0**，只把「cannot write file to intended destination」打到 stderr
    //   ⇒ 只看 `terminationStatus` ⇒ 走成功分支、打印「已截图」、
    //     而 **PNG 根本不存在** ⇒ **假绿**（自测可复现）。
    // ⇒ 必须**再验一次产物**：文件存在 **且** 字节数 > 0。
    let fm = FileManager.default
    var size = 0
    var exists = false
    if let attrs = try? fm.attributesOfItem(atPath: outPath), let n = attrs[.size] as? NSNumber {
        exists = true
        size = n.intValue
    }
    guard exists, size > 0 else {
        try? FileHandle.standardError.write(
            contentsOf: Data(
                "❌ screencapture 退出码 0，但**没有产出图片**（文件不存在或大小为 0）⇒ 目标路径不可写？\n"
                    .utf8))
        exit(1)
    }
    print("已截图（窗口 id=\(target.id)，\(size) 字节）-> \(outPath)")
} else {
    // ⚠️ 失败信息走 **stderr**（stdout 只放成功结果）。
    try? FileHandle.standardError.write(
        contentsOf: Data("screencapture 失败（退出码 \(proc.terminationStatus)）—— 多半是**屏幕录制权限**没给\n".utf8))
    exit(1)
}
