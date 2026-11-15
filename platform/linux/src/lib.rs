//! Linux 适配器（阶段 0 骨架）。
//!
//! 剪贴板层走 `platform-common`（arboard → X11 / Wayland clipboard）；
//! 阶段 1 将在此承载 **Secret Service 根密钥、X11 / Wayland 热键与回贴、桌面集成**。

use core::ProbeReport;

/// 平台标识。
pub const PLATFORM_ID: &str = "linux";

/// 显示服务器/窗口系统。
pub const DISPLAY_SERVER: &str = "X11 / Wayland";

/// 该平台尚未验证的能力（阶段 0 收尾时逐项清空）。
pub const UNVERIFIED: &[&str] = &[
    "全局热键（X11 / Wayland portal）",
    "先前焦点恢复",
    "自动回贴（XTEST / Wayland 不保证）",
    "Secret Service 生物识别 ACL",
];

/// 阶段 0 能力探测入口。
pub fn probe(write_back: bool) -> ProbeReport {
    platform_common::run_probe(PLATFORM_ID, DISPLAY_SERVER, UNVERIFIED, write_back)
}
