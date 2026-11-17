// pxdiff —— 两张 PNG 逐像素 diff，输出发生变化的矩形区域
//
// 用途：定位「新出现的状态栏图标」「深浅色切换后哪些像素变了」这类差异。
// 用法：swiftc -O -o pxdiff pxdiff.swift && ./pxdiff <A.png> <B.png>
//
// 退出码：
//   0  比对完成（变化像素数与区域打印在 **stdout**）
//   1  **无法比对**（文件读不了 / 不是图片 / 尺寸不同 / 位深不同）—— 原因打印在 **stderr**
//   2  用法错误（参数不足）
//
// 依赖：macOS
// 副作用：**只读**（只打印坐标，不写文件）。
import AppKit
import Foundation

/// 把诊断信息写到 **stderr**。
///
/// ⚠️ 为什么必须走 stderr（2026-11-16 第二轮独立核验发现）：
///   原先把「位深不同」这类**失败原因**也 `print` 到 stdout ⇒
///   脚本里 `cmd | grep 成功标志` 的判据会把失败信息当成结果 ⇒ **假绿**。
///   ⇒ 失败原因一律 stderr；stdout 只放「成功时的结果」。
func eprint(_ msg: String) {
    try? FileHandle.standardError.write(contentsOf: Data((msg + "\n").utf8))
}

let args = CommandLine.arguments
guard args.count >= 3 else {
    eprint("用法: pxdiff <A.png> <B.png>")
    exit(2)
}

/// 读入图片；读不了就报错退出（**不 trap**）。
///
/// ⚠️ 2026-11-16 第二轮独立核验发现：原先这里是 `NSImage(contentsOfFile:)!`
///   —— 文件不存在 / 不是图片 ⇒ **强制解包失败 ⇒ Swift trap（exit 133）**，
///   而 stdout 是块缓冲 ⇒ 崩了连错误信息都吐不出来 ⇒ 用户只看到「零输出 + 133」。
///   ⇒ 现在一律 graceful 报错 + exit 1。
func loadImage(_ path: String) -> NSImage? {
    guard let img = NSImage(contentsOfFile: path) else {
        eprint("❌ 无法读取图片：\(path)（文件不存在 / 不是可解码的图片）")
        return nil
    }
    return img
}

/// 返回 (宽, 高, 每行字节数, 每像素字节数, 像素数据)
///
/// ⚠️ **每像素字节数不能写死 4**（2026-11-16 独立核验发现）：
/// 灰度 / 调色板 / 1-bit 的 PNG 解码后是 **1–3 字节/像素**
/// ⇒ 写死 4 会让下标越界 ⇒ **Swift trap（exit 133）**，
///   而 stdout 是**块缓冲** ⇒ 崩了连前面那行「尺寸 A = …」都丢失 ⇒ 用户看到**零输出**。
///
/// ⚠️ **两张图各用自己的行步长与像素步长** —— 位深/对齐不同时不能混用。
func pixels(_ img: NSImage, path: String) -> (w: Int, h: Int, rowBytes: Int, bpp: Int, data: [UInt8])? {
    guard let tiff = img.tiffRepresentation else {
        eprint("❌ 无法把 \(path) 转成 TIFF 表示")
        return nil
    }
    guard let rep = NSBitmapImageRep(data: tiff) else {
        eprint("❌ 无法把 \(path) 的 TIFF 解码成位图")
        return nil
    }
    guard let base = rep.bitmapData else {
        eprint("❌ \(path) 的位图没有像素数据")
        return nil
    }
    // ⚠️ Swift 6 下 `[UInt8](rep.bitmapData!)` **编译不过**
    //（`UnsafeMutablePointer` → `Array` 的初始化标签变成了 `_immutableCocoaArray:`）
    // ⇒ 改用 `UnsafeBufferPointer` 显式取。
    let rowBytes = Int(rep.bytesPerRow)
    let count = rowBytes * Int(rep.pixelsHigh)
    let buf = UnsafeBufferPointer(start: base, count: count)
    let bpp = Int(rep.bitsPerPixel + 7) / 8
    return (rep.pixelsWide, rep.pixelsHigh, rowBytes, bpp, Array(buf))
}

guard let imgA = loadImage(args[1]), let imgB = loadImage(args[2]) else {
    exit(1)
}
guard let pa = pixels(imgA, path: args[1]), let pb = pixels(imgB, path: args[2]) else {
    exit(1)
}

// ⚠️ **stdout 只放「成功时的结果」** ⇒ 尺寸 banner 放在**所有 guard 之后**打印。
//   否则失败路径的 stdout 里也混着「尺寸 A = …」⇒ 下游 `cmd | grep 成功标志`
//   可能把失败输出当成结果（假绿）。
//   失败时需要的尺寸信息一律走 **stderr**（见下面两条 guard）。
guard pa.w == pb.w, pa.h == pb.h else {
    eprint(
        "❌ 两张图尺寸不同（A = \(pa.w)x\(pa.h)，B = \(pb.w)x\(pb.h)）"
            + "⇒ 无法逐像素比对（请先裁剪到同一尺寸）"
    )
    exit(1)
}
guard pa.bpp == pb.bpp else {
    eprint(
        "❌ 两张图的位深不同（A = \(pa.w)x\(pa.h) @ \(pa.bpp) 字节/像素，"
            + "B = \(pb.w)x\(pb.h) @ \(pb.bpp) 字节/像素）"
            + "⇒ 无法逐像素比对（不做瞎猜）"
    )
    exit(1)
}

print(
    "尺寸 A = \(pa.w)x\(pa.h) (bytesPerRow=\(pa.rowBytes), 字节/像素=\(pa.bpp))  "
        + "B = \(pb.w)x\(pb.h) (bytesPerRow=\(pb.rowBytes), 字节/像素=\(pb.bpp))"
)

var minX = pa.w, maxX = -1, minY = pa.h, maxY = -1, diffCount = 0
for y in 0..<pa.h {
    for x in 0..<pa.w {
        let i = y * pa.rowBytes + x * pa.bpp
        let j = y * pb.rowBytes + x * pb.bpp
        // ⚠️ 逐**通道**比较（按实际字节/像素数），不是硬编码 RGB 三个通道。
        var differs = false
        for c in 0..<pa.bpp {
            if pa.data[i + c] != pb.data[j + c] { differs = true; break }
        }
        if differs {
            diffCount += 1
            if x < minX { minX = x }; if x > maxX { maxX = x }
            if y < minY { minY = y }; if y > maxY { maxY = y }
        }
    }
}
print("变化像素数 = \(diffCount)")
if maxX >= 0 {
    print(
        "变化区域（像素坐标）: x \(minX)..\(maxX), y \(minY)..\(maxY)  "
            + "⇒ 逻辑坐标 x \(minX/2)..\(maxX/2), y \(minY/2)..\(maxY/2)"
    )
}
