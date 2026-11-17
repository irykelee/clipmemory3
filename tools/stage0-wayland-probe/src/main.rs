//! Wayland data-control **独立**能力探针（G0-5）。
//!
//! ## 这个探针回答什么
//!
//! **只回答一件事**：*当前这个 Wayland 会话上，`ext-data-control-v1` /
//! `wlr-data-control-v1` 这套协议是不是真的可用？*
//!
//! ## 这个探针**不**回答什么（⚠️ 最重要的一条）
//!
//! > **它成功 ≠ `arboard` 走了 Wayland。**
//!
//! `arboard` 的 Linux 后端枚举是 `pub(crate)`，`lib.rs` **没有任何公开的后端查询 API**
//! ⇒ **从外部观测不到 `arboard` 实际用了哪个后端**。
//! 而且 `arboard` 在 Wayland 初始化失败时**静默回退 X11**（只记一条 `log::warn!`），
//! 那条 warn 还**只在 `wayland-data-control` feature 启用时才有**。
//!
//! ⇒ 因此本探针的输出里，`arboard_backend` 字段**恒为 `"UNOBSERVABLE"`**，
//! 并且**专门**给出一个可判定的字段 `x11_fallback_reachable`：
//!
//! | `x11_fallback_reachable` | 含义 | 能得出什么结论 |
//! |---|---|---|
//! | `true`（`DISPLAY` 存在 ⇒ XWayland 开着） | `arboard` 的 X11 回退**物理上可达** | ⇒ **本会话无法证明** `arboard` 用了 Wayland ⇒ 只能如实记「无法证明」 |
//! | `false`（`DISPLAY` 不存在 ⇒ XWayland 关着） | X11 回退**物理上不可能成功** | ⇒ 在此会话上跑 `stage0-probe`（arboard 版）**成功即证明**走了 Wayland ⇒ **这是唯一可靠的取证途径** |
//!
//! ## 用法
//!
//! ```text
//! stage0-wayland-probe              # 只读探测，**不改动用户剪贴板**
//! stage0-wayland-probe --write-back # 额外做一次写回往返（会短暂改动剪贴板，随后恢复）
//! ```
//!
//! ## 输出
//!
//! 单行 JSON（多行美化），**只含元数据与长度，不含剪贴板内容**。
//! `representations` 字段与 `stage0-probe` 用的是**同一个** `core::RepresentationProbe`
//! ⇒ 两个探针的清单**可以直接逐行对照**。

mod report;

use report::WaylandReport;

fn main() {
    let write_back = std::env::args().any(|a| a == "--write-back");
    let report = run(write_back);
    println!("{}", report.to_json());
    // 退出码：0 = 探针跑完了（**不代表** arboard 的后端可用）；
    // 1 = 环境根本不是 Wayland 会话；2 = 探测过程中出错。
    std::process::exit(report.exit_code());
}

#[cfg(not(target_os = "linux"))]
fn run(_write_back: bool) -> WaylandReport {
    // ⚠️ Wayland 是 Linux 的东西 —— 在别的平台**不做任何探测**，
    // 更不能假装「探测通过」。
    WaylandReport::not_a_wayland_platform()
}

#[cfg(target_os = "linux")]
fn run(write_back: bool) -> WaylandReport {
    use core::ContentKind;
    use wl_clipboard_rs::paste::{ClipboardType, Error as PasteError, Seat};

    /// 写入 / 读回往返用的哨兵（纯 ASCII，便于肉眼核对）。
    const SENTINEL: &str = "clipmemory3-stage0-wayland-sentinel-0123456789";

    let wayland_display = std::env::var("WAYLAND_DISPLAY").ok();
    let x11_display = std::env::var("DISPLAY").ok();
    let session_type = std::env::var("XDG_SESSION_TYPE").ok();

    // ⚠️ **决定性的一个字段**：`DISPLAY` 存在 ⇒ XWayland 开着
    // ⇒ `arboard` 的 X11 回退**物理上可达** ⇒ 本会话**证明不了** arboard 用了 Wayland。
    let x11_fallback_reachable = x11_display.is_some();

    let mut report = WaylandReport {
        wayland_display,
        x11_display,
        x11_fallback_reachable,
        session_type,
        ..Default::default()
    };

    if report.wayland_display.is_none() {
        report.verdict = WaylandReport::VERDICT_NO_WAYLAND_SESSION;
        report.error = Some("WAYLAND_DISPLAY 未设置 —— 当前不是 Wayland 会话".into());
        return report;
    }

    // ---- ① 连接 + 协议可用性 ----
    let mime_types = match wl_clipboard_rs::paste::get_mime_types_ordered(
        ClipboardType::Regular,
        Seat::Unspecified,
    ) {
        Ok(list) => list,
        Err(e) => {
            // ⚠️ **「剪贴板是空的」≠「协议不可用」** ——
            //   走到这里说明 data-control **握手已经成功**，只是当前没有内容。
            //   ⇒ 这两种情形必须分开判，否则会把「协议可用但剪贴板空」误报成「协议不支持」。
            report.available_mime_types = Vec::new();
            match &e {
                PasteError::MissingProtocol { name, version } => {
                    report.missing_protocol = Some(format!("{name} v{version}"));
                    report.data_control_available = false;
                    report.verdict = WaylandReport::VERDICT_DATA_CONTROL_UNSUPPORTED;
                }
                PasteError::SocketOpenError(_) | PasteError::WaylandConnection(_) => {
                    report.error = Some(format!("连不上 Wayland 合成器: {e}"));
                    report.data_control_available = false;
                    report.verdict = WaylandReport::VERDICT_PROBE_ERROR;
                }
                PasteError::ClipboardEmpty | PasteError::NoMimeType | PasteError::NoSeats => {
                    report.data_control_available = true;
                    report.verdict = if report.x11_fallback_reachable {
                        WaylandReport::VERDICT_DATA_CONTROL_USABLE_BUT_UNPROVABLE
                    } else {
                        WaylandReport::VERDICT_DATA_CONTROL_USABLE_AND_FALLBACK_UNREACHABLE
                    };
                }
                _ => {
                    report.error = Some(format!("data-control 探测失败: {e}"));
                    report.data_control_available = false;
                    report.verdict = WaylandReport::VERDICT_PROBE_ERROR;
                }
            }
            return report;
        }
    };

    report.data_control_available = true;
    report.available_mime_types = mime_types.clone();

    // ---- ② 四种原生表示的逐项探测（**只报长度，不报内容**）----
    //    MIME 映射与 `arboard` 的 Wayland 后端保持一致
    //    （`arboard-3.7.0/src/platform/linux/wayland.rs`）：
    //    纯文本 = `text/plain;charset=utf-8`、HTML = `text/html`、
    //    图片 = `image/png`、文件列表 = `text/uri-list`。
    report.representations = vec![
        probe_one(ContentKind::Text, "text/plain;charset=utf-8", &mime_types),
        probe_one(ContentKind::Html, "text/html", &mime_types),
        probe_one(ContentKind::Image, "image/png", &mime_types),
        probe_one(ContentKind::FileList, "text/uri-list", &mime_types),
    ];

    // ---- ③ 写回往返（可选）----
    if write_back {
        // ⚠️ **类型感知的备份**：只备份文本会毁掉图片 / HTML / 文件列表。
        //    这里按「当前提供的每个 MIME 类型」各存一份原始字节，恢复时逐类型写回。
        let backup = backup_all(&mime_types);
        let ok = roundtrip(SENTINEL);
        report.roundtrip_ok = Some(ok);
        report.restore_ok = Some(restore_all(&backup));
        if report.restore_ok == Some(false) {
            report.error = Some("写回往返后**未能恢复**原剪贴板内容".into());
        }
    }

    report.verdict = if report.x11_fallback_reachable {
        // ⚠️ XWayland 开着 ⇒ `arboard` 的 X11 回退**必然可达**
        // ⇒ 本会话**无法证明** `arboard` 用了 Wayland。
        WaylandReport::VERDICT_DATA_CONTROL_USABLE_BUT_UNPROVABLE
    } else {
        // ✅ XWayland 关着 ⇒ X11 回退**物理上不可能成功**
        // ⇒ 在此会话上跑 `stage0-probe`（arboard 版）成功**即证明**走了 Wayland。
        WaylandReport::VERDICT_DATA_CONTROL_USABLE_AND_FALLBACK_UNREACHABLE
    };
    report
}

/// 逐项探测一个原生表示：先看它**有没有被提供**，再读出来量长度。
#[cfg(target_os = "linux")]
fn probe_one(kind: core::ContentKind, mime: &str, offered: &[String]) -> core::RepresentationProbe {
    use std::io::Read;

    use wl_clipboard_rs::paste::{ClipboardType, MimeType, Seat};

    if !offered.iter().any(|m| m == mime) {
        return core::RepresentationProbe {
            kind,
            present: false,
            len: 0,
            item_count: None,
            error: Some(format!("当前剪贴板未提供该 MIME 类型（{mime}）")),
        };
    }
    match wl_clipboard_rs::paste::get_contents(
        ClipboardType::Regular,
        Seat::Unspecified,
        MimeType::Specific(mime),
    ) {
        Ok((mut pipe, _)) => {
            let mut buf = Vec::new();
            match pipe.read_to_end(&mut buf) {
                Ok(_) => {
                    let len = buf.len();
                    let item_count = (kind == core::ContentKind::FileList).then(|| {
                        String::from_utf8_lossy(&buf)
                            .lines()
                            .filter(|l| !l.trim().is_empty())
                            .count()
                    });
                    core::RepresentationProbe {
                        kind,
                        present: true,
                        len,
                        item_count,
                        error: None,
                    }
                }
                Err(e) => core::RepresentationProbe {
                    kind,
                    present: false,
                    len: 0,
                    item_count: None,
                    error: Some(format!("读取 {mime} 失败: {e}")),
                },
            }
        }
        Err(e) => core::RepresentationProbe {
            kind,
            present: false,
            len: 0,
            item_count: None,
            error: Some(format!("读取 {mime} 失败: {e}")),
        },
    }
}

/// 按当前提供的每个 MIME 类型各备份一份原始字节。
#[cfg(target_os = "linux")]
fn backup_all(mimes: &[String]) -> Vec<(String, Vec<u8>)> {
    use std::io::Read;

    use wl_clipboard_rs::paste::{ClipboardType, MimeType, Seat};

    let mut out = Vec::new();
    for mime in mimes {
        if let Ok((mut pipe, _)) = wl_clipboard_rs::paste::get_contents(
            ClipboardType::Regular,
            Seat::Unspecified,
            MimeType::Specific(mime),
        ) {
            let mut buf = Vec::new();
            if pipe.read_to_end(&mut buf).is_ok() {
                out.push((mime.clone(), buf));
            }
        }
    }
    out
}

/// 把备份的原始字节按 MIME 类型逐个写回。
#[cfg(target_os = "linux")]
fn restore_all(backup: &[(String, Vec<u8>)]) -> bool {
    use wl_clipboard_rs::copy::{MimeSource, MimeType, Options, Source};

    if backup.is_empty() {
        return true;
    }
    let sources: Vec<MimeSource> = backup
        .iter()
        .map(|(mime, bytes)| MimeSource {
            source: Source::Bytes(bytes.clone().into_boxed_slice()),
            mime_type: MimeType::Specific(mime.clone()),
        })
        .collect();
    let opts = Options::new();
    opts.copy_multi(sources).is_ok()
}

/// 写回往返：写入哨兵 → 读回 → 逐字节比对。
#[cfg(target_os = "linux")]
fn roundtrip(sentinel: &str) -> bool {
    use std::io::Read;

    use wl_clipboard_rs::copy::{MimeType, Options, Source};
    use wl_clipboard_rs::paste::{ClipboardType, MimeType as PasteMime, Seat};

    let opts = Options::new();
    if opts
        .copy(
            Source::Bytes(sentinel.as_bytes().to_vec().into_boxed_slice()),
            MimeType::Text,
        )
        .is_err()
    {
        return false;
    }
    match wl_clipboard_rs::paste::get_contents(
        ClipboardType::Regular,
        Seat::Unspecified,
        PasteMime::Text,
    ) {
        Ok((mut pipe, _)) => {
            let mut buf = Vec::new();
            pipe.read_to_end(&mut buf).is_ok()
                && String::from_utf8_lossy(&buf).trim_end_matches('\n') == sentinel
        }
        Err(_) => false,
    }
}
