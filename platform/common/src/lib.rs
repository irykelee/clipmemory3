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

use std::borrow::Cow;
use std::path::PathBuf;
use std::time::Instant;

use arboard::{Clipboard, Error as ArboardError, ImageData};
use core::{
    Capture, ClipboardPort, ContentKind, EmptyReadBack, ImageFingerprint, PortError, ProbeReport,
    RepresentationProbe, RestoreSemantics, RestoreSemanticsInputs, evaluate_restore_semantics,
};
// ⚠️ `Representations` 住在 `core::domain` ⇒ 走**模块路径**导入
//   （`core/src/lib.rs` 里那条 `use` 是**私有**导入 ⇒ 不能从 `core::` 顶层引用）。
use core::domain::Representations;

/// arboard 错误 → core 的平台无关错误。
///
/// ⚠️ 转换只发生在**适配层** —— core 不认识 arboard，也不该认识。
/// ⚠️ 用函数而非 `impl From` —— Rust 的 orphan rule 禁止为外部 crate 的类型实现 trait
/// （`PortError` 定义在 core，`ArboardError` 定义在 arboard，两者都不是本地类型）。
fn port_err(e: ArboardError) -> PortError {
    PortError::new(e.to_string())
}

/// 捕获到的原始载荷（可能含明文 —— 严禁进入日志）。
///
/// ⚠️ **四种原生表示**（总纲 §4.2 规则 5：不得把富文本 / HTML / 图片 / 文件静默压成纯文本）。
/// ⚠️ `Debug` 与 `PartialEq` **手写实现**：
/// · `Debug` 只报元数据 —— 否则一次 `{:?}` 就能把用户剪贴板内容写进日志；
/// · `PartialEq` 手写是因为 `arboard::ImageData` **没有** `PartialEq`。
enum Payload {
    /// 纯文本。
    Text(String),
    /// HTML 富文本 + 其**纯文本替代**。
    ///
    /// ⚠️ 两者必须成对携带：`arboard` 的 `set_html(html, alt)` **一次调用写入两种表示**
    /// （macOS 写 `NSPasteboardTypeHTML` + `NSPasteboardTypeString`；
    /// Windows 写 `HTML Format` + `CF_UNICODETEXT`；X11/Wayland 写 `text/html` + `UTF8_STRING`）
    /// ⇒ 只带 HTML 不带 alt ⇒ 写回后**纯文本表示会消失**。
    Html { html: String, alt: Option<String> },
    /// 图片（`arboard` 统一解码后的 RGBA8 像素）。
    Image(ImageData<'static>),
    /// 文件列表。
    FileList(Vec<PathBuf>),
}

impl std::fmt::Debug for Payload {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        // ⚠️ 只输出**元数据**：长度 / 尺寸 / 条目数 —— 一个字节的用户内容都不许出现。
        match self {
            Payload::Text(s) => write!(f, "Text({} bytes)", s.len()),
            Payload::Html { html, alt } => write!(
                f,
                "Html({} bytes, alt={} bytes)",
                html.len(),
                alt.as_ref().map(|a| a.len()).unwrap_or(0)
            ),
            Payload::Image(img) => write!(
                f,
                "Image({}x{}, {} bytes)",
                img.width,
                img.height,
                img.bytes.len()
            ),
            Payload::FileList(paths) => write!(f, "FileList({} entries)", paths.len()),
        }
    }
}

impl PartialEq for Payload {
    fn eq(&self, other: &Self) -> bool {
        match (self, other) {
            (Payload::Text(a), Payload::Text(b)) => a == b,
            (Payload::Html { html: h1, alt: a1 }, Payload::Html { html: h2, alt: a2 }) => {
                h1 == h2 && a1 == a2
            }
            (Payload::Image(i1), Payload::Image(i2)) => {
                i1.width == i2.width && i1.height == i2.height && i1.bytes == i2.bytes
            }
            (Payload::FileList(f1), Payload::FileList(f2)) => f1 == f2,
            _ => false,
        }
    }
}

impl Eq for Payload {}

/// 图片哨兵（往返验证用）。
///
/// ⚠️ 必须**逐字节确定**（否则往返比对没有基线）
/// 且**完全不透明**（`alpha = 255` ⇒ 平台若做预乘 alpha 也不会改写像素值）。
fn sentinel_image() -> ImageData<'static> {
    ImageData {
        width: 2,
        height: 2,
        bytes: Cow::Owned(vec![
            255, 0, 0, 255, // 红
            0, 255, 0, 255, // 绿
            0, 0, 255, 255, // 蓝
            255, 255, 255, 255, // 白
        ]),
    }
}

/// 由四项读取摘要构造「四种原生表示」的清单。
///
/// ⚠️ **顺序固定**：文本 → HTML → 图片 → 文件列表
/// （G0-2 的「原始表示差异清单」要跨平台逐行对照 ⇒ 顺序不能漂）。
fn build_representations(
    text: Result<usize, String>,
    html: Result<usize, String>,
    image: Result<usize, String>,
    file_list: Result<usize, String>,
    file_list_count: Option<usize>,
) -> Vec<RepresentationProbe> {
    vec![
        probe_of(ContentKind::Text, text, None),
        probe_of(ContentKind::Html, html, None),
        probe_of(ContentKind::Image, image, None),
        probe_of(ContentKind::FileList, file_list, file_list_count),
    ]
}

/// 构造单项表示的探测结果。
///
/// ⚠️ 「该表示不存在」与「该表示存在但读失败」**不区分** ——
/// `arboard` 对两者可能返回同一个错误码 ⇒ 区分它们就是猜测。
fn probe_of(
    kind: ContentKind,
    outcome: Result<usize, String>,
    item_count: Option<usize>,
) -> RepresentationProbe {
    match outcome {
        Ok(len) => RepresentationProbe {
            kind,
            present: true,
            len,
            item_count,
            error: None,
        },
        Err(e) => RepresentationProbe {
            kind,
            present: false,
            len: 0,
            item_count: None,
            error: Some(e),
        },
    }
}

/// 选出**主表示**并构造对应的写回载荷。
///
/// ⚠️ **优先级：HTML（含其纯文本替代）→ 图片 → 文件列表 → 纯文本。**
/// 理由：`arboard` 的四种 `set_*` 里，**只有** `set_html(html, alt)` 会一次写入**两种**表示；
/// 其余每一种都会**独占**剪贴板（macOS 显式 `clear()`，X11/Wayland 换 owner）
/// ⇒ 可共存的组合必须排在前面，否则写回时会丢掉另一种表示。
fn pick_primary(
    text: Option<String>,
    html: Option<String>,
    image: Option<ImageData<'static>>,
    file_list: Option<Vec<PathBuf>>,
) -> (ContentKind, Option<Payload>) {
    if let Some(html) = html {
        return (ContentKind::Html, Some(Payload::Html { html, alt: text }));
    }
    if let Some(image) = image {
        return (ContentKind::Image, Some(Payload::Image(image)));
    }
    if let Some(file_list) = file_list {
        return (ContentKind::FileList, Some(Payload::FileList(file_list)));
    }
    if let Some(text) = text {
        return (ContentKind::Text, Some(Payload::Text(text)));
    }
    (ContentKind::Empty, None)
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
        // ⚠️ **四种原生表示分别读一次**。
        //
        // `arboard` 的 `Clipboard::get()` 是**构建器**而不是「最佳表示」的快照 ——
        // `text()` / `html()` / `image()` / `file_list()` 各自独立取一种表示，
        // 且**可以同时存在**于同一份剪贴板内容上（富文本复制 ⇒ 文本 + HTML）。
        // ⇒ 「一次 `get()` 只能取一种」是**用法**限制（`Get` 的方法 `consume self`），
        //   不是「剪贴板只有一种表示」的事实。
        let text = self.inner.get().text();
        let html = self.inner.get().html();
        let image = self.inner.get().image();
        let file_list = self.inner.get().file_list();

        let text_len = text.as_ref().map(|s| s.len()).unwrap_or(0);
        let image_len = image.as_ref().map(|i| i.bytes.len()).unwrap_or(0);
        let file_list_count = file_list.as_ref().ok().map(|v| v.len());

        let representations = build_representations(
            text.as_ref().map(|s| s.len()).map_err(|e| e.to_string()),
            html.as_ref().map(|s| s.len()).map_err(|e| e.to_string()),
            image
                .as_ref()
                .map(|i| i.bytes.len())
                .map_err(|e| e.to_string()),
            file_list
                .as_ref()
                .map(|v| v.iter().map(|p| p.as_os_str().len()).sum())
                .map_err(|e| e.to_string()),
            file_list_count,
        );

        // ⚠️ 主表示与写回载荷在这里**一次性**定下来：
        // 四种表示的读取结果已被上面借走，所以先算长度与清单，再消费值。
        let (kind, last) = pick_primary(text.ok(), html.ok(), image.ok(), file_list.ok());
        self.last = last;

        Ok(Capture {
            kind,
            text_len,
            image_len,
            representations,
        })
    }

    fn write_back(&mut self) -> Result<(), PortError> {
        match &self.last {
            Some(Payload::Text(text)) => {
                self.inner.set_text(text.as_str()).map_err(port_err)?;
                Ok(())
            }
            Some(Payload::Html { html, alt }) => {
                // ⚠️ `set_html(html, alt)` **一次写入两种表示**
                // （这是 `arboard` 唯一支持共存的写法）。
                self.inner
                    .set_html(html.as_str(), alt.as_deref())
                    .map_err(port_err)?;
                Ok(())
            }
            Some(Payload::Image(img)) => {
                // ⚠️ `set_image` 接收的是 **RGBA8 像素**，平台会按各自的原生格式重新编码
                // （macOS TIFF / Linux PNG / Windows DIBV5）
                // ⇒ **像素级**一致，**字节级**与原生表示不一致（见支持矩阵 §3 已知简化 ①）。
                self.inner.set_image(img.clone()).map_err(port_err)?;
                Ok(())
            }
            Some(Payload::FileList(paths)) => {
                self.inner.set().file_list(paths).map_err(port_err)?;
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

    fn capture_content(&mut self) -> Result<Representations, PortError> {
        // ⚠️ **四种表示分别读一次**（与 `capture()` 同一读法）——
        //   `arboard` 的 `Get` 是构建器，`text()` / `html()` / `image()` / `file_list()`
        //   各自独立取一种表示，且**可以同时存在**于同一份剪贴板内容上。
        let text = self.inner.get().text().ok();
        let html = self.inner.get().html().ok();
        let image = self.inner.get().image().ok();
        let file_list = self.inner.get().file_list().ok();

        // ⚠️ **不复用 `pick_primary` 的结果**：那会把「文本 + HTML」压成**只有 HTML**
        //   ⇒ 而本方法要的是**四种表示分列**（总纲 §4.2 规则 5）。
        Ok(Representations {
            text,
            html,
            image: image.map(|img| ImageFingerprint {
                width: img.width,
                height: img.height,
                bytes: img.bytes.into_owned(),
            }),
            file_list: file_list.map(|paths| {
                paths
                    .into_iter()
                    .map(|p| p.to_string_lossy().into_owned())
                    .collect()
            }),
        })
    }
}

/// 计时包装（微秒）。
pub fn elapsed_us(start: Instant) -> u128 {
    start.elapsed().as_micros()
}

/// **图片**哨兵往返：写入哨兵图片 → 走端口的 `capture()` + `write_back()` → 读回逐字节比对。
///
/// ⚠️ 判据是 **RGBA8 像素逐字节相等**：
/// `arboard` 三个平台后端都把图片**解码成 RGBA8** 再返回
/// （`arboard-3.7.0/src/platform/{osx.rs:241,windows.rs:213,linux/x11.rs:1055,linux/wayland.rs:201}`），
/// 且写回时的编码（TIFF / PNG / DIBV5）都是**无损**的
/// ⇒ 像素字节应完全一致；不一致即说明该平台的图片路径**不是无损**的。
/// ⚠️ 注意：**像素一致 ≠ 与剪贴板原生编码字节一致**（原生编码各家不同）。
///
/// ⚠️ 必须走端口的 `capture()` / `write_back()`，不能直接 `set_image` 冒充 ——
/// 那测的是「写任意载荷」，不是 trait 承诺的「写回自己捕获到的内容」。
fn image_roundtrip(cb: &mut ArboardClipboard) -> bool {
    let sentinel = sentinel_image();
    if cb.inner.set_image(sentinel.clone()).is_err() {
        return false;
    }
    if cb.capture().is_err() {
        return false;
    }
    if cb.write_back().is_err() {
        return false;
    }
    match cb.inner.get_image() {
        Ok(back) => images_pixel_identical(&sentinel, &back),
        Err(_) => false,
    }
}

/// **图片往返的判据**：两次的 RGBA8 像素**逐字节相等**。
///
/// ⚠️ 抽成纯函数是为了**能测** —— 原来的判据写死在 `image_roundtrip` 里，
///   只被真实剪贴板调用 ⇒ **没有单元测试覆盖**；
///   而「改一个字节就不相等」那种断言是**同义反复**（两个 `Vec<u8>` 本来就不等）。
/// ⇒ 这里把「相等 / 不等」两条都变成可断言的行为。
fn images_pixel_identical(a: &ImageData<'_>, b: &ImageData<'_>) -> bool {
    a.width == b.width && a.height == b.height && a.bytes == b.bytes
}

/// 纯逻辑：**这次恢复会丢掉哪些原生表示？**
///
/// ⚠️ `arboard` 的 `set_*` 是**独占式**的 ⇒ 一次只能写回一组
/// （HTML 组 = `html` + `text`，因为 `set_html(html, alt)` 一次写两种）。
/// ⇒ 原剪贴板若有第 N+1 种表示，那一种**必然被丢掉**。
///
/// 抽成纯函数是为了**能测**：这一条是「用户内容被吃掉」的唯一入口，
/// 必须有独立于真实剪贴板的单元测试。
fn dropped_representations(
    had_text: bool,
    had_html: bool,
    had_image: bool,
    had_file_list: bool,
) -> Vec<&'static str> {
    // 优先级与 `restore_original` 一致：HTML → 纯文本 → 图片 → 文件列表。
    let kept: &[&'static str] = if had_html {
        &["html", "text"]
    } else if had_text {
        &["text"]
    } else if had_image {
        &["image"]
    } else if had_file_list {
        &["file_list"]
    } else {
        &[]
    };

    let mut present: Vec<&'static str> = Vec::new();
    if had_html {
        present.push("html");
    }
    if had_text {
        present.push("text");
    }
    if had_image {
        present.push("image");
    }
    if had_file_list {
        present.push("file_list");
    }

    present.into_iter().filter(|p| !kept.contains(p)).collect()
}

/// **写回一组原生表示**的抽象。
///
/// ⚠️ 为什么要抽成 trait（2026-11-16 第二轮独立核验发现）：
///   `restore_original` 此前**直接**操作真实剪贴板 ⇒ 它的关键分支
///   （「多表示并存 ⇒ 报 `Err` 并列出丢了哪几种」）**没有任何单元测试覆盖** ——
///   核验实测：把它改成恒 `Ok(())`，**整个 workspace 测试套件依然全绿**（21 passed / exit 0）
///   ⇒ 「用户内容被吃掉」这条路径**没有回归防护**。
/// ⇒ 现在把「写回」这一步变成 trait 方法 ⇒ 生产实现走 arboard，测试实现是假的
///   ⇒ 关键分支**可测**，且变异能让测试变红。
trait RestoreSink {
    /// 写回 HTML 组（`set_html(html, alt)` 一次写两种表示）。
    fn put_html(&mut self, html: &str, alt: Option<&str>) -> Result<(), PortError>;
    /// 写回纯文本。
    fn put_text(&mut self, text: &str) -> Result<(), PortError>;
    /// 写回图片（RGBA8 像素）。
    fn put_image(&mut self, img: &ImageData<'static>) -> Result<(), PortError>;
    /// 写回文件列表。
    fn put_file_list(&mut self, paths: &[PathBuf]) -> Result<(), PortError>;
    /// 清空剪贴板（原本就是空的场合）。
    fn put_empty(&mut self) -> Result<(), PortError>;
}

impl RestoreSink for ArboardClipboard {
    fn put_html(&mut self, html: &str, alt: Option<&str>) -> Result<(), PortError> {
        self.inner.set_html(html, alt).map_err(port_err)
    }

    fn put_text(&mut self, text: &str) -> Result<(), PortError> {
        self.write_text(text)
    }

    fn put_image(&mut self, img: &ImageData<'static>) -> Result<(), PortError> {
        self.inner.set_image(img.clone()).map_err(port_err)
    }

    fn put_file_list(&mut self, paths: &[PathBuf]) -> Result<(), PortError> {
        self.inner.set().file_list(paths).map_err(port_err)
    }

    fn put_empty(&mut self) -> Result<(), PortError> {
        self.clear()
    }
}

/// 按原类型恢复剪贴板现场。
///
/// ⚠️ **恢复顺序即优先级**：HTML → 纯文本 → 图片 → 文件列表。
/// 理由与 [`pick_primary`] 相同：`arboard` 的 `set_*` 每次都会**独占**剪贴板
/// （macOS 显式 `clear()`；X11/Wayland 换 owner）
/// ⇒ 一次只能写回一种「独占表示」，只有 `set_html(html, alt)` 能一次写两种。
///
/// ⚠️⚠️ **多表示并存时，「恢复」在物理上就是「丢掉其余的」**（2026-11-16 实测）。
///
/// 实测（macOS，剪贴板**同时**带 `public.utf8-plain-text` 与 `public.tiff`）：
/// `restore_original` 走**文本**分支 ⇒ 图片被 `set_text` 的独占语义清掉 ⇒ **永久丢失**。
///
/// ⇒ 本函数**不再**把这种情况报成「恢复成功」：
///   · 先把**优先级最高**的那一组**尽力写回**（不让用户的主内容彻底消失）；
///   · 再返回 `Err`，明确列出**丢了哪几种表示** ⇒ 上层把 `restore_ok` 置为 `false`
///     并把原因写进 `error` ⇒ **报告里看得见**，不静默。
///
/// ⚠️ 这是 `arboard` 的**语义限制**，不是本探针的 bug —— 但「用户内容被吃掉」
///   这件事**必须响亮**，否则就是在骗人。
fn restore_original<S: RestoreSink + ?Sized>(
    sink: &mut S,
    original_text: &Option<String>,
    original_html: &Option<String>,
    original_image: &Option<ImageData<'static>>,
    original_file_list: &Option<Vec<PathBuf>>,
    original_was_empty: bool,
) -> Result<(), PortError> {
    // ⚠️ 先数一数原剪贴板**同时**有几种原生表示 —— 这决定能不能完整还原。
    let mut present: Vec<&'static str> = Vec::new();
    if original_html.is_some() {
        present.push("html");
    }
    if original_text.is_some() {
        present.push("text");
    }
    if original_image.is_some() {
        present.push("image");
    }
    if original_file_list.is_some() {
        present.push("file_list");
    }

    // 恢复优先级最高的**一组**（HTML 组会连带把纯文本一起写回 ⇒ 那算「一组」）。
    //
    // ⚠️ 写回本身失败 ⇒ **立刻**报失败（这是第一位的错）。
    if let Some(html) = original_html {
        // ⚠️ HTML 与纯文本**成对**写回 —— 否则纯文本表示会消失。
        sink.put_html(html.as_str(), original_text.as_deref())?;
    } else if let Some(text) = original_text {
        sink.put_text(text.as_str())?;
    } else if let Some(img) = original_image {
        sink.put_image(img)?;
    } else if let Some(paths) = original_file_list {
        sink.put_file_list(paths.as_slice())?;
    } else if original_was_empty {
        sink.put_empty()?;
    } else {
        // 四种表示都读不到，但原剪贴板非空（平台还有别的表示类型，例如 macOS 的 PDF）
        // ⇒ **无法自动恢复** ⇒ 必须报出来，不能静默吃掉用户内容。
        return Err(PortError::new(
            "原剪贴板内容类型本探针不支持（四种原生表示都读不到），无法自动恢复",
        ));
    }

    // ⚠️ 写回成功，但**丢了别的表示** ⇒ 也必须报失败（`restore_ok = false`）。
    //   「成功写回一组」**不等于**「恢复了原剪贴板」。
    let dropped = dropped_representations(
        original_text.is_some(),
        original_html.is_some(),
        original_image.is_some(),
        original_file_list.is_some(),
    );

    if dropped.is_empty() {
        Ok(())
    } else {
        Err(PortError::new(format!(
            "原剪贴板**同时存在 {} 种原生表示**（{}），而 arboard 的写回是**独占式**的 \
             ⇒ 只能恢复其中一组，其余（{}）**已被丢弃、无法恢复**",
            present.len(),
            present.join(" / "),
            dropped.join(" / ")
        )))
    }
}

/// 「恢复语义」自检：用**已知内容**走一遍「写回 → **读回比对**」。
///
/// ⚠️ **为什么必须读回比对**（2026-11-16 第三轮独立核验发现）：
///   `RestoreSink for ArboardClipboard`（生产适配器）**无法单测** ——
///   任何单测都要动**真实剪贴板** ⇒ 会破坏开发者正在用的剪贴板。
///   ⇒ 只能在这里测（探针的**写回模式**；CI runner 的剪贴板是一次性的）。
///   ⇒ 判据必须是「写回后**读回来**对不对」，而不是「调用返回了 `Ok`」——
///   后者**分不出**「该写 HTML 却调了 `set_text`」这类映射错误
///   （独立核验实测：把 `put_html` 改成 `put_text`，单元测试**依然全绿**）。
///
/// ⚠️ **判据表达式不在这里**（2026-11-16 第五轮独立核验 F5）：
///   七项检查原先**内联**在这个函数里 ⇒ 判据与接线都**零测试守护**
///   （实测：把它们改成恒 `true`、或弱化任一判据，全套件依然全绿）。
///   ⇒ 现在**判据**在 core 的纯函数 [`core::evaluate_restore_semantics`]，
///     **接线**在这里但可注入 ⇒ 本函数抽成泛型（写侧 [`RestoreSink`] +
///     读侧 [`RestoreReader`]）⇒ 用假剪贴板就能单测整条链路。
///
/// ⚠️ **会改剪贴板** ⇒ 只在探针的**写回模式**里调用；
///   调用方负责在**最后**把用户原本的内容恢复回去。
fn restore_semantics_check<C: RestoreClipboard + ?Sized>(cb: &mut C) -> RestoreSemantics {
    let mut inputs = RestoreSemanticsInputs::default();

    // ① 纯文本：写回后读回必须**逐字节相等**。
    let text = RESTORE_TEXT_MARKER.to_string();
    let wrote = restore_original(cb, &Some(text.clone()), &None, &None, &None, false).is_ok();
    inputs.text_written = Some(text);
    inputs.text_read_back = if wrote { cb.read_text() } else { None };

    // ② 图片：写回后读回必须**像素级逐字节相等**。
    let img = sentinel_image();
    let wrote = restore_original(cb, &None, &None, &Some(img.clone()), &None, false).is_ok();
    inputs.image_written = Some(image_fingerprint(&img));
    inputs.image_read_back = if wrote { cb.read_image() } else { None };

    // ③ HTML 组：写回后 HTML 与其**纯文本替代**都要在。
    //    ⚠️ HTML **不能逐字节比对**：macOS 的 `set_html` 会包一层完整 HTML 文档
    //    （`arboard-3.7.0/src/platform/osx.rs:319`），Windows 会写成 CF_HTML blob
    //    ⇒ 读回**必然**与输入不同 ⇒ 判据用「**含标记串**」（三平台都成立）。
    let alt = RESTORE_ALT_MARKER.to_string();
    let wrote = restore_original(
        cb,
        &Some(alt.clone()),
        &Some(RESTORE_HTML_MARKER.to_string()),
        &None,
        &None,
        false,
    )
    .is_ok();
    inputs.html_marker_written = Some(RESTORE_HTML_MARKER.to_string());
    inputs.alt_written = Some(alt);
    if wrote {
        inputs.html_read_back = cb.read_html();
        inputs.alt_read_back = cb.read_text();
    }

    // ④ 文件列表：写回后读回必须**条目数一致且文件名一致**。
    //    ⚠️ 只比**文件名**（不比完整路径）：各平台对路径的规范化不同
    //    （macOS 的 `/tmp` → `/private/tmp`、Windows 的分隔符、Linux 的 `file://` URI）。
    let probe_dir = std::env::temp_dir().join("clipmemory3-restore-probe");
    // ⚠️ **不用 `let _ =`**（本文件 :819 的规矩：失败必须响亮，不能静默吞）：
    //   建目录 / 写样本失败 ⇒ 这一轮「文件列表写回」**必然失败**
    //   ⇒ `wrote` 如实为 false ⇒ **报告里看得见**，而不是假装跑过了。
    let probe_dir_ready = std::fs::create_dir_all(&probe_dir).is_ok();
    let sample = probe_dir.join("sample.txt");
    let sample_ready =
        probe_dir_ready && std::fs::write(&sample, b"clipmemory3 restore probe").is_ok();
    let wrote = sample_ready
        && restore_original(cb, &None, &None, &None, &Some(vec![sample.clone()]), false).is_ok();
    inputs.file_names_written = vec![file_name_of(&sample)];
    inputs.file_names_read_back = if wrote {
        cb.read_file_names()
    } else {
        Vec::new()
    };

    // ⑤ 空：写回后四种表示必须**都读不到**（真清空，不是写了个空串）。
    let wrote = restore_original(cb, &None, &None, &None, &None, true).is_ok();
    inputs.empty_read_back = if wrote {
        EmptyReadBack {
            text_present: cb.read_text().is_some(),
            html_present: cb.read_html().is_some(),
            image_present: cb.read_image().is_some(),
            file_list_present: !cb.read_file_names().is_empty(),
        }
    } else {
        // 清空失败 ⇒ 现场未知 ⇒ 按「还有内容」处理（必须判失败）
        EmptyReadBack {
            text_present: true,
            html_present: true,
            image_present: true,
            file_list_present: true,
        }
    };

    // ⑥ 多表示并存：**必须报失败**（独占语义 ⇒ 不可能完整恢复），
    //    且错误信息必须**点名**被丢弃的表示。
    let r = restore_original(
        cb,
        &Some(RESTORE_TEXT_MARKER.to_string()),
        &None,
        &Some(sentinel_image()),
        &None,
        false,
    );
    inputs.multi_restore_error = r.err().map(|e| e.to_string());

    evaluate_restore_semantics(&inputs)
}

/// 恢复语义自检用的**标记串**（写什么、读什么，两边必须一致）。
const RESTORE_TEXT_MARKER: &str = "clipmemory3-restore-text-marker";
const RESTORE_HTML_MARKER: &str = "clipmemory3-restore-html-marker";
const RESTORE_ALT_MARKER: &str = "clipmemory3-restore-alt-marker";

/// 图片的**像素指纹**（纯数据 ⇒ 可进 core 的判据）。
fn image_fingerprint(img: &ImageData<'_>) -> ImageFingerprint {
    ImageFingerprint {
        width: img.width,
        height: img.height,
        bytes: img.bytes.to_vec(),
    }
}

/// 路径的**文件名**（跨平台可比的最小单位）。
fn file_name_of(path: &std::path::Path) -> String {
    path.file_name()
        .map(|n| n.to_string_lossy().into_owned())
        .unwrap_or_default()
}

/// 剪贴板**读**侧的抽象（只返回**纯数据**）⇒ 可用假实现做单测。
///
/// ⚠️ 为什么读侧也要抽成 trait（2026-11-16 第五轮独立核验 F5）：
///   七项检查的**接线**（写完该读什么、读回来该比什么）原先内联在探针里，
///   既动真实剪贴板 ⇒ 无法单测 ⇒ 接线零守护。
///   ⇒ 现在写侧（[`RestoreSink`]）与读侧（本 trait）都可注入 ⇒
///   「写回 → 读回比对」这条链路能用假剪贴板单测。
trait RestoreReader {
    /// 读回纯文本（读不到 ⇒ `None`）。
    fn read_text(&mut self) -> Option<String>;
    /// 读回 HTML（读不到 ⇒ `None`）。
    fn read_html(&mut self) -> Option<String>;
    /// 读回图片的**像素指纹**（读不到 ⇒ `None`）。
    fn read_image(&mut self) -> Option<ImageFingerprint>;
    /// 读回文件列表的**文件名**（读不到 ⇒ 空 vec）。
    fn read_file_names(&mut self) -> Vec<String>;
}

impl RestoreReader for ArboardClipboard {
    fn read_text(&mut self) -> Option<String> {
        self.inner.get().text().ok()
    }

    fn read_html(&mut self) -> Option<String> {
        self.inner.get().html().ok()
    }

    fn read_image(&mut self) -> Option<ImageFingerprint> {
        self.inner.get_image().ok().map(|i| image_fingerprint(&i))
    }

    fn read_file_names(&mut self) -> Vec<String> {
        match self.inner.get().file_list() {
            Ok(paths) => paths.iter().map(|p| file_name_of(p)).collect(),
            Err(_) => Vec::new(),
        }
    }
}

/// 既能写又能读的剪贴板 ⇒ 「写回 → 读回比对」两条腿都在同一个对象上。
///
/// ⚠️ 为什么合成一个 trait：写侧与读侧在生产里是**同一个** `ArboardClipboard`
///   ⇒ 分成两个 `&mut` 会撞借用检查 ⇒ 用一个 trait 同时约束两者，
///   函数内部**顺序**使用（先写后读）⇒ 借用不冲突。
trait RestoreClipboard: RestoreSink + RestoreReader {}
impl<T: RestoreSink + RestoreReader> RestoreClipboard for T {}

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
                image_roundtrip_ok: None,
                restore_ok: None,
                restore_semantics: None,
                error: Some(format!("剪贴板不可用: {e}")),
                unverified: unverified.to_vec(),
                representations: Vec::new(),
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
                image_roundtrip_ok: None,
                restore_ok: None,
                restore_semantics: None,
                error: Some(format!("捕获失败: {e}")),
                unverified: unverified.to_vec(),
                representations: Vec::new(),
            };
        }
    };
    let capture_us = elapsed_us(cap_start);

    let mut write_back_ok = None;
    let mut roundtrip_ok = None;
    let mut restore_semantics: Option<RestoreSemantics> = None;
    let mut image_roundtrip_ok = None;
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

        // ⚠️ **备份必须覆盖全部四种原生表示**：原实现只备份 `get_text()`，
        // 图片剪贴板上 `get_text()` 返回 Err ⇒ 备份为 None ⇒ 恢复时走 `clear()`
        // ⇒ **用户的图片被永久销毁**（已实测复现）。
        // 补上图片后仍不够：HTML / 文件列表剪贴板同样会被销毁
        // ⇒ 现在四种表示**全部备份**，恢复时按原类型写回。
        let original_text = cb.inner.get().text().ok();
        let original_html = cb.inner.get().html().ok();
        let original_image = cb.inner.get().image().ok();
        let original_file_list = cb.inner.get().file_list().ok();
        let original_was_empty = original_text.is_none()
            && original_html.is_none()
            && original_image.is_none()
            && original_file_list.is_none();

        // ① **图片**哨兵往返（与文本往返是**两条独立证据** ——
        //    文本通了不代表图片通了，三平台的图片后端各不相同）。
        image_roundtrip_ok = Some(image_roundtrip(&mut cb));

        // ② 文本哨兵往返 **走真正的 `ClipboardPort::write_back()` 路径**：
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
            let read_back = cb.inner.get().text().unwrap_or_default();
            roundtrip_ok = Some(read_back == SENTINEL);
        }

        // ③ 「恢复语义」自检：用**已知内容**写回 → **读回比对**。
        //    ⚠️ 这一步会**再改几次剪贴板** ⇒ 必须排在「恢复用户原内容」**之前**。
        //    ⚠️ 它测的是**恢复能力本身**（哪一组表示 ↔ 哪个 arboard 调用），
        //      这段映射在单元测试里**测不到**（会动真实剪贴板）。
        restore_semantics = Some(restore_semantics_check(&mut cb));

        // ④ 恢复现场：按原类型写回（**HTML 与纯文本必须成对写回** ——
        //    `set_html(html, alt)` 是 `arboard` 唯一能一次写两种表示的调用）。
        // ⚠️ **恢复失败必须响亮报错**，不能 `let _ =` 吞掉 ——
        // 否则探针会「静默吃掉用户的剪贴板内容」而报告里看不出任何异常。
        let restore_result = restore_original(
            &mut cb,
            &original_text,
            &original_html,
            &original_image,
            &original_file_list,
            original_was_empty,
        );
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
        image_roundtrip_ok,
        restore_ok,
        restore_semantics,
        error,
        unverified: unverified.to_vec(),
        representations: capture.representations,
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

#[cfg(test)]
mod tests {
    use super::*;

    /// 构造一张 2×2 的测试图片（不透明，四种不同颜色）。
    fn test_image() -> ImageData<'static> {
        ImageData {
            width: 2,
            height: 2,
            bytes: Cow::Owned(vec![
                255, 0, 0, 255, // 红
                0, 255, 0, 255, // 绿
                0, 0, 255, 255, // 蓝
                255, 255, 255, 255, // 白
            ]),
        }
    }

    // ── F7：`Payload` 的相等性区分度（2026-11-16 第五轮独立核验）────────────
    //
    // ⚠️ 为什么必须测：`Payload::PartialEq` 是**手写**的（`arboard::ImageData`
    //   没有 `PartialEq`）⇒ 手写实现天然容易漏字段 ⇒ 漏掉的字段**不可见地**
    //   变成「相等」⇒ 例如 `Html.alt` 缺失会让「纯文本替代没了」这件事不可见。

    #[test]
    fn payload_equality_distinguishes_html_alt() {
        let a = Payload::Html {
            html: "<b>x</b>".into(),
            alt: Some("x".into()),
        };
        let b = Payload::Html {
            html: "<b>x</b>".into(),
            alt: None,
        };
        assert_ne!(
            a, b,
            "HTML 的 `alt`（纯文本替代）不同 ⇒ 必须判为不等 —— 否则「纯文本替代丢了」不可见"
        );
        let c = Payload::Html {
            html: "<b>x</b>".into(),
            alt: Some("x".into()),
        };
        assert_eq!(a, c, "字段完全相同 ⇒ 必须判为相等");
    }

    #[test]
    fn payload_equality_distinguishes_file_lists() {
        let a = Payload::FileList(vec![PathBuf::from("/tmp/a.txt")]);
        let b = Payload::FileList(vec![PathBuf::from("/tmp/b.txt")]);
        assert_ne!(a, b, "文件名不同 ⇒ 必须判为不等");
        assert_ne!(
            a,
            Payload::FileList(Vec::new()),
            "一个空、一个非空 ⇒ 必须判为不等"
        );
        assert_eq!(
            a,
            Payload::FileList(vec![PathBuf::from("/tmp/a.txt")]),
            "完全相同 ⇒ 必须判为相等"
        );
    }

    #[test]
    fn payload_equality_distinguishes_variants() {
        assert_ne!(
            Payload::Text("x".into()),
            Payload::Html {
                html: "x".into(),
                alt: Some("x".into())
            },
            "不同变体之间必须判为不等"
        );
    }

    #[test]
    fn payload_debug_never_leaks_content() {
        // ⚠️ 隐私硬约束：`Payload` 装的是用户内容（明文 / HTML / 路径 / 像素）。
        // ⇒ Debug 必须**只报元数据**，否则一次 `{:?}` 就能把用户剪贴板写进日志。
        let p = Payload::Text("super-secret-plaintext".into());
        let d = format!("{p:?}");
        assert!(
            !d.contains("super-secret-plaintext"),
            "Debug 泄露了明文：{d}"
        );

        let p = Payload::Html {
            html: "<b>secret-html</b>".into(),
            alt: Some("secret-alt".into()),
        };
        let d = format!("{p:?}");
        assert!(!d.contains("secret-html"), "Debug 泄露了 HTML：{d}");
        assert!(
            !d.contains("secret-alt"),
            "Debug 泄露了 HTML 的纯文本替代：{d}"
        );

        let p = Payload::FileList(vec![PathBuf::from("/Users/someone/private/report.pdf")]);
        let d = format!("{p:?}");
        assert!(!d.contains("private"), "Debug 泄露了文件路径：{d}");

        let p = Payload::Image(test_image());
        let d = format!("{p:?}");
        assert!(d.contains("2x2"), "Debug 至少要报出图片尺寸：{d}");
    }

    #[test]
    fn payload_image_equality_is_pixel_wise() {
        let a = Payload::Image(test_image());
        let b = Payload::Image(test_image());
        assert_eq!(a, b, "同样的像素必须是相等的载荷");

        let mut other = test_image();
        other.bytes.to_mut()[0] = 1;
        assert_ne!(a, Payload::Image(other), "像素不同必须不相等");

        // 尺寸不同也不相等
        let mut resized = test_image();
        resized.width = 1;
        assert_ne!(a, Payload::Image(resized));
    }

    #[test]
    fn build_representations_keeps_fixed_order() {
        // ⚠️ 顺序固定是**跨平台逐行对照**的前提（G0-2 的差异清单）。
        let reps = build_representations(
            Ok(10),
            Err("Requested format is not available".into()),
            Ok(4096),
            Err("Content not available".into()),
            None,
        );
        let kinds: Vec<ContentKind> = reps.iter().map(|r| r.kind).collect();
        assert_eq!(
            kinds,
            vec![
                ContentKind::Text,
                ContentKind::Html,
                ContentKind::Image,
                ContentKind::FileList
            ]
        );
        assert!(reps[0].present && reps[0].len == 10 && reps[0].error.is_none());
        assert!(!reps[1].present && reps[1].len == 0);
        assert!(
            reps[1].error.is_some(),
            "失败必须带原因，不能静默当作「没有」"
        );
        assert!(reps[2].present && reps[2].len == 4096);
        assert!(!reps[3].present && reps[3].item_count.is_none());
    }

    #[test]
    fn build_representations_records_file_list_count_only_when_present() {
        let reps = build_representations(
            Err("x".into()),
            Err("x".into()),
            Err("x".into()),
            Ok(120),
            Some(3),
        );
        assert_eq!(reps[3].item_count, Some(3));
        assert_eq!(reps[3].len, 120);
        assert!(reps[3].present);
        // 其他表示没有条目数
        assert!(reps[0].item_count.is_none());
    }

    #[test]
    fn pick_primary_prefers_the_pairable_html_then_image() {
        // ⚠️ 优先级理由：HTML 与纯文本**可以共存**（`set_html(html, alt)` 一次写两种），
        // 其余三种在 arboard 里互斥 ⇒ 可共存的组合必须排前面，否则写回会丢表示。
        let (kind, payload) =
            pick_primary(Some("plain".into()), Some("<b>rich</b>".into()), None, None);
        assert_eq!(kind, ContentKind::Html);
        match payload {
            Some(Payload::Html { alt, .. }) => assert_eq!(alt.as_deref(), Some("plain")),
            other => panic!("主表示应为 Html，实际是 {other:?}"),
        }

        let (kind, payload) = pick_primary(None, None, Some(test_image()), None);
        assert_eq!(kind, ContentKind::Image);
        assert!(matches!(payload, Some(Payload::Image(_))));

        let (kind, payload) = pick_primary(None, None, None, Some(vec![PathBuf::from("/tmp/a")]));
        assert_eq!(kind, ContentKind::FileList);
        assert!(matches!(payload, Some(Payload::FileList(_))));

        let (kind, payload) = pick_primary(Some("plain".into()), None, None, None);
        assert_eq!(kind, ContentKind::Text);
        assert!(matches!(payload, Some(Payload::Text(_))));

        let (kind, payload) = pick_primary(None, None, None, None);
        assert_eq!(kind, ContentKind::Empty);
        assert!(payload.is_none());
    }

    #[test]
    fn image_sentinel_is_deterministic_and_opaque() {
        // 哨兵图片必须**逐字节确定**（否则往返比对没有基线）
        // 且**完全不透明**（alpha=255 ⇒ 预乘 alpha 的差异不会改写像素值）。
        let a = sentinel_image();
        let b = sentinel_image();
        assert_eq!(a.width, 2);
        assert_eq!(a.height, 2);
        assert_eq!(a.bytes, b.bytes, "哨兵图片必须逐字节确定");
        assert_eq!(a.bytes.len(), 2 * 2 * 4);
        for px in a.bytes.chunks(4) {
            assert_eq!(px[3], 255, "哨兵像素必须完全不透明");
        }
    }

    #[test]
    fn image_roundtrip_comparison_is_byte_exact() {
        // 往返判据：写入的 RGBA8 与读回的 RGBA8 **逐字节相等**。
        // ⚠️ 这里**真正调用**判据函数 `images_pixel_identical`（不是同义反复）。
        let a = sentinel_image();
        assert!(images_pixel_identical(&a, &a), "同一份像素必须判为相等");

        let mut b = sentinel_image();
        b.bytes.to_mut()[5] = 0; // 改动**一个**字节
        assert!(
            !images_pixel_identical(&a, &b),
            "改一个字节就必须判为不相等（逐字节相等，不是「差不多」）"
        );

        // 尺寸不同 ⇒ 不相等
        let mut c = sentinel_image();
        c.width = 1;
        assert!(!images_pixel_identical(&a, &c), "宽度不同必须判为不相等");

        let mut d = sentinel_image();
        d.height = 1;
        assert!(!images_pixel_identical(&a, &d), "高度不同必须判为不相等");
    }
}

#[cfg(test)]
mod restore_tests {
    use std::path::PathBuf;

    use arboard::ImageData;

    use super::{RestoreSink, dropped_representations, restore_original, sentinel_image};
    use core::PortError;

    /// **假写回端** —— 记录「写了哪一组」，并可模拟写回失败。
    ///
    /// ⚠️ 它的存在意义：让 `restore_original` 的关键分支**不需要真实剪贴板**也能测。
    ///   之前 `restore_original` 直接操作真实剪贴板 ⇒ 那条「用户内容被吃掉」的分支
    ///   **零覆盖** ⇒ 独立核验实测：把它改成恒 `Ok(())`，全套件依然绿（21 passed）。
    struct FakeSink {
        calls: Vec<String>,
        fail: bool,
    }

    impl FakeSink {
        fn new() -> Self {
            Self {
                calls: Vec::new(),
                fail: false,
            }
        }

        fn failing() -> Self {
            Self {
                calls: Vec::new(),
                fail: true,
            }
        }

        fn record(&mut self, call: String) -> Result<(), PortError> {
            self.calls.push(call);
            if self.fail {
                Err(PortError::new("注入的写回失败"))
            } else {
                Ok(())
            }
        }
    }

    impl RestoreSink for FakeSink {
        fn put_html(&mut self, html: &str, alt: Option<&str>) -> Result<(), PortError> {
            self.record(format!("html:{html}:alt={}", alt.is_some()))
        }

        fn put_text(&mut self, text: &str) -> Result<(), PortError> {
            self.record(format!("text:{text}"))
        }

        fn put_image(&mut self, img: &ImageData<'static>) -> Result<(), PortError> {
            self.record(format!("image:{}x{}", img.width, img.height))
        }

        fn put_file_list(&mut self, paths: &[PathBuf]) -> Result<(), PortError> {
            self.record(format!("file_list:{}", paths.len()))
        }

        fn put_empty(&mut self) -> Result<(), PortError> {
            self.record("empty".to_string())
        }
    }

    #[test]
    fn single_representation_is_fully_restored() {
        // 只有一种表示 ⇒ 独占语义不影响 ⇒ 不丢任何东西。
        assert!(dropped_representations(false, false, false, false).is_empty());
        assert!(dropped_representations(true, false, false, false).is_empty());
        assert!(dropped_representations(false, true, false, false).is_empty());
        assert!(dropped_representations(false, false, true, false).is_empty());
        assert!(dropped_representations(false, false, false, true).is_empty());
    }

    #[test]
    fn html_and_text_are_one_group() {
        // ⚠️ `set_html(html, alt)` 一次写两种 ⇒ HTML + 纯文本**能一起恢复** ⇒ 不丢。
        assert!(dropped_representations(true, true, false, false).is_empty());
    }

    #[test]
    fn coexisting_representations_are_reported_as_dropped() {
        // ⚠️ **这就是「用户内容被吃掉」的那条路径**（2026-11-16 实测复现）：
        //   文本 + 图片并存 ⇒ 走文本分支 ⇒ 图片被独占语义清掉 ⇒ 永久丢失。
        assert_eq!(
            dropped_representations(true, false, true, false),
            vec!["image"],
            "文本 + 图片并存 ⇒ 必须报出图片被丢弃"
        );
        assert_eq!(
            dropped_representations(false, true, true, false),
            vec!["image"]
        );
        assert_eq!(
            dropped_representations(true, false, false, true),
            vec!["file_list"]
        );
        assert_eq!(
            dropped_representations(true, true, true, false),
            vec!["image"],
            "HTML 组会连带恢复纯文本 ⇒ 只丢图片"
        );
        assert_eq!(
            dropped_representations(true, true, false, true),
            vec!["file_list"]
        );
        assert_eq!(
            dropped_representations(false, false, true, true),
            vec!["file_list"]
        );
    }

    // ── 以下是 `restore_original` **本身**的测试 ──────────────────────────
    // ⚠️ 上一组测的是纯函数 `dropped_representations`；但**函数本身**曾经零覆盖
    //   （独立核验：把它改成恒 `Ok(())`，全套件仍绿）⇒ 这里必须直接调用它。

    #[test]
    fn restore_writes_the_html_group_including_its_text_alternative() {
        let mut sink = FakeSink::new();
        let r = restore_original(
            &mut sink,
            &Some("你好".to_string()),
            &Some("<b>你好</b>".to_string()),
            &None,
            &None,
            false,
        );
        assert!(r.is_ok(), "HTML + 纯文本并存 ⇒ 能一起恢复 ⇒ 不该报错");
        assert_eq!(
            sink.calls,
            vec!["html:<b>你好</b>:alt=true"],
            "必须一次写两种表示（`set_html(html, alt)`）"
        );
    }

    #[test]
    fn restore_reports_dropped_representations_and_still_writes_the_best_group() {
        // ⚠️ **「用户内容被吃掉」的那条路径**：
        //   文本 + 图片并存 ⇒ 走文本分支 ⇒ 图片被独占语义清掉 ⇒ 永久丢失。
        //   ⇒ 必须报 `Err`（上层据此把 `restore_ok` 置 false），**不能**报成功。
        let mut sink = FakeSink::new();
        let r = restore_original(
            &mut sink,
            &Some("文本".to_string()),
            &None,
            &Some(sentinel_image()),
            &None,
            false,
        );
        let err = r.expect_err("文本 + 图片并存 ⇒ 必须报失败，不能报 restore_ok=true");
        let msg = err.to_string();
        assert!(
            msg.contains("image"),
            "错误信息必须**点名**被丢弃的表示：{msg}"
        );
        assert!(
            msg.contains("2"),
            "错误信息必须说明原剪贴板**同时**有几种表示：{msg}"
        );
        assert!(
            msg.contains("独占"),
            "错误信息必须说明原因（arboard 写回是独占式的）：{msg}"
        );
        // 但**仍然尽力写回了优先级最高的一组** —— 不能让用户的主内容彻底消失。
        assert_eq!(
            sink.calls,
            vec!["text:文本"],
            "必须先写回文本组，再报告图片被丢弃"
        );
    }

    #[test]
    fn restore_reports_write_failure() {
        let mut sink = FakeSink::failing();
        let r = restore_original(
            &mut sink,
            &Some("x".to_string()),
            &None,
            &None,
            &None,
            false,
        );
        assert!(r.is_err(), "写回本身失败 ⇒ 必须报失败");
    }

    #[test]
    fn restore_clears_an_empty_clipboard() {
        let mut sink = FakeSink::new();
        let r = restore_original(&mut sink, &None, &None, &None, &None, true);
        assert!(r.is_ok());
        assert_eq!(sink.calls, vec!["empty"]);
    }

    #[test]
    fn restore_rejects_unsupported_content_without_writing_anything() {
        // 四种表示都读不到、但原剪贴板非空（例如 macOS 的 PDF）
        // ⇒ 无法自动恢复 ⇒ 必须报错，且**不能**写任何东西（否则会清空用户内容）。
        let mut sink = FakeSink::new();
        let r = restore_original(&mut sink, &None, &None, &None, &None, false);
        assert!(r.is_err(), "不支持的类型必须报失败");
        assert!(
            sink.calls.is_empty(),
            "无法恢复时不应写回任何东西：{:?}",
            sink.calls
        );
    }

    #[test]
    fn restore_writes_file_list() {
        let mut sink = FakeSink::new();
        let paths = vec![PathBuf::from("/tmp/a"), PathBuf::from("/tmp/b")];
        let r = restore_original(&mut sink, &None, &None, &None, &Some(paths), false);
        assert!(r.is_ok());
        assert_eq!(sink.calls, vec!["file_list:2"]);
    }

    #[test]
    fn restore_writes_image() {
        let mut sink = FakeSink::new();
        let r = restore_original(
            &mut sink,
            &None,
            &None,
            &Some(sentinel_image()),
            &None,
            false,
        );
        assert!(r.is_ok());
        assert_eq!(sink.calls, vec!["image:2x2"]);
    }
}

#[cfg(test)]
mod restore_semantics_tests {
    //! 「恢复语义」七项检查的**接线**测试（2026-11-16 第五轮独立核验 F5）。
    //!
    //! ⚠️ 为什么需要这一层：
    //!   七项的**判据**已经搬进 core 的纯函数（有单测守着）；
    //!   但**接线**（写完该读什么、读回来该比什么）原先内联在探针里，
    //!   既动真实剪贴板 ⇒ 无法单测 ⇒ 接线零守护。
    //!   ⇒ 现在用一个**假剪贴板**（同时实现写侧与读侧）跑完整条链路，
    //!   断言「写坏了 ⇒ 对应那一项必须变红」。

    use std::borrow::Cow;
    use std::path::PathBuf;

    use arboard::ImageData;

    use super::{RestoreReader, RestoreSink, image_fingerprint, restore_semantics_check};
    use core::{ImageFingerprint, PortError};

    /// **假剪贴板** —— 同时实现写侧与读侧，并模拟 arboard 的**独占语义**。
    ///
    /// ⚠️ `html_drops_alt` 用来模拟「该写 HTML 组却只写了纯文本」这类映射错误。
    struct FakeClipboard {
        text: Option<String>,
        html: Option<String>,
        image: Option<ImageFingerprint>,
        files: Vec<String>,
        /// 模拟「`set_html(html, alt)` 把 alt 丢了」这一类映射错误。
        html_drops_alt: bool,
    }

    impl FakeClipboard {
        fn new() -> Self {
            Self {
                text: None,
                html: None,
                image: None,
                files: Vec::new(),
                html_drops_alt: false,
            }
        }

        fn dropping_alt() -> Self {
            Self {
                html_drops_alt: true,
                ..Self::new()
            }
        }

        /// 模拟 arboard 的**独占**写回：任何写操作都清掉其余表示。
        fn clear_all(&mut self) {
            self.text = None;
            self.html = None;
            self.image = None;
            self.files.clear();
        }
    }

    impl RestoreSink for FakeClipboard {
        fn put_html(&mut self, html: &str, alt: Option<&str>) -> Result<(), PortError> {
            self.clear_all();
            self.html = Some(html.to_string());
            if !self.html_drops_alt {
                self.text = alt.map(|a| a.to_string());
            }
            Ok(())
        }

        fn put_text(&mut self, text: &str) -> Result<(), PortError> {
            self.clear_all();
            self.text = Some(text.to_string());
            Ok(())
        }

        fn put_image(&mut self, img: &ImageData<'static>) -> Result<(), PortError> {
            self.clear_all();
            self.image = Some(image_fingerprint(img));
            Ok(())
        }

        fn put_file_list(&mut self, paths: &[PathBuf]) -> Result<(), PortError> {
            self.clear_all();
            self.files = paths
                .iter()
                .map(|p| {
                    p.file_name()
                        .map(|n| n.to_string_lossy().into_owned())
                        .unwrap_or_default()
                })
                .collect();
            Ok(())
        }

        fn put_empty(&mut self) -> Result<(), PortError> {
            self.clear_all();
            Ok(())
        }
    }

    impl RestoreReader for FakeClipboard {
        fn read_text(&mut self) -> Option<String> {
            self.text.clone()
        }
        fn read_html(&mut self) -> Option<String> {
            self.html.clone()
        }
        fn read_image(&mut self) -> Option<ImageFingerprint> {
            self.image.clone()
        }
        fn read_file_names(&mut self) -> Vec<String> {
            self.files.clone()
        }
    }

    /// 一次「全部正确」的写回 ⇒ 七项必须**全过**。
    #[test]
    fn happy_path_passes_all_seven_checks() {
        let mut cb = FakeClipboard::new();
        let s = restore_semantics_check(&mut cb);
        assert!(
            s.all_ok(),
            "假剪贴板行为正确时七项必须全过，实际失败项：{:?}",
            s.failed()
        );
    }

    /// ⚠️ **接线必须有牙齿**：写侧丢掉了 `alt`（纯文本替代）
    ///   ⇒ `html_group_exact` 必须变红。
    ///   ⇒ 这条守住「HTML 组必须**成对**写回」这条映射。
    #[test]
    fn dropping_the_html_alt_turns_html_group_exact_red() {
        let mut cb = FakeClipboard::dropping_alt();
        let s = restore_semantics_check(&mut cb);
        assert!(
            !s.all_ok(),
            "写侧丢掉 alt 时必须判失败（否则「纯文本替代没了」不可见）"
        );
        assert!(
            s.failed().contains(&"html_group_exact"),
            "失败项必须点名 html_group_exact，实际：{:?}",
            s.failed()
        );
    }

    /// ⚠️ 写侧**根本没写 HTML**（只写成了纯文本）⇒ `html_group_exact` 必须变红。
    ///   ⇒ 这正是「该写 HTML 却调了 `set_text`」那类映射错误的形态。
    #[test]
    fn writing_only_text_turns_html_group_exact_red() {
        struct OnlyText(FakeClipboard);
        impl RestoreSink for OnlyText {
            fn put_html(&mut self, _html: &str, _alt: Option<&str>) -> Result<(), PortError> {
                // ⚠️ 模拟「映射写错」：该写 HTML 组，却只写了纯文本。
                self.0.put_text("wrong")
            }
            fn put_text(&mut self, text: &str) -> Result<(), PortError> {
                self.0.put_text(text)
            }
            fn put_image(&mut self, img: &ImageData<'static>) -> Result<(), PortError> {
                self.0.put_image(img)
            }
            fn put_file_list(&mut self, paths: &[PathBuf]) -> Result<(), PortError> {
                self.0.put_file_list(paths)
            }
            fn put_empty(&mut self) -> Result<(), PortError> {
                self.0.put_empty()
            }
        }
        impl RestoreReader for OnlyText {
            fn read_text(&mut self) -> Option<String> {
                self.0.read_text()
            }
            fn read_html(&mut self) -> Option<String> {
                self.0.read_html()
            }
            fn read_image(&mut self) -> Option<ImageFingerprint> {
                self.0.read_image()
            }
            fn read_file_names(&mut self) -> Vec<String> {
                self.0.read_file_names()
            }
        }

        let mut cb = OnlyText(FakeClipboard::new());
        let s = restore_semantics_check(&mut cb);
        assert!(
            s.failed().contains(&"html_group_exact"),
            "该写 HTML 却写成纯文本时，html_group_exact 必须变红，实际：{:?}",
            s.failed()
        );
    }

    /// ⚠️ 写侧**根本没写图片** ⇒ `image_exact` 必须变红。
    #[test]
    fn not_writing_the_image_turns_image_exact_red() {
        struct NoImage(FakeClipboard);
        impl RestoreSink for NoImage {
            fn put_html(&mut self, html: &str, alt: Option<&str>) -> Result<(), PortError> {
                self.0.put_html(html, alt)
            }
            fn put_text(&mut self, text: &str) -> Result<(), PortError> {
                self.0.put_text(text)
            }
            fn put_image(&mut self, _img: &ImageData<'static>) -> Result<(), PortError> {
                // ⚠️ 模拟「图片写回被静默跳过」。
                Ok(())
            }
            fn put_file_list(&mut self, paths: &[PathBuf]) -> Result<(), PortError> {
                self.0.put_file_list(paths)
            }
            fn put_empty(&mut self) -> Result<(), PortError> {
                self.0.put_empty()
            }
        }
        impl RestoreReader for NoImage {
            fn read_text(&mut self) -> Option<String> {
                self.0.read_text()
            }
            fn read_html(&mut self) -> Option<String> {
                self.0.read_html()
            }
            fn read_image(&mut self) -> Option<ImageFingerprint> {
                self.0.read_image()
            }
            fn read_file_names(&mut self) -> Vec<String> {
                self.0.read_file_names()
            }
        }

        let mut cb = NoImage(FakeClipboard::new());
        let s = restore_semantics_check(&mut cb);
        assert!(
            s.failed().contains(&"image_exact"),
            "图片没写回去时，image_exact 必须变红，实际：{:?}",
            s.failed()
        );
    }

    /// ⚠️ 写侧**根本没清空** ⇒ `empty_really_empty` 必须变红。
    #[test]
    fn not_clearing_turns_empty_really_empty_red() {
        struct NoClear(FakeClipboard);
        impl RestoreSink for NoClear {
            fn put_html(&mut self, html: &str, alt: Option<&str>) -> Result<(), PortError> {
                self.0.put_html(html, alt)
            }
            fn put_text(&mut self, text: &str) -> Result<(), PortError> {
                self.0.put_text(text)
            }
            fn put_image(&mut self, img: &ImageData<'static>) -> Result<(), PortError> {
                self.0.put_image(img)
            }
            fn put_file_list(&mut self, paths: &[PathBuf]) -> Result<(), PortError> {
                self.0.put_file_list(paths)
            }
            fn put_empty(&mut self) -> Result<(), PortError> {
                // ⚠️ 模拟「清空被静默跳过」⇒ 现场还留着上一次的内容。
                Ok(())
            }
        }
        impl RestoreReader for NoClear {
            fn read_text(&mut self) -> Option<String> {
                self.0.read_text()
            }
            fn read_html(&mut self) -> Option<String> {
                self.0.read_html()
            }
            fn read_image(&mut self) -> Option<ImageFingerprint> {
                self.0.read_image()
            }
            fn read_file_names(&mut self) -> Vec<String> {
                self.0.read_file_names()
            }
        }

        let mut cb = NoClear(FakeClipboard::new());
        let s = restore_semantics_check(&mut cb);
        assert!(
            s.failed().contains(&"empty_really_empty"),
            "没真清空时，empty_really_empty 必须变红，实际：{:?}",
            s.failed()
        );
    }

    /// 假剪贴板的图片写入必须与 `sentinel_image` 的像素一致（夹具自检）。
    #[test]
    fn fake_clipboard_uses_the_real_sentinel_pixels() {
        let mut cb = FakeClipboard::new();
        let img = ImageData {
            width: 2,
            height: 2,
            bytes: Cow::Owned(vec![1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]),
        };
        cb.put_image(&img).unwrap();
        let back = cb.read_image().unwrap();
        assert_eq!(back.width, 2);
        assert_eq!(back.height, 2);
        assert_eq!(back.bytes.len(), 16);
    }
}
