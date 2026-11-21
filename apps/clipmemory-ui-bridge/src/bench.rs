//! 性能实测 —— 硬门 2（「10K 条列表可虚拟化滚动，搜索和键盘选择无明显阻塞」）。
//!
//! ## 口径（**必须说清，否则数字会被误读**）
//!
//! * 本模块测的是 **bridge 的会话层**，而会话层是**两个候选共用的**
//!   ⇒ 这一段**本身不构成候选差异**。
//!   ⇒ **候选差异**在各自的 `--bench` 里补测：
//!   「渲染结构构建耗时」+「实际物化进渲染结构的行数」。
//! * 分位数用**最近秩法**（P95 = 第 `ceil(0.95n)` 小的样本）⇒ 不引入插值假设。
//! * 单次运行是**单线程、无预热**的 ⇒ 数字是「上界的粗略刻画」，
//!   **不是** CI 可依赖的性能门（真性能门在总纲 `11 的预算与 G1 之后）。
//!   ⇒ 本模块只回答一个问题：**「10K 规模下有没有数量级上的阻塞」**。

use std::time::Instant;

use crate::corpus::{bench_terms, corpus_items};
use crate::quickbar::{Key, UiEvent};
use crate::session::QuickBarSession;

/// 一次实测的**原始数字**。
#[derive(Debug, Clone)]
pub struct BenchReport {
    /// 语料规模。
    pub corpus_size: usize,
    /// 窗口大小（**一次物化多少行**）。
    pub window_limit: usize,
    /// 迭代次数。
    pub iterations: usize,
    /// 检索（改一次查询词 + 重建可见集）的 P50 / P95（毫秒）。
    pub search_p50_ms: f64,
    pub search_p95_ms: f64,
    /// 键盘选中（一次按键 + 重建视图）的 P50 / P95（毫秒）。
    pub selection_p50_ms: f64,
    pub selection_p95_ms: f64,
    /// 视图物化（只把窗口内的行变成 `RowView`）的 P95（毫秒）。
    pub view_build_p95_ms: f64,
    /// 当前可见总数（**全量**，不是窗口大小）。
    pub total_visible: usize,
    /// 一次实际物化的行数（**窗口大小** ⇒ 虚拟化的直接证据）。
    pub materialized_rows: usize,
}

/// 跑一遍基准。
///
/// ⚠️ **语料直接注入会话边界**（`QuickBarSession::new`）而不是走存储入库：
///   存储的 `ingest` 是 O(n) 查重 + O(n) 头插 ⇒ 10K 条会退化成 O(n²)
///   ⇒ 那测的是**存储的插入算法**，不是硬门 2 要问的「检索与渲染」。
pub fn run(corpus_size: usize, iterations: usize, window_limit: usize) -> BenchReport {
    let items = corpus_items(corpus_size);
    let mut session = QuickBarSession::new(items);

    let mut search_samples: Vec<f64> = Vec::with_capacity(iterations);
    let mut view_samples: Vec<f64> = Vec::with_capacity(iterations);
    let mut selection_samples: Vec<f64> = Vec::with_capacity(iterations);

    for term in bench_terms(iterations) {
        let start = Instant::now();
        session.handle(&UiEvent::QueryChanged(term));
        search_samples.push(elapsed_ms(start));

        let start = Instant::now();
        let _view = session.view_windowed(0, window_limit);
        view_samples.push(elapsed_ms(start));
    }

    for _ in 0..iterations {
        let start = Instant::now();
        session.handle(&UiEvent::Key(Key::Right));
        let view = session.view_windowed(session.window_offset(), window_limit);
        selection_samples.push(elapsed_ms(start));
        let _ = view;
    }

    // ⚠️ **清掉检索词再取终态** ⇒ 报告里的总数是**未过滤的语料规模**
    //   （否则报告里的总数取决于最后一个检索词 ⇒ 数字没有稳定含义）。
    session.handle(&UiEvent::QueryChanged(String::new()));
    let view = session.view_windowed(session.window_offset(), window_limit);
    BenchReport {
        corpus_size,
        window_limit,
        iterations,
        search_p50_ms: percentile(&search_samples, 0.50),
        search_p95_ms: percentile(&search_samples, 0.95),
        selection_p50_ms: percentile(&selection_samples, 0.50),
        selection_p95_ms: percentile(&selection_samples, 0.95),
        view_build_p95_ms: percentile(&view_samples, 0.95),
        total_visible: view.total_visible.unwrap_or(0),
        materialized_rows: view.rows.len(),
    }
}

fn elapsed_ms(start: Instant) -> f64 {
    start.elapsed().as_secs_f64() * 1000.0
}

/// 最近秩法分位数。
fn percentile(samples: &[f64], p: f64) -> f64 {
    if samples.is_empty() {
        return 0.0;
    }
    let mut sorted = samples.to_vec();
    sorted.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let rank = ((p * sorted.len() as f64).ceil() as usize).clamp(1, sorted.len());
    sorted[rank - 1]
}
