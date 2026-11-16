//! 跨平台领域核心 —— 阶段 0 骨架。
//!
//! 总纲 §4.2 规则 1：core 不依赖任何 UI 工具包，也不直接调用系统剪贴板 / 密钥库。
//! 本 crate 因此**只定义类型与 trait**，具体平台能力由 `platform/*` 适配器提供。
//!
//! ⚠️ **core 是唯一事实源**：`Capture` / `PortError` / `ClipboardPort` / `ProbeReport`
//! 定义在此，`platform/*` **不得**再各自定义一份同义类型 —— 否则三平台的「同构」
//! 只是口头约定，编译器无从校验，跨平台差异会悄悄渗进来。

/// 捕获到的内容类型。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ContentKind {
    Text,
    Image,
    Empty,
}

/// 一次剪贴板捕获的结果。
///
/// ⚠️ 只承载**元数据与长度**，不承载明文内容 —— 探针与日志一律不得输出内容本身。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Capture {
    pub kind: ContentKind,
    /// 文本长度（字节）。内容本身不进入本结构，避免在日志/JSON 中泄露。
    pub text_len: usize,
    /// 图片字节长度。
    pub image_len: usize,
}

/// 平台适配层错误。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PortError {
    pub message: String,
}

impl PortError {
    pub fn new(message: impl Into<String>) -> Self {
        Self {
            message: message.into(),
        }
    }
}

impl std::fmt::Display for PortError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for PortError {}

/// 平台无关的剪贴板能力端口。
///
/// 三个平台适配器实现同一组方法 ⇒ 阶段 0 的同链路验证才有意义。
///
/// ⚠️ **本 trait 是「三平台同构」的机器判据**：任何平台新增/改名方法，
/// **实现方**必须同时改，否则编译不过。
/// ⚠️ **当前实现方只有 `platform-common` 的 `ArboardClipboard` 一个**
/// （三平台 crate 目前共用它，阶段 1 引入平台特有能力后会各自实现）——
/// 所以现阶段这条 trait 约束的是「**共用适配层**」，**不是**「三个平台各写一份」。
/// 措辞上不要把它说成「三个适配器各自实现」。
pub trait ClipboardPort {
    /// 读取当前剪贴板。
    fn capture(&mut self) -> Result<Capture, PortError>;

    /// 把**本端口自己捕获到的**内容写回剪贴板（回贴能力验证）。
    ///
    /// ⚠️ 不接受外部传入的载荷 —— 以免探针被误用成任意写入器。
    fn write_back(&mut self) -> Result<(), PortError>;

    /// 写入一段**指定的**文本（往返一致性验证用）。
    ///
    /// ⚠️ 与 `write_back` 分开：后者写回「自己捕获的」内容，本方法写任意文本。
    /// 探针用本方法写入哨兵值来验证「写进去能不能原样读出来」。
    fn write_text(&mut self, text: &str) -> Result<(), PortError>;

    /// 清空剪贴板（探针结束后恢复现场用）。
    fn clear(&mut self) -> Result<(), PortError>;

    /// 平台标识（用于支持矩阵）。
    fn platform_id(&self) -> &'static str;
}

/// 阶段 0 能力探测报告（平台无关的数据结构，具体值由各适配器填充）。
///
/// ⚠️ **只含元数据与长度，绝不含剪贴板内容** —— 这是隐私产品的硬约束。
#[derive(Debug, Clone)]
pub struct ProbeReport {
    pub platform: &'static str,
    /// 显示服务器 / 窗口系统。
    ///
    /// ⚠️ **Linux 侧是「环境变量推断」，不是剪贴板后端的实际选择**
    /// （见 `platform/common/src/lib.rs` 的 `detect_display_server`）⇒
    /// **不可**作为「arboard 真的用了 Wayland」的证据（支持矩阵 §2.3 ②）。
    /// ⚠️ 且该推断与实际后端背离有**两种**情形：
    /// ① `wayland-data-control` feature **启用**时：Wayland 初始化失败 ⇒ arboard
    ///    记一条 `log::warn!` 后**静默回退 X11**；
    /// ② 该 feature **未启用**时（arboard 的默认 feature 是 `image-data`，
    ///    **不含** `wayland-data-control`）⇒ arboard **连尝试 Wayland 都不尝试、
    ///    直接走 X11，连 warn 都没有**。
    /// ⇒ 两种情形下本字段都可能报 `"wayland"` 而实际用的是 X11。
    pub display_server: String,
    pub clipboard_readable: bool,
    pub kind: ContentKind,
    pub text_len: usize,
    pub image_len: usize,
    pub init_us: u128,
    pub capture_us: u128,
    pub write_back_attempted: bool,
    pub write_back_ok: Option<bool>,
    pub roundtrip_ok: Option<bool>,
    /// 探针跑完后**是否成功把用户原本的剪贴板内容恢复回去**。
    ///
    /// ⚠️ 这是隐私产品的硬指标：探针会短暂改动剪贴板，若恢复失败 ⇒
    /// **用户内容被吃掉**，必须一眼可见。
    pub restore_ok: Option<bool>,
    pub error: Option<String>,
    pub unverified: Vec<&'static str>,
}

impl ProbeReport {
    /// 手写 JSON（不引 serde，保持依赖面最小）。
    pub fn to_json(&self) -> String {
        let mut s = String::from("{\n");
        s.push_str(&format!("  \"platform\": \"{}\",\n", self.platform));
        s.push_str(&format!(
            "  \"display_server\": \"{}\",\n",
            self.display_server
        ));
        s.push_str(&format!(
            "  \"clipboard_readable\": {},\n",
            self.clipboard_readable
        ));
        s.push_str(&format!(
            "  \"content_kind\": \"{}\",\n",
            content_kind_str(self.kind)
        ));
        s.push_str(&format!("  \"text_len\": {},\n", self.text_len));
        s.push_str(&format!("  \"image_len\": {},\n", self.image_len));
        s.push_str(&format!("  \"init_us\": {},\n", self.init_us));
        s.push_str(&format!("  \"capture_us\": {},\n", self.capture_us));
        s.push_str(&format!(
            "  \"write_back_attempted\": {},\n",
            self.write_back_attempted
        ));
        s.push_str(&format!(
            "  \"write_back_ok\": {},\n",
            opt_bool(self.write_back_ok)
        ));
        s.push_str(&format!(
            "  \"roundtrip_ok\": {},\n",
            opt_bool(self.roundtrip_ok)
        ));
        s.push_str(&format!(
            "  \"restore_ok\": {},\n",
            opt_bool(self.restore_ok)
        ));
        s.push_str(&format!(
            "  \"error\": {},\n",
            match &self.error {
                Some(e) => format!("\"{}\"", e.replace('"', "'")),
                None => "null".to_string(),
            }
        ));
        let items: Vec<String> = self
            .unverified
            .iter()
            .map(|i| format!("\"{}\"", i.replace('"', "'")))
            .collect();
        s.push_str(&format!("  \"unverified\": [{}]\n", items.join(", ")));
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

fn content_kind_str(k: ContentKind) -> &'static str {
    match k {
        ContentKind::Text => "text",
        ContentKind::Image => "image",
        ContentKind::Empty => "empty",
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn capture_carries_no_plaintext() {
        // 结构体里没有 String / Vec<u8> 字段 ⇒ 明文无法经由 Capture 泄露。
        let c = Capture {
            kind: ContentKind::Text,
            text_len: 42,
            image_len: 0,
        };
        assert_eq!(c.text_len, 42);
        assert_eq!(c.kind, ContentKind::Text);
    }

    #[test]
    fn probe_report_json_contains_no_payload() {
        let r = ProbeReport {
            platform: "macos",
            display_server: "aqua".into(),
            clipboard_readable: true,
            kind: ContentKind::Text,
            text_len: 7,
            image_len: 0,
            init_us: 1,
            capture_us: 2,
            write_back_attempted: false,
            write_back_ok: None,
            roundtrip_ok: None,
            restore_ok: None,
            error: None,
            unverified: vec!["热键"],
        };
        let json = r.to_json();
        // 只有长度，没有内容字段
        assert!(json.contains("\"text_len\": 7"));
        assert!(!json.contains("\"content\""));
        assert!(!json.contains("\"text\":"));
    }
}
