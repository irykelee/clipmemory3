//! **G1-2 硬门的契约测试** —— 总纲 `5.3 六条硬门里，**能在本机自动判定**的那几条。
//!
//! ⚠️ **本文件只测「结构与语义」**（窗口化、锁定态、语料确定性）。
//!   **性能数字**不进断言（时间断言会 flaky ⇒ 那是「手写数字当契约必然腐烂」的变种）
//!   ⇒ 性能由 `Scripts/collect-ui-hard-gates.py` 实测并写进证据 JSON。
//!
//! ⚠️ **锁定态的判据来源**是应用锁契约（ID-V3-0010）L-1 / L-2 / L-3：
//!   · L-1 锁定态下无条目文本
//!   · L-2 锁定态下无任何条目派生计数
//!   · L-3 锁定态对已知内容搜索：结果为空且不泄露命中数

use clipmemory_ui_bridge::{
    DEFAULT_WINDOW_LIMIT, Key, QuickBarSession, Selection, UiEvent, bench,
    corpus::DEFAULT_CORPUS_SIZE, corpus_items, expected_hits,
};

fn corpus_session(count: usize) -> QuickBarSession {
    QuickBarSession::new(corpus_items(count))
}

#[test]
fn corpus_is_deterministic_and_sized_as_declared() {
    let first = corpus_items(64);
    let second = corpus_items(64);
    assert_eq!(
        first, second,
        "同一 count 必须产出同一份语料（否则基线不可复现）"
    );
    assert_eq!(first.len(), 64);
    assert_eq!(
        DEFAULT_CORPUS_SIZE, 10_000,
        "硬门 2 的语料规模就是 10K（总纲 `11）"
    );
}

#[test]
fn corpus_ids_are_unique_so_rows_can_be_compared() {
    let items = corpus_items(1_000);
    let mut ids: Vec<&str> = items.iter().map(|i| i.id.as_str()).collect();
    ids.sort_unstable();
    let before = ids.len();
    ids.dedup();
    assert_eq!(before, ids.len(), "语料 id 必须唯一");
}

#[test]
fn windowed_view_materializes_only_the_window_not_the_whole_corpus() {
    // 硬门 2：10K 条列表**可虚拟化滚动** ⇒ 视图里物化的行数必须远小于 10K
    let sess = corpus_session(10_000);
    let view = sess.view_windowed(0, 24);
    assert_eq!(view.rows.len(), 24, "只应物化窗口内的 24 行");
    assert_eq!(
        view.total_visible,
        Some(10_000),
        "总数仍是全量（供滚动条用）"
    );
    assert_eq!(view.window_offset, 0);
    assert_eq!(view.window_len, 24);
}

#[test]
fn window_offset_selects_a_different_slice_of_the_same_corpus() {
    let sess = corpus_session(10_000);
    let first = sess.view_windowed(0, 8);
    let later = sess.view_windowed(100, 8);
    assert_eq!(later.window_offset, 100);
    assert_ne!(
        first.rows[0].id, later.rows[0].id,
        "不同窗口必须给出不同的行"
    );
    assert_eq!(later.rows[0].index, 100, "行下标是全量可见列表里的下标");
}

#[test]
fn row_index_is_global_not_window_local() {
    let sess = corpus_session(10_000);
    let view = sess.view_windowed(50, 4);
    let indices: Vec<usize> = view.rows.iter().map(|r| r.index).collect();
    assert_eq!(indices, vec![50, 51, 52, 53]);
}

#[test]
fn search_reports_total_and_filters_rows() {
    let mut sess = corpus_session(10_000);
    let term = "marker-42";
    let hits = expected_hits(10_000, term);
    assert!(hits > 0 && hits < 10_000, "基准词必须既非空集也非全集");
    sess.handle(&UiEvent::QueryChanged(term.to_string()));
    let view = sess.view_windowed(0, DEFAULT_WINDOW_LIMIT);
    assert_eq!(view.total_visible, Some(hits), "总数必须是过滤后的命中数");
    assert_eq!(view.rows.len(), DEFAULT_WINDOW_LIMIT.min(hits));
}

#[test]
fn selection_moves_over_a_10k_corpus_and_stays_in_range() {
    let mut sess = corpus_session(10_000);
    for _ in 0..50 {
        sess.handle(&UiEvent::Key(Key::Right));
    }
    assert_eq!(sess.state().selection(), Selection::Index(50));
    let view = sess.view_windowed(0, 16);
    assert_eq!(view.rows.len(), 16, "选中移动后仍然只物化窗口");
    assert_eq!(view.selected_index, Some(50), "选中下标是全量下标");
}

#[test]
fn locked_view_has_no_rows_and_no_derived_counts() {
    // 应用锁契约 L-1 / L-2
    let mut sess = corpus_session(10_000);
    sess.handle(&UiEvent::QueryChanged("marker-42".to_string()));
    sess.set_locked(true);
    let view = sess.view();
    assert!(view.rows.is_empty(), "锁定态不得渲染任何条目（L-1）");
    assert_eq!(
        view.total_visible, None,
        "锁定态不得显示任何派生计数（L-2）"
    );
    assert!(view.status.is_empty(), "锁定态的状态行不得带计数（L-2）");
    assert!(view.query.is_empty(), "锁定态不得保留搜索词");
    assert!(view.locked, "视图必须标出锁定态");
}

#[test]
fn locked_canonical_text_has_no_count_number() {
    // L-2 的**机器可比对载体**：count 必须是 `-` 而不是数字
    let mut sess = corpus_session(10_000);
    sess.set_locked(true);
    let text = sess.view().canonical_text();
    assert!(text.contains("count=-"), "锁定态的 count 必须是 - ：{text}");
    assert!(text.contains("locked=1"), "锁定态必须标出来：{text}");
    assert!(
        !text.contains("语料"),
        "锁定态的规范化文本里不得出现任何条目内容：{text}"
    );
}

#[test]
fn locked_session_rejects_search_and_selection() {
    // 应用锁契约 L-3：锁定态对已知内容搜索 ⇒ 结果为空
    let mut sess = corpus_session(10_000);
    sess.set_locked(true);
    let effects = sess.handle(&UiEvent::QueryChanged("marker-42".to_string()));
    assert!(effects.is_empty(), "锁定态不得产生任何副作用");
    assert_eq!(sess.visible_len(), 0, "锁定态不得有可见项（L-3）");
    let view = sess.view();
    assert!(view.rows.is_empty());
    assert_eq!(view.total_visible, None, "锁定态不得泄露命中数（L-3）");
}

#[test]
fn locked_session_destroys_the_search_index() {
    // 契约 `3.1 第 1 步：锁定即销毁内存搜索索引
    let mut sess = corpus_session(10_000);
    assert_eq!(sess.visible_len(), 10_000, "解锁态索引是活的");
    sess.set_locked(true);
    assert_eq!(sess.visible_len(), 0, "锁定后索引必须失效");
    // 解锁后索引要重建（契约 `3.2 第 2 步）
    sess.set_locked(false);
    assert_eq!(sess.visible_len(), 10_000, "解锁后索引必须重建");
}

#[test]
fn unlock_clears_the_query_and_reveals_the_full_corpus() {
    let mut sess = corpus_session(10_000);
    sess.handle(&UiEvent::QueryChanged("marker-42".to_string()));
    sess.set_locked(true);
    sess.set_locked(false);
    let view = sess.view();
    assert_eq!(view.total_visible, Some(10_000), "解锁后应看到全部条目");
    assert!(
        view.query.is_empty(),
        "解锁后搜索词是空的（锁定时已被清掉）"
    );
}

#[test]
fn canonical_text_reports_window_and_lock_state() {
    let sess = corpus_session(1_000);
    let view = sess.view_windowed(10, 5);
    let text = view.canonical_text();
    assert!(text.contains("count=1000"), "count 是全量可见数：{text}");
    assert!(
        text.contains("window=10:5"),
        "window 必须带窗口位置与长度：{text}"
    );
    assert!(text.contains("locked=0"), "未锁定必须标出来：{text}");
}

#[test]
fn bench_report_never_blocks_by_orders_of_magnitude() {
    // ⚠️ **这是「数量级」红线，不是性能门**
    //   （总纲 `11 的 50ms 预算由证据脚本实测并报告；这里只拦「退化成 O(n²)」）
    let report = bench::run(10_000, 50, DEFAULT_WINDOW_LIMIT);
    assert_eq!(report.corpus_size, 10_000);
    assert_eq!(
        report.materialized_rows, DEFAULT_WINDOW_LIMIT,
        "物化行数必须等于窗口大小"
    );
    assert_eq!(report.total_visible, 10_000);
    assert!(
        report.search_p95_ms < 500.0,
        "10K 检索不得退化成数量级阻塞（P95 = {} ms）",
        report.search_p95_ms
    );
    assert!(
        report.selection_p95_ms < 500.0,
        "10K 键盘选择不得退化成数量级阻塞（P95 = {} ms）",
        report.selection_p95_ms
    );
}
