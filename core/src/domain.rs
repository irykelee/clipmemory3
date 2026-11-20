//! 条目模型 —— **四种原生表示分列存储**（总纲 §4.2 规则 5）。
//!
//! ⚠️ **为什么必须「分列」而不是「一个 payload」**：
//!   总纲 §4.2 规则 5 明令「剪贴板条目保留原始表示与元数据；跨平台内部模型
//!   **不得把富文本、HTML、图片或文件静默压成纯文本**」。
//!   ⇒ 四种表示各自是**独立字段**，一条条目**可以同时**携带四种
//!   （从网页复制一段富文本 ⇒ 纯文本与 HTML 同时在剪贴板上，
//!   见 `docs/design/stage0-raw-representation-matrix.md` §2）。
//!
//! ⚠️ **本模块的 `Debug` 一律手写**：条目承载的是**用户的剪贴板内容**
//!   ⇒ `#[derive(Debug)]` 一次 `{:?}` 就能把明文写进日志
//!   ⇒ 沿用 `core/src/lib.rs` 里 `ImageFingerprint` / `RestoreSemanticsInputs`
//!   的既有做法（只输出长度 / 计数，见那两处的注释与理由）。
//!
//! ⚠️ **序列化格式自己手写**：`core` 零依赖（机器守卫强制）⇒ 不能引 serde。
//!   格式见 [`encode_entry`] / [`decode_entry`] 的注释。

use std::fmt;

use crate::ImageFingerprint;
use crate::codec::{CodecError, Reader, Writer};

/// 条目 ID。
///
/// ⚠️ 原型级用**整数**（语料 `entries.jsonl` 的 `id` 就是整数）
///   ⇒ 阶段 2 换成 UUID / ULID 时，`EntryId` 是**唯一**需要改的地方。
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct EntryId(pub u64);

impl fmt::Display for EntryId {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.0)
    }
}

/// 四种原生表示 —— **分列**存放，每一种**独立可选**。
///
/// ⚠️ **四种表示互不派生**：HTML 不是纯文本的渲染结果、文件列表不是纯文本的拆词结果
///   ⇒ 任何一种都**不得**从另一种推导出来（那正是「静默压平」）。
#[derive(Clone, Default, PartialEq, Eq)]
pub struct Representations {
    /// 纯文本（UTF-8）。
    pub text: Option<String>,
    /// HTML 富文本。
    pub html: Option<String>,
    /// 图片（RGBA8 像素）。
    ///
    /// ⚠️ 这里**复用** core 已有的 [`ImageFingerprint`] 作为像素容器
    ///   （它持有 RGBA8 像素、且已有只报元数据的 `Debug`）
    ///   ⇒ 不新增「长得一模一样的第二个类型」⇒ 符合「core 是唯一事实源」。
    ///   ⚠️ **命名债**：类型名里的 "Fingerprint" 与「承载完整像素」不符，
    ///   阶段 2 统一改名（本批不动 `core/src/lib.rs` 已有类型的语义）。
    pub image: Option<ImageFingerprint>,
    /// 文件列表（路径集合）。
    pub file_list: Option<Vec<String>>,
}

impl fmt::Debug for Representations {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        // ⚠️ 只输出**元数据**：字节长度 / 条目数 —— 明文一个字都不许出现。
        f.debug_struct("Representations")
            .field("text_len", &self.text.as_ref().map(String::len))
            .field("html_len", &self.html.as_ref().map(String::len))
            .field("image", &self.image)
            .field("file_list_count", &self.file_list.as_ref().map(Vec::len))
            .finish()
    }
}

impl Representations {
    /// 四种表示**各自**是否存在（固定顺序：text / html / image / file_list）。
    pub fn present_kinds(&self) -> Vec<crate::ContentKind> {
        use crate::ContentKind;
        let mut kinds = Vec::new();
        if self.text.is_some() {
            kinds.push(ContentKind::Text);
        }
        if self.html.is_some() {
            kinds.push(ContentKind::Html);
        }
        if self.image.is_some() {
            kinds.push(ContentKind::Image);
        }
        if self.file_list.is_some() {
            kinds.push(ContentKind::FileList);
        }
        kinds
    }
}

/// 一条剪贴板条目（**元数据 + 四种原生表示**）。
#[derive(Clone, PartialEq, Eq)]
pub struct Entry {
    pub id: EntryId,
    /// 创建时间（Unix 毫秒）。
    pub created_at_unix_ms: u64,
    /// 来源应用名（如 `"Safari"`）。
    pub source_app: Option<String>,
    /// 置顶标记。
    pub pinned: bool,
    /// 标签集合（**有序**：排序稳定 ⇒ 往返相等可比较）。
    pub tags: Vec<String>,
    /// 四种原生表示（**分列**）。
    pub representations: Representations,
}

impl fmt::Debug for Entry {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        // ⚠️ 只输出**元数据** —— 条目正文是用户剪贴板内容。
        f.debug_struct("Entry")
            .field("id", &self.id)
            .field("created_at_unix_ms", &self.created_at_unix_ms)
            .field("source_app_len", &self.source_app.as_ref().map(String::len))
            .field("pinned", &self.pinned)
            .field("tags_count", &self.tags.len())
            .field("representations", &self.representations)
            .finish()
    }
}

/// 条目编码的魔数（`CM3E` = ClipMemory 3 Entry）。
const ENTRY_MAGIC: [u8; 4] = *b"CM3E";
/// 条目编码版本。
pub const ENTRY_CODEC_VERSION: u16 = 1;

/// 把一条条目编码成**确定性**的二进制。
///
/// 格式（小端）：
///
/// ```text
/// magic "CM3E" | version u16
/// id u64 | created_at_unix_ms u64 | pinned u8
/// source_app   : opt_str
/// tags         : u64 计数 + 逐个 str
/// text         : opt_str
/// html         : opt_str
/// image        : opt_image  (tag u8; 1 ⇒ width u64 | height u64 | len u64 | 像素字节)
/// file_list    : opt_list   (tag u8; 1 ⇒ u64 计数 + 逐个 str)
/// ```
///
/// ⚠️ **确定性**：字段顺序固定、整数小端 ⇒ 同一份 `Entry` 永远得到同一串字节。
pub fn encode_entry(entry: &Entry) -> Vec<u8> {
    let mut w = Writer::new();
    w.raw(&ENTRY_MAGIC);
    w.u16(ENTRY_CODEC_VERSION);
    w.u64(entry.id.0);
    w.u64(entry.created_at_unix_ms);
    w.u8(u8::from(entry.pinned));
    w.opt_str(entry.source_app.as_deref());

    w.u64(entry.tags.len() as u64);
    for tag in &entry.tags {
        w.str(tag);
    }

    w.opt_str(entry.representations.text.as_deref());
    w.opt_str(entry.representations.html.as_deref());

    match &entry.representations.image {
        None => w.u8(0),
        Some(img) => {
            w.u8(1);
            w.u64(img.width as u64);
            w.u64(img.height as u64);
            w.u64(img.bytes.len() as u64);
            w.raw(&img.bytes);
        }
    }

    match &entry.representations.file_list {
        None => w.u8(0),
        Some(list) => {
            w.u8(1);
            w.u64(list.len() as u64);
            for path in list {
                w.str(path);
            }
        }
    }

    w.finish()
}

/// 解码一条条目（**失败关闭**：任何异常都返回 `Err`，不做「尽力而为」的修补）。
///
/// ⚠️ 结尾**不允许有多余字节** —— 多余即损坏（被篡改 / 被拼接）⇒ 报错。
pub fn decode_entry(bytes: &[u8]) -> Result<Entry, CodecError> {
    let mut r = Reader::new(bytes);

    if r.raw(4)? != ENTRY_MAGIC.as_slice() {
        return Err(CodecError::new("bad entry magic"));
    }
    let version = r.u16()?;
    if version != ENTRY_CODEC_VERSION {
        return Err(CodecError::new(format!(
            "unsupported entry version {version} (expected {ENTRY_CODEC_VERSION})"
        )));
    }

    let id = EntryId(r.u64()?);
    let created_at_unix_ms = r.u64()?;
    let pinned = r.u8()? != 0;

    let source_app = read_opt_str(&mut r)?;

    let tag_count = usize::try_from(r.u64()?).map_err(|_| {
        CodecError::new(format!(
            "tag count overflows usize at byte {}",
            r.position()
        ))
    })?;
    let mut tags = Vec::with_capacity(tag_count.min(1024));
    for _ in 0..tag_count {
        tags.push(r.str()?);
    }

    let text = read_opt_str(&mut r)?;
    let html = read_opt_str(&mut r)?;

    let image = match r.u8()? {
        0 => None,
        1 => {
            let width = usize::try_from(r.u64()?)
                .map_err(|_| CodecError::new("image width overflows usize"))?;
            let height = usize::try_from(r.u64()?)
                .map_err(|_| CodecError::new("image height overflows usize"))?;
            let len = usize::try_from(r.u64()?)
                .map_err(|_| CodecError::new("image byte length overflows usize"))?;
            let bytes = r.raw(len)?.to_vec();
            Some(ImageFingerprint {
                width,
                height,
                bytes,
            })
        }
        other => return Err(CodecError::new(format!("bad image tag {other}"))),
    };

    let file_list = match r.u8()? {
        0 => None,
        1 => {
            let count = usize::try_from(r.u64()?).map_err(|_| {
                CodecError::new(format!(
                    "file count overflows usize at byte {}",
                    r.position()
                ))
            })?;
            let mut list = Vec::with_capacity(count.min(1024));
            for _ in 0..count {
                list.push(r.str()?);
            }
            Some(list)
        }
        other => return Err(CodecError::new(format!("bad file list tag {other}"))),
    };

    if !r.is_empty() {
        return Err(CodecError::new(format!(
            "trailing bytes after entry: {}",
            r.remaining()
        )));
    }

    Ok(Entry {
        id,
        created_at_unix_ms,
        source_app,
        pinned,
        tags,
        representations: Representations {
            text,
            html,
            image,
            file_list,
        },
    })
}

fn read_opt_str(r: &mut Reader<'_>) -> Result<Option<String>, CodecError> {
    match r.u8()? {
        0 => Ok(None),
        1 => Ok(Some(r.str()?)),
        other => Err(CodecError::new(format!("bad optional-string tag {other}"))),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn full_entry() -> Entry {
        Entry {
            id: EntryId(42),
            created_at_unix_ms: 1_700_000_000_000,
            source_app: Some("Safari".into()),
            pinned: true,
            tags: vec!["work".into(), "研究".into()],
            representations: Representations {
                text: Some("纯文本正文".into()),
                html: Some("<p>HTML <b>正文</b></p>".into()),
                image: Some(ImageFingerprint {
                    width: 2,
                    height: 3,
                    bytes: vec![1, 2, 3, 4, 5, 6],
                }),
                file_list: Some(vec![
                    "/Users/example/a.txt".into(),
                    "/Users/example/b.txt".into(),
                ]),
            },
        }
    }

    /// ⚠️ **1.1 的核心判据**：四种表示**各自独立**地往返。
    #[test]
    fn four_representations_round_trip_independently() {
        let original = full_entry();
        let bytes = encode_entry(&original);
        let decoded = decode_entry(&bytes).expect("decode must succeed");

        // 四种表示**分别**相等（而不是「整体相等」蒙混过关）
        assert_eq!(
            decoded.representations.text, original.representations.text,
            "纯文本表示必须往返相等"
        );
        assert_eq!(
            decoded.representations.html, original.representations.html,
            "HTML 表示必须往返相等"
        );
        assert_eq!(
            decoded.representations.image, original.representations.image,
            "图片表示必须往返相等"
        );
        assert_eq!(
            decoded.representations.file_list, original.representations.file_list,
            "文件列表表示必须往返相等"
        );

        // 元数据也要往返相等
        assert_eq!(decoded.id, original.id);
        assert_eq!(decoded.created_at_unix_ms, original.created_at_unix_ms);
        assert_eq!(decoded.source_app, original.source_app);
        assert_eq!(decoded.pinned, original.pinned);
        assert_eq!(decoded.tags, original.tags);
    }

    /// ⚠️ **「互不影响」**：改一种表示，另外三种必须**原样不动**。
    #[test]
    fn representations_do_not_derive_from_each_other() {
        let mut entry = full_entry();

        // 只改纯文本 ⇒ HTML / 图片 / 文件列表必须不变
        entry.representations.text = Some("改过的纯文本".into());
        assert_eq!(
            entry.representations.html.as_deref(),
            Some("<p>HTML <b>正文</b></p>")
        );
        assert!(entry.representations.image.is_some());
        assert_eq!(
            entry.representations.file_list.as_ref().map(Vec::len),
            Some(2)
        );

        // 只改 HTML ⇒ 纯文本必须不变（**不得**把 HTML 压成纯文本）
        let mut entry2 = full_entry();
        entry2.representations.html = Some("<i>另一个</i>".into());
        assert_eq!(
            entry2.representations.text.as_deref(),
            Some("纯文本正文"),
            "改 HTML 不得影响纯文本表示"
        );

        // 编码后再解码，这个「互不影响」仍然成立
        let decoded = decode_entry(&encode_entry(&entry2)).unwrap();
        assert_eq!(
            decoded.representations.html.as_deref(),
            Some("<i>另一个</i>")
        );
        assert_eq!(decoded.representations.text.as_deref(), Some("纯文本正文"));
    }

    #[test]
    fn present_kinds_lists_all_four_in_fixed_order() {
        let e = full_entry();
        let kinds = e.representations.present_kinds();
        assert_eq!(kinds.len(), 4);
        assert_eq!(kinds[0].as_str(), "text");
        assert_eq!(kinds[1].as_str(), "html");
        assert_eq!(kinds[2].as_str(), "image");
        assert_eq!(kinds[3].as_str(), "file_list");
    }

    #[test]
    fn absent_representations_stay_absent_after_round_trip() {
        let entry = Entry {
            id: EntryId(1),
            created_at_unix_ms: 0,
            source_app: None,
            pinned: false,
            tags: Vec::new(),
            representations: Representations {
                text: Some("只有纯文本".into()),
                html: None,
                image: None,
                file_list: None,
            },
        };
        let decoded = decode_entry(&encode_entry(&entry)).unwrap();
        assert_eq!(decoded.representations.text.as_deref(), Some("只有纯文本"));
        assert!(decoded.representations.html.is_none());
        assert!(decoded.representations.image.is_none());
        assert!(decoded.representations.file_list.is_none());
        assert_eq!(decoded.representations.present_kinds().len(), 1);
    }

    /// ⚠️ **隐私硬约束**：条目的 `Debug` 不得泄露明文。
    #[test]
    fn entry_debug_never_leaks_content() {
        let e = full_entry();
        let dbg = format!("{e:?}");
        for secret in [
            "纯文本正文",
            "HTML",
            "/Users/example/a.txt",
            "Safari",
            "研究",
        ] {
            assert!(
                !dbg.contains(secret),
                "Entry 的 Debug 泄露了内容 {secret:?}：{dbg}"
            );
        }
        // ⚠️ 断言它**不是空的**（否则「什么都没打印」也能骗过上面的断言）
        assert!(dbg.contains("tags_count: 2"), "{dbg}");
        assert!(dbg.contains("text_len"), "{dbg}");
    }

    #[test]
    fn encoding_is_deterministic() {
        let e = full_entry();
        assert_eq!(
            encode_entry(&e),
            encode_entry(&e),
            "同一份条目必须编码成同一串字节"
        );
    }

    #[test]
    fn decode_fails_closed_on_truncation_and_corruption() {
        let bytes = encode_entry(&full_entry());

        // 截断
        assert!(decode_entry(&bytes[..bytes.len() - 1]).is_err());
        assert!(decode_entry(&[]).is_err());

        // 魔数错误
        let mut bad = bytes.clone();
        bad[0] = b'X';
        assert!(decode_entry(&bad).is_err());

        // 版本不支持
        let mut bad = bytes.clone();
        bad[4] = 0xFF;
        bad[5] = 0xFF;
        assert!(decode_entry(&bad).is_err());

        // 结尾多余字节（被拼接 / 被篡改）
        let mut bad = bytes.clone();
        bad.push(0);
        assert!(decode_entry(&bad).is_err());
    }

    #[test]
    fn error_messages_contain_no_content() {
        let mut bad = encode_entry(&full_entry());
        bad[0] = b'X';
        let err = decode_entry(&bad).unwrap_err();
        assert!(!err.message.contains("纯文本"), "{err}");
    }
}
