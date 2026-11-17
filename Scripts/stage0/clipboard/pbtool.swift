// pbtool —— 类型感知的剪贴板备份 / 恢复
//
// 用途：把剪贴板**逐个 UTI** 落盘成一份备份，再原样恢复回去。
//   ⇒ 这正是「只备份文本 ⇒ 图片被静默销毁」那个坑的解法：
//      每种类型各存一份，恢复时逐类型写回。
// 用法：swiftc -O -o pbtool pbtool.swift
//       ./pbtool dump <目录> [pasteboard 名称]
//       ./pbtool restore <目录> [pasteboard 名称]
//       ⚠️ **第三个参数（pasteboard 名称）是本轮新增的**：
//          省略 ⇒ 用**系统通用剪贴板**（会覆盖用户剪贴板！）；
//          给了名字 ⇒ 用一个**私有 pasteboard** ⇒ **完全不碰**用户剪贴板
//          （自测与「不想动用户数据」的实验都走这条）。
// 依赖：macOS
// 副作用：
//   · dump：**只读**剪贴板（但备份目录里是**用户剪贴板的内容** ⇒ 目录必须按隐私数据对待）。
//   · restore：⚠️ **清空剪贴板并重写** ⇒ 期间用户复制的内容会丢。
// ⚠️ 备份目录含明文 ⇒ 不要入库、不要留在共享机器上，用完即删。
//
// 退出码（**全部**在此列出 —— 机器判读只看退出码，漏一项就等于没定义）：
//   0 = 成功（dump 或 restore 全部完成）
//   2 = 用法错误（参数不足）或未知模式
//   3 = restore 时 manifest 读不到 / 解析失败 / 结构不对
//   4 = restore 时**部分**类型恢复失败（**失败清单走 stderr**）
//   5 = dump 时写备份文件 / manifest 失败（⇒ 不产出一份残缺的备份）
//
// ⚠️ **stdout / stderr 约定**（2026-11-16 第六轮独立核验 L-1）：
//   stdout **只放成功结果** ⇒ `cmd | grep 成功标志` 不会把失败信息当结果。
//   ⇒ restore 失败时**不再**打印「restore ok」（那句话在失败时是**假的**），
//     失败清单改走 stderr。
import AppKit
import Foundation

// 类型感知的剪贴板备份/恢复：逐个 UTI 落盘 + 恢复，避免"只备份文本 ⇒ 图片被静默销毁"
let args = CommandLine.arguments
guard args.count >= 3 else {
    try? FileHandle.standardError.write(
        contentsOf: Data("用法: pbtool dump <目录> [pasteboard 名称] | pbtool restore <目录> [pasteboard 名称]\n".utf8))
    exit(2)
}
let mode = args[1], dir = args[2]
let pbName = args.count > 3 ? args[3] : ""

/// 选剪贴板：不给名字 ⇒ **系统通用剪贴板**（会覆盖用户内容）；
/// 给名字 ⇒ **私有 pasteboard** ⇒ 完全不碰用户剪贴板。
///
/// ⚠️ `NSPasteboard(name:)` 会**按需创建**一个同名 pasteboard
///   （实测：写进去再读出来没问题，且 `NSPasteboard.general` 的 changeCount 不变）。
func selectPasteboard(_ name: String) -> NSPasteboard {
    if name.isEmpty {
        return NSPasteboard.general
    }
    return NSPasteboard(name: NSPasteboard.Name(rawValue: name))
}

if mode == "dump" {
    let fm = FileManager.default
    try? fm.createDirectory(atPath: dir, withIntermediateDirectories: true)
    let pb = selectPasteboard(pbName)
    var manifest: [[String: String]] = []
    for item in pb.pasteboardItems ?? [] {
        for t in item.types {
            let name = t.rawValue.replacingOccurrences(of: "/", with: "_")
            let safe = "item_\(manifest.count)_\(name)"
            if let data = item.data(forType: t) {
                // ⚠️ **不能 `try?` 吞掉写失败** —— 这工具的全部价值就是「备份可信」：
                //   写失败却照样登记进 manifest ⇒ 恢复时会「文件缺失」⇒ 用户的类型静默丢失。
                // ⇒ 写失败 ⇒ 报错退出（退出码 5），不产出一份残缺的备份。
                do {
                    try data.write(to: URL(fileURLWithPath: dir + "/" + safe))
                    manifest.append(["type": t.rawValue, "file": safe, "bytes": String(data.count)])
                } catch {
                    try? FileHandle.standardError.write(
                        contentsOf: Data("❌ 写备份文件失败：\(safe)（\(error.localizedDescription)）\n".utf8))
                    exit(5)
                }
            }
        }
    }
    // 全局类型（不在 pasteboardItems 里的，如 NSFilenamesPboardType）
    for t in pb.types ?? [] {
        if manifest.contains(where: { $0["type"] == t.rawValue }) { continue }
        if let data = pb.data(forType: t) {
            let name = t.rawValue.replacingOccurrences(of: "/", with: "_")
            do {
                try data.write(to: URL(fileURLWithPath: dir + "/" + name))
                manifest.append(["type": t.rawValue, "file": name, "bytes": String(data.count)])
            } catch {
                try? FileHandle.standardError.write(
                    contentsOf: Data("❌ 写备份文件失败：\(name)（\(error.localizedDescription)）\n".utf8))
                exit(5)
            }
        }
    }
    let obj = manifest.map { $0 as [String: Any] }
    // ⚠️ `try!` 会 Swift trap（exit 133 + 零输出）⇒ 改成优雅报错。
    let json: Data
    do {
        json = try JSONSerialization.data(withJSONObject: obj, options: [.prettyPrinted])
        try json.write(to: URL(fileURLWithPath: dir + "/manifest.json"))
    } catch {
        try? FileHandle.standardError.write(
            contentsOf: Data("❌ 写 manifest 失败（\(error.localizedDescription)）\n".utf8))
        exit(5)
    }
    print("dump ok: \(manifest.count) 个类型")
    for m in manifest { print("  \(m["type"] ?? "?")  \(m["bytes"] ?? "?")B") }
    if manifest.isEmpty { print("  （剪贴板为空）") }
    exit(0)
}

if mode == "restore" {
    let fm = FileManager.default
    guard let data = fm.contents(atPath: dir + "/manifest.json") else {
        try? FileHandle.standardError.write(contentsOf: Data("❌ manifest 读不到：\(dir)/manifest.json\n".utf8))
        exit(3)
    }
    // ⚠️ `try!` 会 Swift trap ⇒ 改成优雅报错（退出码 3）。
    let obj: [[String: Any]]
    do {
        guard let parsed = try JSONSerialization.jsonObject(with: data) as? [[String: Any]] else {
            try? FileHandle.standardError.write(
                contentsOf: Data("❌ manifest 结构不对（期望 [[String: Any]]）\n".utf8))
            exit(3)
        }
        obj = parsed
    } catch {
        try? FileHandle.standardError.write(
            contentsOf: Data("❌ manifest 解析失败（\(error.localizedDescription)）\n".utf8))
        exit(3)
    }
    let pb = selectPasteboard(pbName)
    pb.clearContents()
    var restored = 0, failed: [String] = []
    for entry in obj {
        guard let ty = entry["type"] as? String, let f = entry["file"] as? String else {
            // ⚠️⚠️ **结构不合法的条目必须计入失败**，不能静默跳过
            //   （2026-11-16 第五轮核验 L6）：原先 `continue` ⇒ 这类条目**既没恢复、
            //   也没报错**，而最后仍打印「restore ok: 恢复 N 个类型」并**退出 0**
            //   ⇒ 用户的某种表示**静默丢失** ⇒ 假绿。
            failed.append("（条目结构不合法：缺 type 或 file）")
            continue
        }
        let path = dir + "/" + f
        guard let d = fm.contents(atPath: path) else { failed.append(ty + "（文件缺失）"); continue }
        if pb.setData(d, forType: NSPasteboard.PasteboardType(ty)) { restored += 1 } else { failed.append(ty + "（setData 失败）") }
    }
    // ⚠️⚠️ **失败时绝不打印「restore ok」**（2026-11-16 第六轮独立核验 L-1）：
    //   原先**无条件**先打印「restore ok: 恢复 N 个类型」，失败清单也走 stdout
    //   ⇒ `pbtool restore … | grep "restore ok"` 在**失败**时照样命中 ⇒ 假绿。
    // ⇒ 成功才走 stdout；失败清单一律走 stderr。
    if failed.isEmpty {
        print("restore ok: 恢复 \(restored) 个类型")
        exit(0)
    }
    try? FileHandle.standardError.write(
        contentsOf: Data("❌ restore FAILED：恢复 \(restored) 个，失败 \(failed.count) 个 ⇒ \(failed.joined(separator: ", "))\n".utf8))
    exit(4)
}
try? FileHandle.standardError.write(contentsOf: Data("❌ 未知模式：\(mode)\n".utf8)); exit(2)
