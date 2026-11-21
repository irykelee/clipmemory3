//! 10K 语料 —— **两个候选共用的同一份**（G1-2 硬门 2 的输入）。
//!
//! ## 为什么语料住在 bridge 而不是各候选各造一份
//!
//! 硬门 2 要比的是「候选的检索与渲染实现」⇒ **输入必须逐字相同**
//! ⇒ 否则测出来的差异分不清是「实现差异」还是「语料差异」。
//!
//! ## 确定性
//!
//! 同一 `count` ⇒ 同一份语料（**无随机数、无时间戳**）
//! ⇒ 性能数字可复现 ⇒ 视觉回归基线可复现。

use crate::snapshot::ItemSnapshot;

/// 硬门 2 的默认语料规模（总纲 `11「10K 条」）。
pub const DEFAULT_CORPUS_SIZE: usize = 10_000;

/// 语料里的检索标记（**命中数可预期** ⇒ 延迟实测可复现）。
pub const CORPUS_MARKERS: [&str; 4] = ["alpha", "bravo", "charlie", "delta"];

/// 条目类型（按顺序轮转 ⇒ 四种表示都出现在语料里）。
const KINDS: [&str; 4] = ["text", "image", "html", "file_list"];

/// 多语种样本（**硬门 6「可承载 7 语种」的最低证据**：语料里真的有中 / 日 / 英 / 西）。
const MULTILINGUAL: [&str; 4] = [
    "中文样本",
    "日本語サンプル",
    "English sample",
    "Español amostra",
];

/// 造一份 `count` 条的**确定性**语料。
///
/// ⚠️ **条目 id 全局唯一且稳定**（`corpus-00000` 起）⇒ 视觉回归基线可逐行比对。
pub fn corpus_items(count: usize) -> Vec<ItemSnapshot> {
    (0..count)
        .map(|index| {
            let marker = CORPUS_MARKERS[index % CORPUS_MARKERS.len()];
            let language = MULTILINGUAL[index % MULTILINGUAL.len()];
            let kind = KINDS[index % KINDS.len()];
            ItemSnapshot {
                id: format!("corpus-{:05}", index),
                kind: kind.to_string(),
                title: format!(
                    "语料 {:05} · marker-{:02} · {} · {}",
                    index,
                    index % 97,
                    marker,
                    language
                ),
                preview: format!("preview {:05} · {}", index, marker),
                source: format!("src-{:02}", index % 13),
                created_at_unix_ms: 1_700_000_000_000u64 + index as u64,
                representations: vec![kind.to_string()],
            }
        })
        .collect()
}

/// 基准用的检索词（**固定序列** ⇒ 每次跑命中数相同 ⇒ 延迟可复现）。
///
/// ⚠️ 语料里每条都带 `marker-NN`（NN = index % 97）⇒ 检索 `marker-42`
///   在 10K 语料里命中约 103 条 ⇒ **不是全命中也不是零命中**（最坏情况的代表）。
pub fn bench_terms(count: usize) -> Vec<String> {
    (0..count)
        .map(|i| format!("marker-{:02}", i % 97))
        .collect()
}

/// 某个检索词在给定语料里的**命中数**（基准脚本用它断言「测的不是空集」）。
pub fn expected_hits(corpus_size: usize, term: &str) -> usize {
    corpus_items(corpus_size)
        .iter()
        .filter(|item| {
            let t = term.trim().to_lowercase();
            item.title.to_lowercase().contains(&t)
                || item.preview.to_lowercase().contains(&t)
                || item.source.to_lowercase().contains(&t)
        })
        .count()
}
