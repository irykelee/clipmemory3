//! 跨平台领域核心 —— 阶段 0 骨架。
//!
//! 总纲 §4.2 规则 1：core 不依赖任何 UI 工具包，也不直接调用系统剪贴板 / 密钥库。
//! 本 crate 因此**只定义类型与 trait**，具体平台能力由 `platform/*` 适配器提供。
//!
//! ⚠️ **core 是唯一事实源**：`Capture` / `PortError` / `ClipboardPort` / `ProbeReport`
//! 定义在此，`platform/*` **不得**再各自定义一份同义类型 —— 否则三平台的「同构」
//! 只是口头约定，编译器无从校验，跨平台差异会悄悄渗进来。
//!
//! ── 阶段 1 B 线第 1 步（原型级最小链路）新增的模块 ──
//!
//! · [`domain`] —— 条目模型：**四种原生表示分列存储**（总纲 §4.2 规则 5）+ 手写序列化
//! · [`storage`] —— 最小存储：内存 + 临时文件，同一个 trait；写操作串行化
//! · [`search`] —— 规范化 + 前缀 / 子串搜索（规则出处指向 2.x 的 `FuzzySearchMatcher`）
//! · [`crypto`] —— **接口先行**：只有 `trait Cipher`，没有实现 ⇒ core 仍然零依赖

pub mod crypto;
pub mod domain;
pub mod search;
pub mod storage;

mod codec;

use crate::domain::Representations;

/// 捕获到的内容类型。
///
/// ⚠️ **四种原生表示 + 空**：剪贴板在平台上原生就有这四种表示
/// （纯文本 / HTML / 图片 / 文件列表），它们**可以同时存在**于同一份剪贴板内容上
/// （例如从网页复制一段富文本 ⇒ 同时有纯文本与 HTML）。
/// ⇒ `ContentKind` 既是**主表示**的分类，也是 [`RepresentationProbe`] 的项标识。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ContentKind {
    /// 纯文本（UTF-8）。
    Text,
    /// HTML 富文本。
    Html,
    /// 图片。
    ///
    /// ⚠️ 平台原生编码不同（macOS TIFF / Linux PNG / Windows DIBV5），
    /// 但 `arboard` 读出时统一成 RGBA8 像素 ⇒ `len` 是**像素字节数**，
    /// 不是原生编码字节数（详见支持矩阵 §3 已知简化 ①）。
    Image,
    /// 文件列表（文件路径集合）。
    ///
    /// ⚠️ `len` 是**路径字节长度之和**；路径本身**不得**进入报告（隐私硬约束）。
    FileList,
    /// 剪贴板为空。
    Empty,
}

impl ContentKind {
    /// 是否属于「四种原生表示」之一（`Empty` 不是表示）。
    pub fn is_representation(self) -> bool {
        !matches!(self, ContentKind::Empty)
    }

    /// 稳定的字符串名（跨平台逐行对照用）。
    ///
    /// ⚠️ **一旦发布就不能改** —— 探针 JSON、支持矩阵、差异清单都按这个名字对照。
    pub fn as_str(self) -> &'static str {
        match self {
            ContentKind::Text => "text",
            ContentKind::Html => "html",
            ContentKind::Image => "image",
            ContentKind::FileList => "file_list",
            ContentKind::Empty => "empty",
        }
    }
}

/// 单一原生表示的探测结果（**只含元数据，不含内容**）。
///
/// ⚠️ 隐私硬约束：这个结构体**不得**出现明文、HTML 正文、文件路径或像素数据；
/// 只有长度、条目数与失败原因。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RepresentationProbe {
    /// 该表示的种类（`ContentKind::Empty` 不会出现）。
    pub kind: ContentKind,
    /// 是否成功读到该表示。
    pub present: bool,
    /// 内容的字节长度。
    ///
    /// · 文本 / HTML = UTF-8 字节数
    /// · 图片 = **RGBA8 像素**字节数（`arboard` 解码后的长度，不是平台原生编码长度）
    /// · 文件列表 = **路径字节长度之和**
    pub len: usize,
    /// 条目数（仅文件列表有值）。
    pub item_count: Option<usize>,
    /// 未读到时的原因（`arboard` 的错误文本，**不含剪贴板内容**）。
    ///
    /// ⚠️ 「该表示不存在」与「该表示存在但读失败」在本结构里**不区分** ——
    /// `arboard` 对两者可能返回同一个错误码 ⇒ **区分它们就是猜测**。
    pub error: Option<String>,
}

impl RepresentationProbe {
    /// 构造一个「未读到」的探测结果。
    pub fn absent(kind: ContentKind) -> Self {
        Self {
            kind,
            present: false,
            len: 0,
            item_count: None,
            error: None,
        }
    }

    /// 该结构是否携带了内容（用于机器校验隐私约束）。
    ///
    /// ⚠️ 这是**结构性断言**，不是运行时检查：字段类型决定了它不可能带内容
    /// （只有 `usize` / `bool` / `Option<String>` 错误文本）。
    pub fn contains_content(&self) -> bool {
        false
    }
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
    /// 四种原生表示的**逐项**探测结果。
    ///
    /// ⚠️ 与 `kind` 的关系：`kind` 是**主表示**（选哪一种作为代表），
    /// 本字段记录**并存情况** —— 「既有 HTML 又有纯文本」这类事实
    /// 只有这里能表达（总纲 §4.2 规则 5：不得把富文本/HTML 静默压成纯文本）。
    pub representations: Vec<RepresentationProbe>,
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

    /// 取回**内容本身**（四种原生表示**分列**）。
    ///
    /// ⚠️ **为什么与 [`capture`] 分开**（阶段 1 B 线第 2 步 · CLI 版）：
    ///   [`capture`] **刻意只返回元数据**（长度 / 计数）⇒ 一次 `{:?}` 就不会把
    ///   用户剪贴板内容写进日志 ⇒ 这是**隐私硬约束**，不能因为「要存历史」就放松。
    ///   但「把剪贴板存进历史」必须拿到**内容** ⇒ 故另开一个**显式**方法，
    ///   让调用方**明确地**、单独地为「我要内容」而调用它。
    ///
    /// ⚠️ **四种表示必须分列返回**（总纲 §4.2 规则 5）：
    ///   一次调用应当同时给出「纯文本 / HTML / 图片 / 文件列表」里**实际存在的**那些
    ///   ⇒ **不得**只给「主表示」（那会把「文本 + HTML」压成只有 HTML）。
    fn capture_content(&mut self) -> Result<Representations, PortError>;
}

/// 「恢复语义」自检的逐项结果。
///
/// ⚠️ **为什么需要它**（2026-11-16 第三轮独立核验发现）：
///   `restore_original` 的**生产适配器**（`RestoreSink for ArboardClipboard`
///   —— 即「哪一组表示 ↔ 哪个 arboard 调用」的映射）**无法单测**：
///   任何单测都要动**真实剪贴板** ⇒ 会破坏开发者正在用的剪贴板。
///   ⇒ 唯一能测的地方是**探针的写回模式**（CI runner 的剪贴板是**一次性**的）。
///   ⇒ 探针在写回模式里跑一遍「已知内容 → 恢复 → **读回比对**」，
///     把每一步的结果记进报告 ⇒ **三平台**都拿得到这份证据。
///
/// ⚠️ **只含检查名与布尔，绝不含剪贴板内容**（隐私硬约束）。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RestoreSemantics {
    /// 每项检查的结果：`(检查名, 是否通过)`。
    ///
    /// ⚠️ **顺序固定** ⇒ 可跨平台逐行比对（与 `representations` 同理）。
    pub checks: Vec<(String, bool)>,
}

impl RestoreSemantics {
    /// 全部检查都通过？
    pub fn all_ok(&self) -> bool {
        self.checks.iter().all(|(_, ok)| *ok)
    }

    /// 没通过的检查名 —— 报告里要能看出**是哪一步**坏了（而不是一个笼统的 false）。
    pub fn failed(&self) -> Vec<&str> {
        self.checks
            .iter()
            .filter(|(_, ok)| !*ok)
            .map(|(n, _)| n.as_str())
            .collect()
    }
}

/// 图片指纹（**纯数据**，不含任何 arboard / 平台类型 ⇒ core 保持平台无关）。
///
/// ⚠️ `Debug` **手写实现**，只报元数据（2026-11-16 第六轮独立核验 F-3）：
///   `bytes` 就是**用户剪贴板里的像素** ⇒ `#[derive(Debug)]` 会把它整段打印出来
///   ⇒ 一次 `{:?}` 就能把用户的图片内容写进日志 ⇒ 与本仓
///   「探针与日志一律不得输出内容本身」的隐私硬约束直接冲突。
///   ⇒ 只打印尺寸与字节**长度**。
#[derive(Clone, PartialEq, Eq)]
pub struct ImageFingerprint {
    pub width: usize,
    pub height: usize,
    /// 像素字节（RGBA8）。
    pub bytes: Vec<u8>,
}

impl std::fmt::Debug for ImageFingerprint {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        // ⚠️ 只输出**元数据**：尺寸 / 字节长度 —— 一个字节的像素都不许出现。
        f.debug_struct("ImageFingerprint")
            .field("width", &self.width)
            .field("height", &self.height)
            .field("bytes_len", &self.bytes.len())
            .finish()
    }
}

impl ImageFingerprint {
    /// 像素级**逐字节**相同？（尺寸 + 全部像素字节）
    ///
    /// ⚠️ 这里比的是**像素**，不是「编码后的字节」——
    ///   各平台读回的图片**编码**不同（PNG / TIFF）⇒ 逐字节比编码必然失败；
    ///   但**像素**必须一致 ⇒ 这才是「写回没走样」的判据。
    pub fn identical(&self, other: &ImageFingerprint) -> bool {
        self.width == other.width && self.height == other.height && self.bytes == other.bytes
    }
}

/// 「空」状态的读回结果：四种原生表示各自「读到了没有」。
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub struct EmptyReadBack {
    pub text_present: bool,
    pub html_present: bool,
    pub image_present: bool,
    pub file_list_present: bool,
}

/// 「恢复语义」七项检查的**纯数据输入**。
///
/// ⚠️ **为什么要有它**（2026-11-16 第五轮独立核验发现，Medium）：
///   七项检查原先**内联**在平台适配器里 ⇒ **判据表达式**与
///   **「哪一项对应哪个判据」的接线**都**零测试守护**：
///   实测把它们整体改成恒 `true`、或把 `html_group_exact` 弱化成
///   「HTML 存在即可」、或去掉 `alt` 精确比对、或把 `empty_really_empty`
///   弱化成「只看文本」—— **全套件依然全绿** ⇒ CI 会接受一份伪造的
///   「七项全过」报告。
///   ⇒ 现在把**判据与接线一起**搬进 core 的纯函数
///   （[`evaluate_restore_semantics`]）⇒ 平台层只负责「读到了什么」。
///
/// ⚠️ `Debug` **手写实现**，只报元数据（2026-11-16 第六轮独立核验 F-3）：
///   本结构体里装的是**用户剪贴板的内容原文**（纯文本 / HTML / 文件名）
///   ⇒ `#[derive(Debug)]` 会把它们整段打印出来 ⇒ 与 `Payload` 手写 `Debug`
///   （只报元数据）的既定标准**不一致** ⇒ 一次 `{:?}` 就能泄露用户内容。
#[derive(Clone, Default, PartialEq, Eq)]
pub struct RestoreSemanticsInputs {
    /// ① 纯文本：写入的原文 / 读回的原文。
    pub text_written: Option<String>,
    pub text_read_back: Option<String>,
    /// ② 图片：写入的指纹 / 读回的指纹。
    pub image_written: Option<ImageFingerprint>,
    pub image_read_back: Option<ImageFingerprint>,
    /// ③ HTML 组：写入的标记串 / 读回的 HTML；写入的纯文本替代 / 读回的纯文本。
    pub html_marker_written: Option<String>,
    pub html_read_back: Option<String>,
    pub alt_written: Option<String>,
    pub alt_read_back: Option<String>,
    /// ④ 文件列表：写入的文件名 / 读回的文件名。
    ///
    /// ⚠️ 只比**文件名**（不比完整路径）：各平台对路径的规范化不同
    /// （macOS 的 `/tmp` → `/private/tmp`、Windows 的 `\\?\`、Linux 的 `file://` URI）。
    pub file_names_written: Vec<String>,
    pub file_names_read_back: Vec<String>,
    /// ⑤ 空：读回后四种表示是否都读不到。
    pub empty_read_back: EmptyReadBack,
    /// ⑥ 多表示并存：恢复是否报失败（错误信息里有没有点名被丢的表示）。
    pub multi_restore_error: Option<String>,
}

impl std::fmt::Debug for RestoreSemanticsInputs {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        // ⚠️ 只输出**元数据**：长度 / 条目数 / 有无 —— 明文一个字都不许出现。
        fn len_of(v: &Option<String>) -> Option<usize> {
            v.as_ref().map(|s| s.len())
        }
        f.debug_struct("RestoreSemanticsInputs")
            .field("text_written_len", &len_of(&self.text_written))
            .field("text_read_back_len", &len_of(&self.text_read_back))
            .field("image_written", &self.image_written)
            .field("image_read_back", &self.image_read_back)
            .field(
                "html_marker_written_len",
                &len_of(&self.html_marker_written),
            )
            .field("html_read_back_len", &len_of(&self.html_read_back))
            .field("alt_written_len", &len_of(&self.alt_written))
            .field("alt_read_back_len", &len_of(&self.alt_read_back))
            .field("file_names_written_count", &self.file_names_written.len())
            .field(
                "file_names_read_back_count",
                &self.file_names_read_back.len(),
            )
            .field("empty_read_back", &self.empty_read_back)
            .field(
                "multi_restore_error_present",
                &self.multi_restore_error.is_some(),
            )
            .finish()
    }
}

/// 按固定顺序求值「恢复语义」七项检查。
///
/// ⚠️ **顺序固定**（`text_exact` / `image_exact` / `html_group_exact` /
///   `file_list_exact` / `empty_really_empty` / `multi_reports_failure` /
///   `drop_named_image`）⇒ 可跨平台逐行比对，CI 里也是硬断言。
///
/// ⚠️ **纯函数** ⇒ 可用合成输入做单元测试（不碰真实剪贴板），
///   判据被弱化时测试必须变红。
pub fn evaluate_restore_semantics(inputs: &RestoreSemanticsInputs) -> RestoreSemantics {
    let mut checks: Vec<(String, bool)> = Vec::new();

    // ① 纯文本：读回必须**逐字节相等**。
    checks.push((
        "text_exact".to_string(),
        match (&inputs.text_written, &inputs.text_read_back) {
            (Some(w), Some(r)) => w == r,
            _ => false,
        },
    ));

    // ② 图片：读回必须**像素级逐字节相等**。
    checks.push((
        "image_exact".to_string(),
        match (&inputs.image_written, &inputs.image_read_back) {
            (Some(w), Some(r)) => w.identical(r),
            _ => false,
        },
    ));

    // ③ HTML 组：HTML 必须**含标记串**，**且**纯文本替代必须**逐字节相等**。
    //    ⚠️ HTML **不能逐字节比对**：macOS 的 `set_html` 会包一层完整 HTML 文档
    //    （`arboard-3.7.0/src/platform/osx.rs:319`），Windows 会写成 CF_HTML blob
    //    ⇒ 读回**必然**与输入不同 ⇒ 判据用「含标记串」（三平台都成立）。
    checks.push((
        "html_group_exact".to_string(),
        match (
            &inputs.html_marker_written,
            &inputs.html_read_back,
            &inputs.alt_written,
            &inputs.alt_read_back,
        ) {
            (Some(marker), Some(html), Some(alt_w), Some(alt_r)) => {
                html.contains(marker.as_str()) && alt_w == alt_r
            }
            _ => false,
        },
    ));

    // ④ 文件列表：条目数一致且**文件名**逐个一致。
    checks.push((
        "file_list_exact".to_string(),
        !inputs.file_names_written.is_empty()
            && inputs.file_names_written == inputs.file_names_read_back,
    ));

    // ⑤ 空：写回后四种表示必须**都读不到**（真清空，不是写了个空串）。
    checks.push((
        "empty_really_empty".to_string(),
        !inputs.empty_read_back.text_present
            && !inputs.empty_read_back.html_present
            && !inputs.empty_read_back.image_present
            && !inputs.empty_read_back.file_list_present,
    ));

    // ⑥ 多表示并存：**必须报失败**（独占语义 ⇒ 不可能完整恢复）。
    checks.push((
        "multi_reports_failure".to_string(),
        inputs.multi_restore_error.is_some(),
    ));

    // ⑦ 错误信息必须**点名**被丢弃的表示。
    checks.push((
        "drop_named_image".to_string(),
        inputs
            .multi_restore_error
            .as_deref()
            .map(|e| e.contains("image"))
            .unwrap_or(false),
    ));

    RestoreSemantics { checks }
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
    /// **图片**写回往返是否成功（写入哨兵图片 → 捕获 → 写回 → 读回逐字节比对）。
    ///
    /// ⚠️ 与 `roundtrip_ok`（文本哨兵往返）是**两条独立证据**：
    /// 文本通了不代表图片通了（`arboard` 的图片路径在三个平台各有后端）。
    /// ⚠️ `None` = 未尝试（只读模式）。
    pub image_roundtrip_ok: Option<bool>,
    /// 探针跑完后**是否成功把用户原本的剪贴板内容恢复回去**。
    ///
    /// ⚠️ 这是隐私产品的硬指标：探针会短暂改动剪贴板，若恢复失败 ⇒
    /// **用户内容被吃掉**，必须一眼可见。
    pub restore_ok: Option<bool>,
    /// 「恢复语义」自检的逐项结果（**只读模式 = None**）。
    ///
    /// ⚠️ 这不是「探针自己恢复了没有」，而是「**恢复能力本身**对不对」：
    ///   纯文本 / 图片 / HTML 组 / 文件列表 / 空 —— 每一组写回后**读回比对**，
    ///   以及「多表示并存必须报失败」。详见 [`RestoreSemantics`]。
    pub restore_semantics: Option<RestoreSemantics>,
    pub error: Option<String>,
    pub unverified: Vec<&'static str>,
    /// 四种原生表示的逐项探测结果（G0-2「原始表示差异清单」的机器可读来源）。
    pub representations: Vec<RepresentationProbe>,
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
            "  \"image_roundtrip_ok\": {},\n",
            opt_bool(self.image_roundtrip_ok)
        ));
        s.push_str(&format!(
            "  \"restore_ok\": {},\n",
            opt_bool(self.restore_ok)
        ));
        // ⚠️ 恢复语义自检：固定顺序的 `(检查名, 是否通过)` 列表。
        //   只含**元数据**，不含任何剪贴板内容。
        s.push_str("  \"restore_semantics\": ");
        match &self.restore_semantics {
            None => s.push_str("null,\n"),
            Some(rs) => {
                s.push_str("[\n");
                for (i, (name, ok)) in rs.checks.iter().enumerate() {
                    let comma = if i + 1 == rs.checks.len() { "" } else { "," };
                    s.push_str(&format!(
                        "    {{ \"check\": \"{}\", \"ok\": {} }}{}\n",
                        name.replace('"', "'"),
                        ok,
                        comma
                    ));
                }
                s.push_str("  ],\n");
            }
        }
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
        s.push_str(&format!("  \"unverified\": [{}],\n", items.join(", ")));
        // ⚠️ 四种原生表示的清单：**固定四项、固定顺序**
        // （G0-2 的「原始表示差异清单」要跨平台逐行对照 ⇒ 顺序不能漂）。
        s.push_str("  \"representations\": [\n");
        for (i, r) in self.representations.iter().enumerate() {
            let comma = if i + 1 == self.representations.len() {
                ""
            } else {
                ","
            };
            s.push_str(&format!(
                "    {{ \"kind\": \"{}\", \"present\": {}, \"len\": {}, \"item_count\": {}, \"error\": {} }}{}\n",
                content_kind_str(r.kind),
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
        s.push_str("  ]\n");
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
    k.as_str()
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 构造一份「四种原生表示全空」的清单（测试夹具）。
    fn empty_survey() -> Vec<RepresentationProbe> {
        vec![
            RepresentationProbe::absent(ContentKind::Text),
            RepresentationProbe::absent(ContentKind::Html),
            RepresentationProbe::absent(ContentKind::Image),
            RepresentationProbe::absent(ContentKind::FileList),
        ]
    }

    #[test]
    fn capture_carries_no_plaintext() {
        // 结构体里没有 String / Vec<u8> 字段 ⇒ 明文无法经由 Capture 泄露。
        let c = Capture {
            kind: ContentKind::Text,
            text_len: 42,
            image_len: 0,
            representations: empty_survey(),
        };
        assert_eq!(c.text_len, 42);
        assert_eq!(c.kind, ContentKind::Text);
        // 表示清单里也不得有内容字段
        for r in &c.representations {
            assert!(!r.contains_content());
        }
    }

    #[test]
    fn debug_output_never_leaks_clipboard_content() {
        // ⚠️ 2026-11-16 第六轮独立核验 F-3：`ImageFingerprint` 与
        //   `RestoreSemanticsInputs` 原先 `#[derive(Debug)]` ⇒ 一次 `{:?}`
        //   就能把**用户的像素字节**与**明文原文**整段打进日志。
        // ⇒ 现在两个类型都手写 `Debug`（只报元数据）⇒ 这条测试守住它。

        // ① 图片指纹：像素字节不得出现
        let fp = ImageFingerprint {
            width: 2,
            height: 2,
            bytes: vec![0xAB; 300],
        };
        let fp_dbg = format!("{:?}", fp);
        assert!(
            !fp_dbg.contains("171"),
            "ImageFingerprint 的 Debug 泄露了像素字节：{fp_dbg}"
        );
        // ⚠️ 断言它**不是空的**（否则「什么都没打印」也能骗过上面的断言）
        assert!(
            fp_dbg.contains("bytes_len: 300"),
            "ImageFingerprint 的 Debug 必须仍报元数据（字节长度）：{fp_dbg}"
        );

        // ② 恢复语义输入：明文 / HTML / 文件名不得出现
        let inputs = RestoreSemanticsInputs {
            text_written: Some("SECRET".into()),
            text_read_back: Some("SECRET".into()),
            image_written: Some(fp.clone()),
            image_read_back: Some(fp.clone()),
            html_marker_written: Some("SECRET".into()),
            html_read_back: Some("<b>SECRET</b>".into()),
            alt_written: Some("SECRET".into()),
            alt_read_back: Some("SECRET".into()),
            file_names_written: vec!["SECRET.txt".into()],
            file_names_read_back: vec!["SECRET.txt".into()],
            empty_read_back: EmptyReadBack::default(),
            multi_restore_error: Some("SECRET".into()),
        };
        let dbg = format!("{:?}", inputs);
        assert!(
            !dbg.contains("SECRET"),
            "RestoreSemanticsInputs 的 Debug 泄露了用户内容：{dbg}"
        );
        assert!(
            dbg.contains("file_names_written_count: 1"),
            "RestoreSemanticsInputs 的 Debug 必须仍报元数据（条目数）：{dbg}"
        );
    }

    #[test]
    fn content_kind_covers_four_native_representations_plus_empty() {
        // G0-2 的「原始表示差异清单」要求能逐项报告四种原生表示
        // ⇒ ContentKind 必须能表达它们，且**每一项都要有稳定的字符串名**
        // （清单是跨平台逐行对照的，名字变了对照就失效了）。
        assert_eq!(content_kind_str(ContentKind::Text), "text");
        assert_eq!(content_kind_str(ContentKind::Html), "html");
        assert_eq!(content_kind_str(ContentKind::Image), "image");
        assert_eq!(content_kind_str(ContentKind::FileList), "file_list");
        assert_eq!(content_kind_str(ContentKind::Empty), "empty");

        // 四种原生表示 + 空 —— 恰好五个，不多不少。
        let all = [
            ContentKind::Text,
            ContentKind::Html,
            ContentKind::Image,
            ContentKind::FileList,
            ContentKind::Empty,
        ];
        let mut names: Vec<&str> = all.iter().map(|k| content_kind_str(*k)).collect();
        names.sort_unstable();
        names.dedup();
        assert_eq!(names.len(), 5, "ContentKind 的字符串名必须互不相同");
    }

    #[test]
    fn representation_probe_reports_metadata_only() {
        let p = RepresentationProbe {
            kind: ContentKind::FileList,
            present: true,
            len: 123,
            item_count: Some(3),
            error: None,
        };
        assert!(!p.contains_content());
        assert_eq!(p.item_count, Some(3));

        let failed = RepresentationProbe {
            kind: ContentKind::Html,
            present: false,
            len: 0,
            item_count: None,
            error: Some("Requested format is not available".into()),
        };
        assert!(!failed.present);
        assert!(failed.error.is_some());
    }

    #[test]
    fn probe_report_json_lists_four_representations_in_fixed_order() {
        // 清单是**跨平台逐行对照**的产物 ⇒ 顺序与项数必须固定，
        // 否则「macOS 有 HTML / Linux 没有」这类结论无法从 JSON 里读出来。
        let mut survey = empty_survey();
        survey[1] = RepresentationProbe {
            kind: ContentKind::Html,
            present: true,
            len: 64,
            item_count: None,
            error: None,
        };

        let r = ProbeReport {
            platform: "macos",
            display_server: "aqua".into(),
            clipboard_readable: true,
            kind: ContentKind::Html,
            text_len: 7,
            image_len: 0,
            init_us: 1,
            capture_us: 2,
            write_back_attempted: false,
            write_back_ok: None,
            roundtrip_ok: None,
            image_roundtrip_ok: None,
            restore_ok: None,
            restore_semantics: None,
            error: None,
            unverified: vec!["热键"],
            representations: survey,
        };
        let json = r.to_json();

        let expected = concat!(
            "  \"representations\": [\n",
            "    { \"kind\": \"text\", \"present\": false, \"len\": 0, \"item_count\": null, \"error\": null },\n",
            "    { \"kind\": \"html\", \"present\": true, \"len\": 64, \"item_count\": null, \"error\": null },\n",
            "    { \"kind\": \"image\", \"present\": false, \"len\": 0, \"item_count\": null, \"error\": null },\n",
            "    { \"kind\": \"file_list\", \"present\": false, \"len\": 0, \"item_count\": null, \"error\": null }\n",
            "  ]",
        );
        assert!(
            json.contains(expected),
            "representations 块必须固定四项、固定顺序：\n{json}\n期望包含：\n{expected}"
        );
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
            image_roundtrip_ok: None,
            restore_ok: None,
            restore_semantics: None,
            error: None,
            unverified: vec!["热键"],
            representations: empty_survey(),
        };
        let json = r.to_json();
        // 只有长度，没有内容字段
        assert!(json.contains("\"text_len\": 7"));
        assert!(!json.contains("\"content\""));
        assert!(!json.contains("\"text\":"));
        // 新增的图片往返字段也必须是可空布尔，不能变成内容载体
        assert!(json.contains("\"image_roundtrip_ok\": null"));
    }

    // ── 「恢复语义」七项判据（2026-11-16 第五轮独立核验 F5）───────────────
    //
    // ⚠️ 为什么这些测试必须存在：
    //   七项检查原先**内联**在平台适配器里 ⇒ 判据表达式与接线都零守护 ⇒
    //   实测把它们改成恒 `true` / 弱化判据，**全套件依然全绿**。
    //   ⇒ 现在判据在 core 的纯函数里 ⇒ 弱化必须让这里变红。

    /// 「坏哪一项 → 期望失败项 → 怎么坏」的用例表。
    type BrokenCase = (
        &'static str,
        Vec<&'static str>,
        Box<dyn Fn(&mut RestoreSemanticsInputs)>,
    );

    /// 构造一份「七项全过」的合成输入（测试夹具）。
    fn all_ok_inputs() -> RestoreSemanticsInputs {
        RestoreSemanticsInputs {
            text_written: Some("t".into()),
            text_read_back: Some("t".into()),
            image_written: Some(ImageFingerprint {
                width: 2,
                height: 2,
                bytes: vec![1, 2, 3, 4],
            }),
            image_read_back: Some(ImageFingerprint {
                width: 2,
                height: 2,
                bytes: vec![1, 2, 3, 4],
            }),
            html_marker_written: Some("marker".into()),
            html_read_back: Some("<html>marker</html>".into()),
            alt_written: Some("alt".into()),
            alt_read_back: Some("alt".into()),
            file_names_written: vec!["a.txt".into()],
            file_names_read_back: vec!["a.txt".into()],
            empty_read_back: EmptyReadBack::default(),
            multi_restore_error: Some("丢了 image".into()),
        }
    }

    /// 七项检查的**名字与顺序**必须固定（CI 里是硬断言，跨平台要逐行对照）。
    #[test]
    fn restore_semantics_checks_have_fixed_names_and_order() {
        let s = evaluate_restore_semantics(&all_ok_inputs());
        let names: Vec<&str> = s.checks.iter().map(|(n, _)| n.as_str()).collect();
        assert_eq!(
            names,
            vec![
                "text_exact",
                "image_exact",
                "html_group_exact",
                "file_list_exact",
                "empty_really_empty",
                "multi_reports_failure",
                "drop_named_image",
            ],
            "七项检查的名字与顺序必须固定"
        );
    }

    /// 合成输入全对时，七项必须**全过**（否则 CI 的硬断言会永远红）。
    #[test]
    fn restore_semantics_passes_when_everything_matches() {
        let s = evaluate_restore_semantics(&all_ok_inputs());
        assert!(
            s.all_ok(),
            "全对的合成输入必须全过，实际失败项：{:?}",
            s.failed()
        );
    }

    /// ⚠️ **弱化判据必须让测试变红** —— 这是 F5 的核心。
    #[test]
    fn restore_semantics_detects_each_weakened_criterion() {
        // ① 纯文本读回**不一致** ⇒ 必须不通过
        let mut i = all_ok_inputs();
        i.text_read_back = Some("different".into());
        assert!(
            !evaluate_restore_semantics(&i).all_ok(),
            "纯文本读回不一致时必须判失败"
        );

        // ② 图片像素**不一致** ⇒ 必须不通过
        let mut i = all_ok_inputs();
        i.image_read_back = Some(ImageFingerprint {
            width: 2,
            height: 2,
            bytes: vec![9, 9, 9, 9],
        });
        assert!(
            !evaluate_restore_semantics(&i).all_ok(),
            "图片像素不一致时必须判失败"
        );
        // 尺寸不同也要失败
        let mut i = all_ok_inputs();
        i.image_read_back = Some(ImageFingerprint {
            width: 4,
            height: 2,
            bytes: vec![1, 2, 3, 4],
        });
        assert!(
            !evaluate_restore_semantics(&i).all_ok(),
            "图片尺寸不一致时必须判失败"
        );

        // ③ HTML **不含标记串** ⇒ 必须不通过
        let mut i = all_ok_inputs();
        i.html_read_back = Some("<html>别的</html>".into());
        assert!(
            !evaluate_restore_semantics(&i).all_ok(),
            "HTML 不含标记串时必须判失败"
        );
        // ③′ HTML 含标记串但 **alt（纯文本替代）不一致** ⇒ 必须不通过
        //     （M10 变异：去掉 alt 精确比对 ⇒ 这条会漏）
        let mut i = all_ok_inputs();
        i.alt_read_back = Some("别的".into());
        assert!(
            !evaluate_restore_semantics(&i).all_ok(),
            "alt（纯文本替代）不一致时必须判失败 —— 去掉这条判据就会漏"
        );

        // ④ 文件名**不一致** ⇒ 必须不通过
        let mut i = all_ok_inputs();
        i.file_names_read_back = vec!["b.txt".into()];
        assert!(
            !evaluate_restore_semantics(&i).all_ok(),
            "文件名不一致时必须判失败"
        );
        // ④′ 文件列表**为空** ⇒ 必须不通过（写回了 0 个文件不算「一致」）
        let mut i = all_ok_inputs();
        i.file_names_read_back = Vec::new();
        assert!(
            !evaluate_restore_semantics(&i).all_ok(),
            "文件列表读回为空时必须判失败"
        );

        // ⑤ 「空」只清了文本、**图片还在** ⇒ 必须不通过
        //     （M11 变异：只看 text ⇒ 这条会漏）
        let mut i = all_ok_inputs();
        i.empty_read_back = EmptyReadBack {
            text_present: false,
            html_present: false,
            image_present: true,
            file_list_present: false,
        };
        assert!(
            !evaluate_restore_semantics(&i).all_ok(),
            "空判定只看文本会漏 —— 图片还在时必须判失败"
        );

        // ⑥ 多表示并存**没报错** ⇒ 必须不通过
        let mut i = all_ok_inputs();
        i.multi_restore_error = None;
        assert!(
            !evaluate_restore_semantics(&i).all_ok(),
            "多表示并存未报错时必须判失败"
        );

        // ⑦ 错误信息**没点名 image** ⇒ 必须不通过
        let mut i = all_ok_inputs();
        i.multi_restore_error = Some("丢了别的表示".into());
        assert!(
            !evaluate_restore_semantics(&i).all_ok(),
            "错误信息没点名被丢的表示时必须判失败"
        );
    }

    /// ⚠️ **接线**也要守：七项必须**各自独立**，不能被一处弱化带成全过。
    ///   （M8 变异：把七项整体改成恒 `true` ⇒ 这里会红）
    #[test]
    fn restore_semantics_checks_are_independent() {
        let s = evaluate_restore_semantics(&all_ok_inputs());
        assert_eq!(s.checks.len(), 7, "必须恰好七项");
        for (name, ok) in &s.checks {
            assert!(*ok, "全对的合成输入里 `{name}` 必须通过");
        }
        // 每一项单独坏掉时，**只有它（及与它同源的那一项）**不通过（接线没串味）
        //
        // ⚠️ `multi_reports_failure` 与 `drop_named_image` **同源**
        //   （都读 `multi_restore_error`）⇒ 错误信息整个消失时两项一起失败，
        //   这是**设计如此**（错误信息没了 ⇒ 既没报失败、也没点名）。
        let broken: Vec<BrokenCase> = vec![
            (
                "text_exact",
                vec!["text_exact"],
                Box::new(|i: &mut RestoreSemanticsInputs| i.text_read_back = None),
            ),
            (
                "image_exact",
                vec!["image_exact"],
                Box::new(|i: &mut RestoreSemanticsInputs| i.image_read_back = None),
            ),
            (
                "html_group_exact",
                vec!["html_group_exact"],
                Box::new(|i: &mut RestoreSemanticsInputs| i.html_read_back = None),
            ),
            (
                "file_list_exact",
                vec!["file_list_exact"],
                Box::new(|i: &mut RestoreSemanticsInputs| {
                    i.file_names_read_back = vec!["x".into()]
                }),
            ),
            (
                "empty_really_empty",
                vec!["empty_really_empty"],
                Box::new(|i: &mut RestoreSemanticsInputs| i.empty_read_back.text_present = true),
            ),
            (
                "multi_reports_failure",
                vec!["multi_reports_failure", "drop_named_image"],
                Box::new(|i: &mut RestoreSemanticsInputs| i.multi_restore_error = None),
            ),
            (
                "drop_named_image",
                vec!["drop_named_image"],
                Box::new(|i: &mut RestoreSemanticsInputs| i.multi_restore_error = Some("x".into())),
            ),
        ];
        for (label, expect_fail, break_it) in broken {
            let mut i = all_ok_inputs();
            break_it(&mut i);
            let s = evaluate_restore_semantics(&i);
            let failed = s.failed();
            assert_eq!(
                failed, expect_fail,
                "只坏 `{label}` 时，失败项必须**恰好**是 {expect_fail:?}（实际：{failed:?}）"
            );
        }
    }
}
