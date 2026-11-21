//! command / query 契约 —— **UI 与 core 之间只有这一层**。
//!
//! ⚠️ **读写分离**（总纲 §4.2 规则 2）：UI 只发 `Query` 拿**不可变快照**、
//!   只发 `Command` 改状态 ⇒ UI **不直接执行 SQL、不持锁**。
//!
//! ⚠️ **写操作走单写者**（总纲 §4.2 规则 3）：所有 `Command` 由
//!   `crate::writer::SerialWriter` 交给**唯一一个**写者线程串行执行。

use std::fmt;

use crate::snapshot::{ItemDetailSnapshot, ListSnapshot};
use crate::token::{TokenSet, TokenTheme};

/// 桥接层错误（**失败不吞**：调用方拿到 `Err`，不拿到假的成功）。
///
/// ⚠️ 与仓内「报错 → 重试 → 用户可见」三环节口径一致：
///   写者线程退出 / 通道断开 / 返回类型错配 ⇒ 一律是 `Err`
///   ⇒ 调用方**能**据此决定「重试」还是「显示给用户」。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct BridgeError {
    message: String,
}

impl BridgeError {
    /// 构造一条错误。
    pub fn new(message: impl Into<String>) -> Self {
        Self {
            message: message.into(),
        }
    }

    /// 错误文字。
    pub fn message(&self) -> &str {
        &self.message
    }
}

impl fmt::Display for BridgeError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for BridgeError {}

/// 读请求。
#[derive(Clone, PartialEq, Eq)]
pub enum Query {
    /// 取一页条目。
    List {
        /// 返回条数上限。
        limit: usize,
        /// 起始偏移。
        offset: usize,
    },
    /// 检索（子串语义）。
    Search {
        /// 检索词。
        term: String,
        /// 返回条数上限。
        limit: usize,
    },
    /// 取一条详情。
    Detail {
        /// 条目 id。
        id: String,
    },
    /// 取令牌。
    Tokens {
        /// 主题。
        theme: TokenTheme,
    },
}

impl fmt::Debug for Query {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Query::List { limit, offset } => f
                .debug_struct("List")
                .field("limit", limit)
                .field("offset", offset)
                .finish(),
            Query::Search { term, limit } => f
                .debug_struct("Search")
                .field("term_len", &term.len())
                .field("limit", limit)
                .finish(),
            Query::Detail { id } => f.debug_struct("Detail").field("id", id).finish(),
            Query::Tokens { theme } => f.debug_struct("Tokens").field("theme", theme).finish(),
        }
    }
}

/// 写请求。
#[derive(Clone, PartialEq, Eq)]
pub enum Command {
    /// 入库一条。
    Ingest {
        /// 待入库的条目。
        item: IngestItem,
    },
    /// 删除一条（进回收站）。
    Delete {
        /// 条目 id。
        id: String,
    },
    /// 从回收站恢复一条。
    Restore {
        /// 条目 id。
        id: String,
    },
    /// 暂停 / 恢复捕获。
    SetPaused {
        /// 是否暂停。
        paused: bool,
    },
}

impl fmt::Debug for Command {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Command::Ingest { item } => f
                .debug_struct("Ingest")
                .field("id", &item.id)
                .field("text_len", &item.text.as_ref().map(String::len))
                .field("html_len", &item.html.as_ref().map(String::len))
                .field("file_count", &item.file_list.as_ref().map(Vec::len))
                .field("has_image", &item.image.is_some())
                .finish(),
            Command::Delete { id } => f.debug_struct("Delete").field("id", id).finish(),
            Command::Restore { id } => f.debug_struct("Restore").field("id", id).finish(),
            Command::SetPaused { paused } => {
                f.debug_struct("SetPaused").field("paused", paused).finish()
            }
        }
    }
}

/// 待入库的一条（**四种原生表示分列**，与 `core::domain::Representations` 同构）。
#[derive(Clone, Default, PartialEq, Eq)]
pub struct IngestItem {
    /// 条目 id（字符串形态，由调用方分配）。
    pub id: String,
    /// 创建时间（Unix 毫秒）。
    pub created_at_unix_ms: u64,
    /// 来源应用名。
    pub source_app: String,
    /// 纯文本。
    pub text: Option<String>,
    /// HTML 富文本。
    pub html: Option<String>,
    /// 图片像素（RGBA8）。
    pub image: Option<Vec<u8>>,
    /// 文件列表。
    pub file_list: Option<Vec<String>>,
}

/// 写操作的结果。
#[derive(Clone, PartialEq, Eq)]
pub struct CommandOutcome {
    /// 是否真的生效。
    pub applied: bool,
    /// 面向用户的一句话结果。
    pub message: String,
}

impl fmt::Debug for CommandOutcome {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("CommandOutcome")
            .field("applied", &self.applied)
            .field("message", &self.message)
            .finish()
    }
}

/// 读请求的结果。
#[derive(Clone, PartialEq, Eq)]
pub enum QueryResult {
    /// 一页条目。
    List(ListSnapshot),
    /// 一条详情（`None` = 没有这一条）。
    Detail(Option<ItemDetailSnapshot>),
    /// 令牌。
    Tokens(TokenSet),
}

impl fmt::Debug for QueryResult {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            QueryResult::List(v) => f.debug_tuple("List").field(v).finish(),
            QueryResult::Detail(v) => f.debug_tuple("Detail").field(v).finish(),
            QueryResult::Tokens(v) => f.debug_tuple("Tokens").field(v).finish(),
        }
    }
}
