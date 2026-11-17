//! Wayland 独立探针的报告结构与 JSON 输出。
//!
//! ⚠️ **本文件是「不可误读」设计的一部分**：
//! - `arboard_backend` 字段**恒为 `"UNOBSERVABLE"`** —— 它不可能被填成别的值，
//!   所以「探针跑通了 ⇒ arboard 走了 Wayland」这个误读**在数据层就被堵死**；
//! - `verdict` 是**枚举**，取值里直接写着「无法证明」/「回退不可达」；
//! - `x11_fallback_reachable` 是**可判定的那个事实**。

use core::RepresentationProbe;

/// 报告结构（只含元数据与长度，**绝不含剪贴板内容**）。
#[derive(Debug, Clone, Default)]
pub struct WaylandReport {
    /// `WAYLAND_DISPLAY` 环境变量的值。
    pub wayland_display: Option<String>,
    /// `DISPLAY` 环境变量的值（X11 / XWayland）。
    pub x11_display: Option<String>,
    /// ⚠️ **决定性字段**：`true` ⇒ XWayland 开着 ⇒ `arboard` 的 X11 回退**物理上可达**
    /// ⇒ **本会话证明不了** `arboard` 用了 Wayland。
    pub x11_fallback_reachable: bool,
    /// `XDG_SESSION_TYPE`（`wayland` / `x11` / …）。
    pub session_type: Option<String>,
    /// data-control 协议是否可用（握手成功即算可用，**与剪贴板是否为空无关**）。
    pub data_control_available: bool,
    /// 缺失的协议名（如 `ext_data_control_manager_v1`）。
    pub missing_protocol: Option<String>,
    /// 合成器当前提供的 MIME 类型（**有序**）。
    pub available_mime_types: Vec<String>,
    /// 四种原生表示的逐项探测结果（与 `stage0-probe` 用**同一个**类型 ⇒ 可逐行对照）。
    pub representations: Vec<RepresentationProbe>,
    /// 写回往返结果（`None` = 未尝试只读模式）。
    pub roundtrip_ok: Option<bool>,
    /// 原内容是否已恢复（`None` = 未尝试）。
    pub restore_ok: Option<bool>,
    /// 结论（枚举，见下方常量）。
    pub verdict: &'static str,
    /// 错误信息。
    pub error: Option<String>,
}

impl WaylandReport {
    /// 协议不可用（合成器不支持 ext/wlr-data-control）。
    pub const VERDICT_DATA_CONTROL_UNSUPPORTED: &'static str = "data-control-unsupported";
    /// 协议可用，但**本会话无法证明 arboard 走了 Wayland**（XWayland 开着 ⇒ 回退可达）。
    pub const VERDICT_DATA_CONTROL_USABLE_BUT_UNPROVABLE: &'static str =
        "data-control-usable-but-arboard-backend-unprovable";
    /// 协议可用，**且 X11 回退不可达**（XWayland 关着）⇒ 这是唯一能证明 arboard 后端的会话。
    pub const VERDICT_DATA_CONTROL_USABLE_AND_FALLBACK_UNREACHABLE: &'static str =
        "data-control-usable-and-x11-fallback-unreachable";
    /// 不是 Wayland 会话。
    pub const VERDICT_NO_WAYLAND_SESSION: &'static str = "no-wayland-session";
    /// 探测过程中出错。
    pub const VERDICT_PROBE_ERROR: &'static str = "probe-error";

    /// ⚠️ **恒定不变**的说明串 —— 任何一次输出都带着它。
    pub const ARBOARD_BACKEND_NOTE: &'static str = "arboard 的 Linux 后端枚举是 pub(crate)，lib.rs 无公开后端查询 API => \
        从外部**观测不到** arboard 实际用了哪个后端；且 arboard 在 Wayland 初始化失败时会**静默回退 X11**。\
        本探针独立于 arboard（直接用 wl-clipboard-rs 握手 data-control），\
        因此它成功**只能**证明「Wayland data-control 可用」，**不能**证明「arboard 走了 Wayland」。\
        唯一可靠途径：在**关闭 XWayland** 的会话上跑 stage0-probe（arboard 版）——\
        此时 DISPLAY 不存在，X11 回退物理上不可能成功，探针成功即证明。";

    /// 非 Linux 平台。
    #[cfg(not(target_os = "linux"))]
    pub fn not_a_wayland_platform() -> Self {
        Self {
            verdict: Self::VERDICT_NO_WAYLAND_SESSION,
            error: Some("本探针只在 Linux 上有意义（Wayland 是 Linux 的窗口系统）".into()),
            ..Default::default()
        }
    }

    /// 退出码：0 = 探针跑完了；1 = 不是 Wayland 会话；2 = 探测出错。
    ///
    /// ⚠️ **枚举全部 verdict**，而不是只列两个 ——
    /// 漏一个分支就等于「某个结论没有退出码」，那是最容易漏掉的那种退化。
    pub fn exit_code(&self) -> i32 {
        match self.verdict {
            Self::VERDICT_NO_WAYLAND_SESSION => 1,
            Self::VERDICT_PROBE_ERROR => 2,
            Self::VERDICT_DATA_CONTROL_UNSUPPORTED
            | Self::VERDICT_DATA_CONTROL_USABLE_BUT_UNPROVABLE
            | Self::VERDICT_DATA_CONTROL_USABLE_AND_FALLBACK_UNREACHABLE => 0,
            _ => 0,
        }
    }

    /// 手写 JSON（不引 serde，保持依赖面最小）。
    pub fn to_json(&self) -> String {
        let mut s = String::from("{\n");
        s.push_str("  \"probe\": \"wayland-data-control-independent\",\n");
        s.push_str(&format!(
            "  \"wayland_display\": {},\n",
            opt_str(&self.wayland_display)
        ));
        s.push_str(&format!(
            "  \"x11_display\": {},\n",
            opt_str(&self.x11_display)
        ));
        s.push_str(&format!(
            "  \"session_type\": {},\n",
            opt_str(&self.session_type)
        ));
        s.push_str(&format!(
            "  \"x11_fallback_reachable\": {},\n",
            self.x11_fallback_reachable
        ));
        s.push_str(&format!(
            "  \"data_control_available\": {},\n",
            self.data_control_available
        ));
        s.push_str(&format!(
            "  \"missing_protocol\": {},\n",
            opt_str(&self.missing_protocol)
        ));

        let mimes: Vec<String> = self
            .available_mime_types
            .iter()
            .map(|m| format!("\"{}\"", m.replace('"', "'")))
            .collect();
        s.push_str(&format!(
            "  \"available_mime_types\": [{}],\n",
            mimes.join(", ")
        ));

        s.push_str("  \"representations\": [\n");
        for (i, r) in self.representations.iter().enumerate() {
            let comma = if i + 1 == self.representations.len() {
                ""
            } else {
                ","
            };
            s.push_str(&format!(
                "    {{ \"kind\": \"{}\", \"present\": {}, \"len\": {}, \"item_count\": {}, \"error\": {} }}{}\n",
                r.kind.as_str(),
                r.present,
                r.len,
                match r.item_count {
                    Some(c) => c.to_string(),
                    None => "null".to_string(),
                },
                match &r.error {
                    Some(e) => format!("\"{}\"", e.replace('"', "'")),
                    None => "null".to_string(),
                },
                comma
            ));
        }
        s.push_str("  ],\n");

        s.push_str(&format!(
            "  \"roundtrip_ok\": {},\n",
            opt_bool(self.roundtrip_ok)
        ));
        s.push_str(&format!(
            "  \"restore_ok\": {},\n",
            opt_bool(self.restore_ok)
        ));
        s.push_str("  \"arboard_backend\": \"UNOBSERVABLE\",\n");
        s.push_str(&format!(
            "  \"arboard_backend_note\": \"{}\",\n",
            Self::ARBOARD_BACKEND_NOTE.replace('"', "'")
        ));
        s.push_str(&format!("  \"verdict\": \"{}\",\n", self.verdict));
        s.push_str(&format!("  \"error\": {}\n", opt_str(&self.error)));
        s.push('}');
        s
    }
}

fn opt_bool(v: Option<bool>) -> String {
    match v {
        Some(b) => b.to_string(),
        None => "null".to_string(),
    }
}

fn opt_str(v: &Option<String>) -> String {
    match v {
        Some(s) => format!("\"{}\"", s.replace('"', "'")),
        None => "null".to_string(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn arboard_backend_is_hardcoded_unobservable() {
        // ⚠️ **这条是本探针存在的核心理由**：
        //   「探针跑通了」**绝不能**被读成「arboard 走了 Wayland」。
        // ⇒ `arboard_backend` 字段必须**恒为** `"UNOBSERVABLE"`，
        //   而且报告里必须**始终带着**那句说明。
        for verdict in [
            WaylandReport::VERDICT_DATA_CONTROL_UNSUPPORTED,
            WaylandReport::VERDICT_DATA_CONTROL_USABLE_BUT_UNPROVABLE,
            WaylandReport::VERDICT_DATA_CONTROL_USABLE_AND_FALLBACK_UNREACHABLE,
            WaylandReport::VERDICT_NO_WAYLAND_SESSION,
            WaylandReport::VERDICT_PROBE_ERROR,
        ] {
            let r = WaylandReport {
                verdict,
                x11_fallback_reachable: true,
                ..Default::default()
            };
            let json = r.to_json();
            assert!(
                json.contains("\"arboard_backend\": \"UNOBSERVABLE\""),
                "arboard_backend 必须恒为 UNOBSERVABLE：\n{json}"
            );
            assert!(
                json.contains("arboard_backend_note"),
                "报告必须始终带着那句「不能证明 arboard 走了 Wayland」的说明：\n{json}"
            );
        }
    }

    #[test]
    fn x11_fallback_reachability_is_reported_explicitly() {
        // ⚠️ 这是**唯一**能判定「本会话能不能证明 arboard 后端」的事实
        // ⇒ 必须以独立字段出现，且与 verdict 一致。
        let r = WaylandReport {
            verdict: WaylandReport::VERDICT_DATA_CONTROL_USABLE_BUT_UNPROVABLE,
            x11_fallback_reachable: true,
            ..Default::default()
        };
        assert!(r.to_json().contains("\"x11_fallback_reachable\": true"));

        let r = WaylandReport {
            verdict: WaylandReport::VERDICT_DATA_CONTROL_USABLE_AND_FALLBACK_UNREACHABLE,
            x11_fallback_reachable: false,
            ..Default::default()
        };
        assert!(r.to_json().contains("\"x11_fallback_reachable\": false"));
    }

    #[test]
    fn report_contains_no_clipboard_content() {
        // 隐私硬约束：报告里只允许出现**长度**，不允许出现内容。
        let r = WaylandReport {
            verdict: WaylandReport::VERDICT_DATA_CONTROL_USABLE_BUT_UNPROVABLE,
            available_mime_types: vec!["text/plain;charset=utf-8".into()],
            representations: vec![core::RepresentationProbe {
                kind: core::ContentKind::Text,
                present: true,
                len: 12345,
                item_count: None,
                error: None,
            }],
            ..Default::default()
        };
        let json = r.to_json();
        assert!(json.contains("\"len\": 12345"));
        for forbidden in ["content", "text_len_value", "payload", "value"] {
            assert!(
                !json.contains(&format!("\"{forbidden}\":")),
                "报告里出现了疑似内容字段 {forbidden}：\n{json}"
            );
        }
    }
}
