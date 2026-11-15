//! macOS 适配器（阶段 0 骨架）。
//!
//! 剪贴板层走 `platform-common`（arboard → objc2 → NSPasteboard）；
//! 阶段 1 将在此承载 **Keychain 根密钥、Vision OCR、全局热键、焦点恢复、Sparkle**。

use core::ProbeReport;

/// 平台标识。
pub const PLATFORM_ID: &str = "macos";

/// 显示服务器/窗口系统。
pub const DISPLAY_SERVER: &str = "aqua";

/// 该平台尚未验证的能力（阶段 0 收尾时逐项清空）。
pub const UNVERIFIED: &[&str] = &[
    "全局热键（Carbon → SwiftUI 菜单命令）",
    "先前焦点恢复",
    "自动回贴（写回 + 模拟 ⌘V）",
    "Keychain 生物识别 ACL",
];

/// 阶段 0 能力探测入口。
pub fn probe(write_back: bool) -> ProbeReport {
    platform_common::run_probe(PLATFORM_ID, DISPLAY_SERVER, UNVERIFIED, write_back)
}
