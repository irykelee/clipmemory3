//! **共享的输入序列** —— 两个 UI 候选跑**同一条** ⇒ 同一状态转移。
//!
//! ⚠️ 契约要求（`design/interaction.md` §3.4）：
//!   「阶段 1 验收时，**两个候选跑同一份按键行为测试**（同一输入序列 ⇒ 同一状态转移）
//!   ⇒ 本文件升格为测试契约」
//!   ⇒ 序列住在 **bridge**（不是各候选各写一份）⇒ 两候选**不可能**跑不同的序列。
//!
//! ⚠️ 序列的形状 = 阶段 1 第 3 步的完成判据
//!   （「写哨兵 → 搜索 → 列出 → 键盘选中」）
//!   ⇒ 哨兵写入由调用方做（那是存储的事），本序列覆盖**交互**部分。

use crate::quickbar::{Key, UiEvent};

/// 哨兵条目的固定内容（**两个候选必须看到一模一样的语料**）。
pub const SENTINEL_TITLES: [&str; 3] = ["sentinel-alpha", "sentinel-bravo", "sentinel-charlie"];

/// 哨兵条目的 id（固定 ⇒ 规范化文本可逐字节比对）。
pub fn sentinel_ids() -> Vec<String> {
    (1..=SENTINEL_TITLES.len()).map(|i| i.to_string()).collect()
}

/// **标准输入序列**。
///
/// ⚠️ 每一步都对应契约里的一条（注释标了出处）⇒ 序列本身也是契约的一部分。
pub fn standard_trace() -> Vec<UiEvent> {
    vec![
        // 搜索
        UiEvent::Char('s'),
        UiEvent::Char('e'),
        // 键盘选中（方向键回绕）
        UiEvent::Key(Key::Right),
        UiEvent::Key(Key::Right),
        UiEvent::Key(Key::Right),
        // 预览
        UiEvent::Key(Key::Space),
        // 动作面板
        UiEvent::Key(Key::CmdK),
        // Esc 递进：关动作面板 → 关预览 → 清搜索词
        UiEvent::Key(Key::Escape),
        UiEvent::Key(Key::Escape),
        UiEvent::Key(Key::Escape),
        // 再选中 + 回贴
        UiEvent::Key(Key::Left),
        UiEvent::Key(Key::Enter),
    ]
}

/// 哨兵条目的**入库载荷**（**两个候选共用的同一份** ⇒ 入库内容不可能不一致）。
pub fn sentinel_ingest_items() -> Vec<crate::command::IngestItem> {
    use crate::command::IngestItem;
    sentinel_items()
        .into_iter()
        .map(|item| IngestItem {
            id: item.id,
            created_at_unix_ms: item.created_at_unix_ms,
            source_app: item.source,
            text: Some(item.title),
            html: None,
            image: None,
            file_list: None,
        })
        .collect()
}

/// 哨兵条目（**两个候选共用的同一份语料**）。
pub fn sentinel_items() -> Vec<crate::snapshot::ItemSnapshot> {
    use crate::snapshot::ItemSnapshot;
    SENTINEL_TITLES
        .iter()
        .enumerate()
        .map(|(index, title)| ItemSnapshot {
            id: (index + 1).to_string(),
            kind: "text".to_string(),
            title: (*title).to_string(),
            preview: (*title).to_string(),
            source: "sentinel".to_string(),
            created_at_unix_ms: 1_700_000_000_000 + index as u64,
            representations: vec!["text".to_string()],
        })
        .collect()
}
