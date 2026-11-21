//! 存储契约 + 一个**内存实现**。
//!
//! ⚠️ **为什么这里是 trait 而不是具体类型**：UI 层只允许「拿快照 / 发命令」
//!   （总纲 §4.2 规则 2）⇒ 具体存储（UserDefaults / SQLite / 文件）在**更下层**实现它
//!   ⇒ UI 候选**不依赖任何具体存储** ⇒ 换存储不改 UI。
//!
//! ⚠️ **内存实现不是玩具**：它是两个 UI 候选**共用的同一份语料来源**
//!   ⇒ 「同一条链路、同一份输出」才有可比性。

use crate::command::{CommandOutcome, IngestItem};
use crate::snapshot::{ItemDetailSnapshot, ItemSnapshot, ListSnapshot};

/// 存储契约。
pub trait Store: Send + 'static {
    /// 取全部条目（召回条用）。
    fn all(&self) -> ListSnapshot;

    /// 取一页条目。
    fn list(&self, limit: usize, offset: usize) -> ListSnapshot;

    /// 检索（**子串语义**，与 2.x 的 token-AND 一致）。
    fn search(&self, term: &str, limit: usize) -> ListSnapshot;

    /// 取一条详情。
    fn detail(&self, id: &str) -> Option<ItemDetailSnapshot>;

    /// 入库一条。
    fn ingest(&mut self, item: &IngestItem) -> CommandOutcome;

    /// 删除一条（进回收站）。
    fn delete(&mut self, id: &str) -> CommandOutcome;

    /// 从回收站恢复一条。
    fn restore(&mut self, id: &str) -> CommandOutcome;

    /// 暂停 / 恢复捕获。
    fn set_paused(&mut self, paused: bool) -> CommandOutcome;

    /// 当前是否暂停捕获。
    fn is_paused(&self) -> bool;
}

/// 内存实现（**两个 UI 候选共用的同一份语料**）。
#[derive(Debug, Default)]
pub struct InMemoryStore {
    items: Vec<ItemSnapshot>,
    trash: Vec<ItemSnapshot>,
    paused: bool,
    seq: u64,
}

impl InMemoryStore {
    /// 空存储。
    pub fn new() -> Self {
        Self::default()
    }

    /// 造一条快照（内部用）。
    fn snapshot_from_ingest(item: &IngestItem) -> ItemSnapshot {
        let mut representations = Vec::new();
        let mut kind = "empty";
        let mut title = "[empty]".to_string();
        let mut preview = "[空]".to_string();

        if let Some(text) = &item.text {
            representations.push("text".to_string());
            kind = "text";
            let flat: String = text
                .chars()
                .filter(|c| *c != '\n' && *c != '\r' && *c != '\t')
                .collect();
            let trimmed = flat.trim();
            title = trimmed.chars().take(60).collect();
            preview = trimmed.chars().take(120).collect();
        }
        if item.html.is_some() {
            representations.push("html".to_string());
            if kind == "empty" {
                kind = "html";
                title = "[html]".to_string();
                preview = "[html 富文本]".to_string();
            }
        }
        if item.image.is_some() {
            representations.push("image".to_string());
            if kind == "empty" {
                kind = "image";
                title = "[image]".to_string();
                preview = "[图片]".to_string();
            }
        }
        if item.file_list.is_some() {
            representations.push("file_list".to_string());
            if kind == "empty" {
                kind = "file_list";
                title = "[files]".to_string();
                preview = "[文件列表]".to_string();
            }
        }

        ItemSnapshot {
            id: item.id.clone(),
            kind: kind.to_string(),
            title,
            preview,
            source: item.source_app.clone(),
            created_at_unix_ms: item.created_at_unix_ms,
            representations,
        }
    }

    /// 匹配一个检索词（**子串语义**，大小写不敏感）。
    fn matches(item: &ItemSnapshot, term: &str) -> bool {
        let t = term.trim().to_lowercase();
        if t.is_empty() {
            return true;
        }
        item.title.to_lowercase().contains(&t)
            || item.preview.to_lowercase().contains(&t)
            || item.source.to_lowercase().contains(&t)
    }
}

impl Store for InMemoryStore {
    fn all(&self) -> ListSnapshot {
        ListSnapshot {
            total: self.items.len(),
            items: self.items.clone(),
        }
    }

    fn list(&self, limit: usize, offset: usize) -> ListSnapshot {
        let total = self.items.len();
        let items = self
            .items
            .iter()
            .skip(offset)
            .take(limit)
            .cloned()
            .collect::<Vec<_>>();
        ListSnapshot { total, items }
    }

    fn search(&self, term: &str, limit: usize) -> ListSnapshot {
        let hit = self
            .items
            .iter()
            .filter(|it| Self::matches(it, term))
            .cloned()
            .collect::<Vec<_>>();
        ListSnapshot {
            total: hit.len(),
            items: hit.into_iter().take(limit).collect(),
        }
    }

    fn detail(&self, id: &str) -> Option<ItemDetailSnapshot> {
        let item = self.items.iter().find(|it| it.id == id)?;
        let mut fields = Vec::new();
        for kind in &item.representations {
            fields.push((kind.clone(), item.preview.clone()));
        }
        Some(ItemDetailSnapshot {
            id: item.id.clone(),
            fields,
        })
    }

    fn ingest(&mut self, item: &IngestItem) -> CommandOutcome {
        if item.id.trim().is_empty() {
            return CommandOutcome {
                applied: false,
                message: "条目 id 为空，未入库".to_string(),
            };
        }
        if self.items.iter().any(|it| it.id == item.id) {
            return CommandOutcome {
                applied: false,
                message: format!("条目 {} 已存在，未入库", item.id),
            };
        }
        let snapshot = Self::snapshot_from_ingest(item);
        self.seq += 1;
        self.items.insert(0, snapshot);
        CommandOutcome {
            applied: true,
            message: format!("已入库 {}", item.id),
        }
    }

    fn delete(&mut self, id: &str) -> CommandOutcome {
        let Some(pos) = self.items.iter().position(|it| it.id == id) else {
            return CommandOutcome {
                applied: false,
                message: format!("没有条目 {}", id),
            };
        };
        let moved = self.items.remove(pos);
        self.trash.insert(0, moved);
        CommandOutcome {
            applied: true,
            message: format!("已移入回收站 {}", id),
        }
    }

    fn restore(&mut self, id: &str) -> CommandOutcome {
        let Some(pos) = self.trash.iter().position(|it| it.id == id) else {
            return CommandOutcome {
                applied: false,
                message: format!("回收站里没有条目 {}", id),
            };
        };
        let moved = self.trash.remove(pos);
        self.items.insert(0, moved);
        CommandOutcome {
            applied: true,
            message: format!("已恢复 {}", id),
        }
    }

    fn set_paused(&mut self, paused: bool) -> CommandOutcome {
        self.paused = paused;
        CommandOutcome {
            applied: true,
            message: if paused {
                "已暂停捕获".to_string()
            } else {
                "已恢复捕获".to_string()
            },
        }
    }

    fn is_paused(&self) -> bool {
        self.paused
    }
}
