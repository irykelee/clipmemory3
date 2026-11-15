//! 三平台**同构**的剪贴板层（Stage 0 临时结构）。
//!
//! 阶段 0 要回答的问题是「各平台实际能做到什么」，而剪贴板捕获这一层三平台同构
//! （统一走 `arboard`），故先抽到 common；阶段 1 引入平台特有能力
//! （Keychain / DPAPI / Secret Service、热键、焦点恢复）后，各 `platform/*` crate 会分化。
//!
//! ⚠️ **已知简化**：`arboard` 的 `get_image()` 返回编码后的 PNG/TIFF，**不是** RGBA，
//! 因此图片无法原样写回 ⇒ 阶段 0 只验证**文本**往返，图片写回标记为未验证
//! （见 `docs/design/stage0-support-matrix.md`）。
//!
//! ⚠️ **类型来源**：本 crate 的 `Capture` / `PortError` / `ProbeReport` 一律来自
//! `core`，不得在本文件另定义同义类型 —— 否则三平台「同构」只是口头约定。

use std::time::Instant;

use arboard::{Clipboard, Error as ArboardError};
use core::{Capture, ClipboardPort, ContentKind, PortError, ProbeReport};

/// arboard 错误 → core 的平台无关错误。
///
/// ⚠️ 转换只发生在**适配层** —— core 不认识 arboard，也不该认识。
/// ⚠️ 用函数而非 `impl From` —— Rust 的 orphan rule 禁止为外部 crate 的类型实现 trait
/// （`PortError` 定义在 core，`ArboardError` 定义在 arboard，两者都不是本地类型）。
fn port_err(e: ArboardError) -> PortError {
    PortError::new(e.to_string())
}

/// 捕获到的原始载荷（可能含明文 —— 严禁进入日志）。
#[derive(Debug, Clone, PartialEq, Eq)]
enum Payload {
    Text(String),
}

/// 基于 arboard 的剪贴板实现。
///
/// ⚠️ `last` 里存的是**明文** ⇒ 该结构不得被 `Debug` 打印到日志。
/// 故此类型**刻意不 derive Debug**（`Payload` 虽然 derive 了，但只在本模块内使用）。
pub struct ArboardClipboard {
    inner: Clipboard,
    last: Option<Payload>,
    platform_id: &'static str,
}

impl ArboardClipboard {
    pub fn new(platform_id: &'static str) -> Result<Self, PortError> {
        Ok(Self {
            inner: Clipboard::new().map_err(port_err)?,
            last: None,
            platform_id,
        })
    }
}

impl ClipboardPort for ArboardClipboard {
    fn capture(&mut self) -> Result<Capture, PortError> {
        let mut kind = ContentKind::Empty;
        let mut text_len = 0usize;
        let mut image_len = 0usize;

        match self.inner.get_text() {
            Ok(text) => {
                kind = ContentKind::Text;
                text_len = text.len();
                self.last = Some(Payload::Text(text));
            }
            Err(_) => {
                self.last = None;
            }
        }

        if let Ok(img) = self.inner.get_image() {
            image_len = img.bytes.len();
            if kind == ContentKind::Empty {
                kind = ContentKind::Image;
            }
        }

        Ok(Capture {
            kind,
            text_len,
            image_len,
        })
    }

    fn write_back(&mut self) -> Result<(), PortError> {
        match &self.last {
            Some(Payload::Text(text)) => {
                self.inner.set_text(text.as_str()).map_err(port_err)?;
                Ok(())
            }
            None => Err(PortError::new("没有可写回的内容")),
        }
    }

    fn write_text(&mut self, text: &str) -> Result<(), PortError> {
        self.inner.set_text(text).map_err(port_err)
    }

    fn clear(&mut self) -> Result<(), PortError> {
        self.inner.clear().map_err(port_err)
    }

    fn platform_id(&self) -> &'static str {
        self.platform_id
    }
}

/// 计时包装（微秒）。
pub fn elapsed_us(start: Instant) -> u128 {
    start.elapsed().as_micros()
}

/// 运行一次能力探测。
///
/// `write_back` 为 false 时**只读**，绝不改动用户剪贴板 —— 本机交互验证默认走这条。
pub fn run_probe(
    platform: &'static str,
    declared_display: &'static str,
    unverified: &[&'static str],
    write_back: bool,
) -> ProbeReport {
    let display_server = detect_display_server(platform, declared_display);

    let init_start = Instant::now();
    let mut cb = match ArboardClipboard::new(platform) {
        Ok(cb) => cb,
        Err(e) => {
            return ProbeReport {
                platform,
                display_server,
                clipboard_readable: false,
                kind: ContentKind::Empty,
                text_len: 0,
                image_len: 0,
                init_us: elapsed_us(init_start),
                capture_us: 0,
                write_back_attempted: false,
                write_back_ok: None,
                roundtrip_ok: None,
                error: Some(format!("剪贴板不可用: {e}")),
                unverified: unverified.to_vec(),
            };
        }
    };
    let init_us = elapsed_us(init_start);

    let cap_start = Instant::now();
    let capture = match cb.capture() {
        Ok(c) => c,
        Err(e) => {
            return ProbeReport {
                platform,
                display_server,
                clipboard_readable: false,
                kind: ContentKind::Empty,
                text_len: 0,
                image_len: 0,
                init_us,
                capture_us: elapsed_us(cap_start),
                write_back_attempted: false,
                write_back_ok: None,
                roundtrip_ok: None,
                error: Some(format!("捕获失败: {e}")),
                unverified: unverified.to_vec(),
            };
        }
    };
    let capture_us = elapsed_us(cap_start);

    let mut write_back_ok = None;
    let mut roundtrip_ok = None;
    if write_back {
        // ⚠️ **哨兵值往返**，而不是「写回刚捕获的内容」。
        //
        // 原实现捕获用户当前剪贴板内容再写回，在**空剪贴板**下必然失败
        // （没有可写回的内容）⇒ CI 里剪贴板恒为空 ⇒ 写回路径永远得不到真正验证，
        // `write_back_ok: false` 与「写回能力不可用」无法区分（假阴性）。
        //
        // 现在写入一段**已知哨兵**，读回比对内容是否一致 ⇒
        // 验证的是「写入 → 读出」这条链路本身，与剪贴板原本有没有内容无关。
        const SENTINEL: &str = "clipmemory-stage0-probe-sentinel-0123456789";

        // 先记下原内容，写完哨兵后恢复 ⇒ 不污染用户剪贴板。
        let original = cb.inner.get_text().ok();

        write_back_ok = Some(cb.write_text(SENTINEL).is_ok());
        if write_back_ok == Some(true) {
            let read_back = cb.inner.get_text().unwrap_or_default();
            roundtrip_ok = Some(read_back == SENTINEL);
        }

        // 恢复现场：原内容为空 ⇒ 清空；否则写回原文。
        match original {
            Some(text) => {
                let _ = cb.write_text(&text);
            }
            None => {
                let _ = cb.clear();
            }
        }
    }

    ProbeReport {
        platform,
        display_server,
        clipboard_readable: true,
        kind: capture.kind,
        text_len: capture.text_len,
        image_len: capture.image_len,
        init_us,
        capture_us,
        write_back_attempted: write_back,
        write_back_ok,
        roundtrip_ok,
        error: None,
        unverified: unverified.to_vec(),
    }
}

/// Linux 需要运行时区分 X11 / Wayland —— 二者能力差异巨大，不得互相替代（G0-5）。
fn detect_display_server(platform: &str, declared: &str) -> String {
    if platform != "linux" {
        return declared.to_string();
    }
    if std::env::var_os("WAYLAND_DISPLAY").is_some() {
        return "wayland".to_string();
    }
    if std::env::var_os("DISPLAY").is_some() {
        return "x11".to_string();
    }
    "none".to_string()
}
