//! 不可变快照 —— **UI 只拿快照，不持锁**（总纲 §4.2 规则 2）。
//!
//! ⚠️ **为什么快照要手写 `Debug`**：快照里装的是**用户的剪贴板内容**
//!   ⇒ `#[derive(Debug)]` 一次 `{:?}` 就能把明文写进日志
//!   ⇒ 与 `core` 的既有做法一致（`core/src/domain.rs` 的
//!   `Representations` / `core/src/storage.rs` 的 `StoredEntry`）。

use std::fmt;

use core::ContentKind;
use core::domain::{Entry, Representations};

/// 一条条目的快照（列表 / 详情共用）。
#[derive(Clone, PartialEq, Eq)]
pub struct ItemSnapshot {
    /// 条目 id（字符串形态）。
    pub id: String,
    /// 主表示类型（`text` / `html` / `image` / `file_list` / `empty`）。
    pub kind: String,
    /// 标题（单行摘要）。
    pub title: String,
    /// 预览文本（截断后的单行）。
    pub preview: String,
    /// 来源应用名。
    pub source: String,
    /// 创建时间（Unix 毫秒）。
    pub created_at_unix_ms: u64,
    /// **存在的表示种类**（四种原生表示分列，不压平）。
    pub representations: Vec<String>,
}

impl fmt::Debug for ItemSnapshot {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("ItemSnapshot")
            .field("id", &self.id)
            .field("kind", &self.kind)
            .field("title_len", &self.title.len())
            .field("preview_len", &self.preview.len())
            .field("source_len", &self.source.len())
            .field("created_at_unix_ms", &self.created_at_unix_ms)
            .field("representations", &self.representations)
            .finish()
    }
}

impl ItemSnapshot {
    /// 从 `core` 的条目模型转换（**同一份 core** ⇒ 不另立一套条目模型）。
    pub fn from_entry(entry: &Entry) -> Self {
        let kinds = entry.representations.present_kinds();
        let (title, preview) = summarize(&entry.representations);
        Self {
            id: entry.id.0.to_string(),
            kind: kinds
                .first()
                .map(|k| k.as_str().to_string())
                .unwrap_or_else(|| "empty".to_string()),
            title,
            preview,
            source: entry.source_app.clone().unwrap_or_default(),
            created_at_unix_ms: entry.created_at_unix_ms,
            representations: kinds.iter().map(|k| k.as_str().to_string()).collect(),
        }
    }
}

/// 取标题与预览（**四种表示分列**：谁先存在用谁，**不互相派生**）。
fn summarize(reps: &Representations) -> (String, String) {
    if let Some(text) = &reps.text {
        let flat: String = text
            .chars()
            .filter(|c| *c != '\n' && *c != '\r' && *c != '\t')
            .collect();
        let trimmed = flat.trim();
        return (
            trimmed.chars().take(60).collect(),
            trimmed.chars().take(120).collect(),
        );
    }
    if reps.html.is_some() {
        return ("[html]".to_string(), "[html 富文本]".to_string());
    }
    if reps.image.is_some() {
        return ("[image]".to_string(), "[图片]".to_string());
    }
    if reps.file_list.is_some() {
        return ("[files]".to_string(), "[文件列表]".to_string());
    }
    ("[empty]".to_string(), "[空]".to_string())
}

/// 一页条目的快照。
#[derive(Clone, Default, PartialEq, Eq)]
pub struct ListSnapshot {
    /// 当前页的条目。
    pub items: Vec<ItemSnapshot>,
    /// 命中总条数（**不受分页限制**）。
    pub total: usize,
}

impl fmt::Debug for ListSnapshot {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("ListSnapshot")
            .field("items", &self.items)
            .field("total", &self.total)
            .finish()
    }
}

/// 一条条目的详情快照（四种表示各自成字段）。
#[derive(Clone, Default, PartialEq, Eq)]
pub struct ItemDetailSnapshot {
    /// 条目 id。
    pub id: String,
    /// 各表示的正文（**按固定顺序**：text / html / image / file_list）。
    pub fields: Vec<(String, String)>,
}

impl fmt::Debug for ItemDetailSnapshot {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("ItemDetailSnapshot")
            .field("id", &self.id)
            .field(
                "fields",
                &self
                    .fields
                    .iter()
                    .map(|(k, v)| (k.clone(), v.len()))
                    .collect::<Vec<_>>(),
            )
            .finish()
    }
}

/// 表示种类的稳定名字（与 `core::ContentKind::as_str` 对齐）。
pub fn kind_name(kind: ContentKind) -> &'static str {
    kind.as_str()
}
