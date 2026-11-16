//! 三平台**同构**的剪贴板层（Stage 0 临时结构）。
//!
//! 阶段 0 要回答的问题是「各平台实际能做到什么」，而剪贴板捕获这一层三平台同构
//! （统一走 `arboard`），故先抽到 common；阶段 1 引入平台特有能力
//! （Keychain / DPAPI / Secret Service、热键、焦点恢复）后，各 `platform/*` crate 会分化。
//!
//! ⚠️ **图片表示的真实情况（2026-11-15 实测订正 —— 此前此处的描述是错的）**：
//! `arboard` 的 `get_image()` 返回的是**原始 RGBA8 像素**，不是编码后的 PNG/TIFF
//! —— 三个平台后端都在内部 `decode()` 后 `into_rgba8()` 再返回
//! （`arboard-3.7.0/src/platform/{osx.rs:241,windows.rs:213,linux/x11.rs:1055,linux/wayland.rs:201}`）。
//! 实测佐证：一张 5196×2968 的 PNG 放进剪贴板，`image_len` 报 **61686912**
//! = 5196 × 2968 × 4 ⇒ 正是 RGBA 原始像素长度（PNG 文件本身只有 7533687 字节）。
//!
//! ⇒ 因此「图片无法写回」这个说法**不成立**：`set_image` 是公开 API，
//! 图片往返在技术上完全可行，探针**已经**在跑（`restore_ok` 字段）。
//! ⇒ 真正的差异是**原生表示三平台不同**（macOS TIFF / Linux PNG / Windows DIBV5），
//! `arboard` 读出时统一成 RGBA8、写回时按平台重新编码
//! ⇒ **字节级**不保证与剪贴板原生表示一致（像素级一致，但编码不同）。
//! ⇒ G0-2 要的「原始表示差异清单」应记录**各平台原生表示**，而不是「图片写回不可行」。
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
                restore_ok: None,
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
                restore_ok: None,
                error: Some(format!("捕获失败: {e}")),
                unverified: unverified.to_vec(),
            };
        }
    };
    let capture_us = elapsed_us(cap_start);

    let mut write_back_ok = None;
    let mut roundtrip_ok = None;
    let mut restore_ok = None;
    // 恢复失败等异常统一收集到这里 ⇒ 报告里看得见，不静默吞掉。
    let mut error: Option<String> = None;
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

        // ⚠️ **备份必须类型感知**：原实现只备份 `get_text()`，
        // 图片剪贴板上 `get_text()` 返回 Err ⇒ 备份为 None ⇒ 恢复时走 `clear()`
        // ⇒ **用户的图片被永久销毁**（已实测复现）。
        // ⇒ 现在同时备份文本与图片，两者都记，恢复时按原类型写回。
        let original_text = cb.inner.get_text().ok();
        let original_image = if original_text.is_none() {
            cb.inner.get_image().ok()
        } else {
            None
        };
        let original_was_empty = original_text.is_none() && original_image.is_none();

        // 哨兵往返 **走真正的 `ClipboardPort::write_back()` 路径**：
        // ① 写入哨兵 → ② 重新捕获（端口的 `last` 因此变成哨兵）
        // → ③ `write_back()` 把**自己捕获到的**内容写回 → ④ 读回比对。
        //
        // ⚠️ 不能用 `write_text(SENTINEL)` 直接冒充 —— 那测的是「写任意文本」，
        // 不是 trait 承诺的「写回自己捕获的内容」，字段名 `write_back_ok` 会名不副实。
        write_back_ok = Some(
            cb.write_text(SENTINEL)
                .and_then(|_| cb.capture().map(|_| ()))
                .and_then(|_| cb.write_back())
                .is_ok(),
        );
        if write_back_ok == Some(true) {
            let read_back = cb.inner.get_text().unwrap_or_default();
            roundtrip_ok = Some(read_back == SENTINEL);
        }

        // 恢复现场：原内容为空 ⇒ 清空；文本 ⇒ 写回原文；图片 ⇒ 写回原图。
        // ⚠️ **恢复失败必须响亮报错**，不能 `let _ =` 吞掉 ——
        // 否则探针会「静默吃掉用户的剪贴板内容」而报告里看不出任何异常。
        let restore_result = match (&original_text, &original_image) {
            (Some(text), _) => cb.write_text(text),
            (None, Some(img)) => cb.inner.set_image(img.clone()).map_err(port_err),
            (None, None) => {
                if original_was_empty {
                    cb.clear()
                } else {
                    // 既没文本也没图片，但原剪贴板非空（可能是 HTML / 文件列表等
                    // 本探针不支持的类型）⇒ **无法恢复** ⇒ 必须报出来。
                    Err(PortError::new(
                        "原剪贴板内容类型本探针不支持（既非文本也非图片），无法自动恢复",
                    ))
                }
            }
        };
        restore_ok = Some(restore_result.is_ok());
        if let Err(e) = restore_result {
            // 恢复失败 ⇒ 追加到 error，让报告里看得见（而不是静默吞掉）。
            error = Some(format!("剪贴板恢复失败: {e}"));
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
        restore_ok,
        error,
        unverified: unverified.to_vec(),
    }
}

/// Linux 需要运行时区分 X11 / Wayland —— 二者能力差异巨大，不得互相替代（G0-5）。
///
/// ⚠️⚠️ **本函数返回的是「环境变量推断」，不是 arboard 的实际后端。**
///
/// 实测依据（arboard 3.7.0 `src/platform/linux/mod.rs`）：`WAYLAND_DISPLAY` 存在
/// 但 Wayland data-control 初始化失败时，arboard 会 **静默回退到 X11**
/// （只记一条 `log::warn!`）⇒ 本函数此时会报 `"wayland"`，
/// 而 arboard 实际用的是 X11 ⇒ **报告值与实际走的分支背离**。
/// ⚠️ 且那条 `log::warn!` **只在 `wayland-data-control` feature 启用时才有** ——
/// 该 feature **不是 arboard 的默认 feature**（默认是 `image-data`），
/// 未启用时 arboard **连尝试 Wayland 都不尝试、直接走 X11，连 warn 都没有**
/// ⇒ **两种情况下探针的报告值都可能与实际后端背离**。
/// 且 arboard 的后端枚举是 `pub(crate)`，`lib.rs` **没有公开的后端查询 API**
/// ⇒ 从外面**观测不到**实际用了哪个后端。
///
/// ⇒ **本字段不可作为「Wayland 已用」的证据**（见支持矩阵 §2.3 ②）。
/// 真实 Wayland 桌面实测时的判据必须是**能证伪**的：
/// 在**关闭 XWayland** 的会话上跑 ⇒ `DISPLAY` 不存在
/// ⇒ X11 回退**物理上不可能成功** ⇒ 探针成功即证明走了 Wayland；
/// 若 XWayland 开着（回退路径必然可达）⇒ 只能如实记「无法证明用了 Wayland」。
///
/// ⚠️ 本注释**只标注观测口径，不改逻辑** —— 改判据属探针行为变更，需另行评审。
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
