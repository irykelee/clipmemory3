//! 阶段 0 能力探针（G0-2 / G0-3 / G0-6 的采集工具）。
//!
//! 用法：
//!   stage0-probe                 # 只读探测，**不改动用户剪贴板**（本机交互验证用这个）
//!   stage0-probe --write-back    # 额外做一次「写回 + 再捕获」往返一致性验证（CI 用）
//!
//! 输出：单行 JSON（多行美化），**只含元数据与长度，不含剪贴板内容**。

#[cfg(target_os = "macos")]
mod plat {
    pub use platform_macos::probe;
}

#[cfg(target_os = "windows")]
mod plat {
    pub use platform_windows::probe;
}

#[cfg(target_os = "linux")]
mod plat {
    pub use platform_linux::probe;
}

fn main() {
    let write_back = std::env::args().any(|a| a == "--write-back");
    let report = plat::probe(write_back);
    println!("{}", report.to_json());
}
