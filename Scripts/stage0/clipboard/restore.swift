// restore —— 往 2.x 的 UserDefaults 里写一个键
//
// 用途：G0-1 第 5 项（权限撤销）那轮的实验辅助 —— 直接改 2.x 的偏好设置，
//       用来模拟「授权被撤销后 App 的表现」。
// 用法：swiftc -O -o restore restore.swift && ./restore <key> <文件路径>
//       写入的是 CFPreferences 的 **com.clipmemory.app** ⇒ 是 **2.x 真实 App 的偏好域**。
// 依赖：macOS
// 副作用：⚠️⚠️ **直接改用户真实的 2.x App 偏好设置**（不是测试沙箱）。
//   ⇒ 只在**明确要测权限撤销**时用；用完记得恢复原值。
//   ⇒ 不确定时**不要跑**。
import Foundation
let args = CommandLine.arguments
// ⚠️ 参数缺失 ⇒ **优雅报错**（退出码 2），不是静默退出。
guard args.count >= 3 else {
    try? FileHandle.standardError.write(contentsOf: Data("用法: restore <key> <文件路径>\n".utf8))
    exit(2)
}
let key = args[1], path = args[2]
// ⚠️ 文件读不到 ⇒ **优雅报错**（退出码 1），不是 Swift trap（exit 133 + 零输出）。
//   这个脚本会写**用户真实的 2.x 偏好设置** ⇒ 静默崩掉会让人以为「写成功了」。
let data: Data
do {
    data = try Data(contentsOf: URL(fileURLWithPath: path))
} catch {
    try? FileHandle.standardError.write(
        contentsOf: Data("❌ 读不到文件：\(path)（\(error.localizedDescription)）\n".utf8))
    exit(1)
}
CFPreferencesSetAppValue(key as CFString, data as CFData, "com.clipmemory.app" as CFString)
let ok = CFPreferencesAppSynchronize("com.clipmemory.app" as CFString)
// ⚠️ **成功才走 stdout**；失败信息一律走 stderr
//   （stdout 只放成功结果 ⇒ 2026-11-16 第七轮核验 D 项）。
// ⚠️ **同步失败必须非 0 退出** —— 这个脚本写的是**用户真实的 2.x 偏好域**，
//   同步失败意味着「写进去的值可能没落盘」⇒ 退出码 0 会让人以为成功了。
if !ok {
    try? FileHandle.standardError.write(
        contentsOf: Data("❌ CFPreferencesAppSynchronize 失败 ⇒ 偏好可能没落盘\n".utf8))
    exit(1)
}
print("写入 \(key) = \(data.count) 字节，同步=成功")
