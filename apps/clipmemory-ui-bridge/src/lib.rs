//! UI 契约层 —— 阶段 1 B 线第 3 步（两个 UI 候选的「同链路外壳」）。
//!
//! ## 这一层存在的理由
//!
//! 阶段 1 第 3 步要做的是「**两个候选各起一个空壳**」，完成判据是
//! 「**同一条链路、同一份输出**」（见 `docs/design/stage1-entry-plan.md` §3 第 3 步）。
//! ⇒ 「同一条链路」意味着**两壳共用同一份 core、同一套令牌、同一份键盘契约**
//! ⇒ 共用的那部分必须住在**一个独立 crate** 里，否则两个候选各写一份
//! ⇒ 「同一条链路」就退化成「两份看起来差不多的实现」。
//!
//! ## 不变式
//!
//! 1. **UI 只拿快照**（总纲 §4.2 规则 2）—— `snapshot` 里的类型都是不可变快照，
//!    UI **不直接执行 SQL、不持锁**。
//! 2. **写操作进单写者串行命令流**（总纲 §4.2 规则 3）—— `writer::SerialWriter`
//!    把所有 `Command` 交给**唯一一个**写者线程串行执行。
//! 3. **剪贴板回调只产生事件**（总纲 §4.2 规则 4）—— `quickbar` 的状态机是
//!    **纯函数**（无 IO）⇒ 回调线程只做「造事件 + 交给状态机」。
//! 4. **键盘契约是代码，不是散文**（`design/interaction.md` §3.1）
//!    —— `quickbar::QuickBarState::reduce` 是契约的**可测绑定**。
//!
//! ## 令牌
//!
//! `token::TokenSet` 从 `design/tokens.css` **现解析**（不抄副本）
//! ⇒ 两个候选不可能各自内联颜色 ⇒ 视觉差异只可能来自实现。

pub mod bench;
pub mod command;
pub mod corpus;
pub mod quickbar;
pub mod session;
pub mod snapshot;
pub mod store;
pub mod token;
pub mod trace;
pub mod writer;

pub use bench::BenchReport;
pub use command::{BridgeError, Command, CommandOutcome, IngestItem, Query, QueryResult};
pub use corpus::{CORPUS_MARKERS, DEFAULT_CORPUS_SIZE, bench_terms, corpus_items, expected_hits};
pub use quickbar::{Effect, Focus, Key, QuickBarState, Selection, StateEffect, UiEvent};
pub use session::{DEFAULT_WINDOW_LIMIT, QuickBarSession, QuickBarView, RowView, escape};
pub use snapshot::{ItemDetailSnapshot, ItemSnapshot, ListSnapshot};
pub use store::{InMemoryStore, Store};
pub use token::{TokenError, TokenSet, TokenTheme};
pub use trace::{
    SENTINEL_TITLES, sentinel_ids, sentinel_ingest_items, sentinel_items, standard_trace,
};
pub use writer::SerialWriter;
