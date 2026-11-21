//! **键盘契约的可测绑定** —— `design/interaction.md` 的散文在这里变成断言。
//!
//! ⚠️ 契约要求（interaction.md §3.1）：
//!   「候选实现**必须**在代码里把本契约的每一条写成**可测的绑定**，而不是「差不多」」
//!   ⇒ 本文件就是那个绑定。
//!
//! ⚠️ 每条断言都标了**契约出处**（§2.x）⇒ 改契约时必须同时改这里
//!   ⇒ 两者不一致 = 契约漂移。

use clipmemory_ui_bridge::{Effect, Focus, ItemSnapshot, Key, QuickBarSession, Selection, UiEvent};

fn item(id: &str, title: &str) -> ItemSnapshot {
    ItemSnapshot {
        id: id.to_string(),
        kind: "text".to_string(),
        title: title.to_string(),
        preview: title.to_string(),
        source: "test".to_string(),
        created_at_unix_ms: 0,
        representations: vec!["text".to_string()],
    }
}

fn session() -> QuickBarSession {
    QuickBarSession::new(vec![
        item("1", "alpha"),
        item("2", "bravo"),
        item("3", "charlie"),
    ])
}

/// 连续按 `Esc`，返回每一步之后的状态快照。
fn esc_cascade(sess: &mut QuickBarSession, times: usize) -> Vec<(bool, bool, bool, Selection)> {
    let mut out = Vec::new();
    for _ in 0..times {
        sess.handle(&UiEvent::Key(Key::Escape));
        out.push((
            sess.state().actions_open(),
            sess.state().preview_open(),
            !sess.state().query().is_empty(),
            sess.state().selection(),
        ));
    }
    out
}

#[test]
fn esc_closes_action_panel_first() {
    // 契约 §2.3 第 1 级：关动作面板
    let mut sess = session();
    sess.handle(&UiEvent::Char('a'));
    sess.handle(&UiEvent::Key(Key::CmdK));
    assert!(sess.state().actions_open(), "⌘K 应打开动作面板");
    let steps = esc_cascade(&mut sess, 1);
    assert!(!steps[0].0, "第 1 级必须先关动作面板");
    assert!(!steps[0].1, "第 1 级**不得**同时关预览（逐级递进）");
    assert!(steps[0].2, "第 1 级**不得**清搜索词（查询词仍在）");
    assert_eq!(sess.state().query(), "a", "查询词必须原样保留");
}

#[test]
fn esc_closes_preview_second() {
    // 契约 §2.3 第 2 级：关预览（浮层必须先于搜索词关 —— 契约 §2.3 的「顺序修正」）
    let mut sess = session();
    sess.handle(&UiEvent::Char('a'));
    sess.handle(&UiEvent::Key(Key::Space));
    assert!(sess.state().preview_open());
    let steps = esc_cascade(&mut sess, 1);
    assert!(!steps[0].0);
    assert!(!steps[0].1, "第 2 级关预览");
    assert!(steps[0].2, "第 2 级**不得**清搜索词（查询词仍在）");
    assert_eq!(sess.state().query(), "a", "查询词必须原样保留");
}

#[test]
fn esc_clears_query_and_resets_selection_in_one_press() {
    // 契约 §2.3 第 3 + 4 级：**同一次按下**完成
    // （逐级判定会让第 4 级成为死条款 —— 见 quickbar.rs 的注释）
    let mut sess = session();
    sess.handle(&UiEvent::Char('a'));
    sess.handle(&UiEvent::Key(Key::Right));
    assert_eq!(sess.state().selection(), Selection::Index(1));
    let steps = esc_cascade(&mut sess, 1);
    assert!(!steps[0].2, "第 3 级清空搜索词");
    assert_eq!(
        sess.state().selection(),
        Selection::Index(0),
        "第 4 级：恢复列表并把选中项重置为首个可见项"
    );
}

#[test]
fn esc_cancels_selection_then_dismisses() {
    // 契约 §2.3 第 5 级：取消选中；第 6 级（本轮新增）：关闭面板
    let mut sess = session();
    let effects = sess.handle(&UiEvent::Key(Key::Escape));
    assert!(effects.is_empty(), "第 5 级不产生副作用");
    assert_eq!(sess.state().selection(), Selection::None);
    let effects = sess.handle(&UiEvent::Key(Key::Escape));
    assert_eq!(
        effects,
        vec![Effect::Dismiss],
        "第 6 级（本轮新增）关闭面板"
    );
}

#[test]
fn arrow_up_down_are_equivalent_to_left_right() {
    // 契约 §2.1：QuickBar 是横向召回条 ⇒ ↑↓ 与 ←→ **等效**
    let mut a = session();
    let mut b = session();
    a.handle(&UiEvent::Key(Key::Right));
    b.handle(&UiEvent::Key(Key::Down));
    assert_eq!(a.state().selection(), b.state().selection());
    let mut a = session();
    let mut b = session();
    a.handle(&UiEvent::Key(Key::Left));
    b.handle(&UiEvent::Key(Key::Up));
    assert_eq!(a.state().selection(), b.state().selection());
}

#[test]
fn arrow_movement_wraps_around() {
    // 冻结原型实测口径：list[(index + delta + list.length) % list.length]
    let mut sess = session();
    sess.handle(&UiEvent::Key(Key::Left));
    assert_eq!(
        sess.state().selection(),
        Selection::Index(2),
        "从第 1 项按 ← 应回绕到最后一项"
    );
    sess.handle(&UiEvent::Key(Key::Right));
    assert_eq!(sess.state().selection(), Selection::Index(0));
}

#[test]
fn no_selection_then_right_selects_first_item() {
    // 本轮决策（已登记）：「未选中」= 虚拟下标 -1 ⇒ → 落到第 1 项
    let mut sess = session();
    sess.handle(&UiEvent::Key(Key::Escape));
    assert_eq!(sess.state().selection(), Selection::None);
    sess.handle(&UiEvent::Key(Key::Right));
    assert_eq!(sess.state().selection(), Selection::Index(0));
}

#[test]
fn enter_is_the_only_primary_action_and_emits_copy() {
    // 契约 §2.2：Enter = 回贴（唯一主动作）
    let mut sess = session();
    let effects = sess.handle(&UiEvent::Key(Key::Enter));
    assert_eq!(
        effects,
        vec![Effect::CopyToClipboard {
            id: "1".to_string()
        }]
    );
}

#[test]
fn enter_without_selection_emits_nothing() {
    let mut sess = session();
    sess.handle(&UiEvent::Key(Key::Escape));
    let effects = sess.handle(&UiEvent::Key(Key::Enter));
    assert!(effects.is_empty(), "没有选中时回贴不得凭空造一条");
}

#[test]
fn space_toggles_preview() {
    let mut sess = session();
    sess.handle(&UiEvent::Key(Key::Space));
    assert!(sess.state().preview_open());
    sess.handle(&UiEvent::Key(Key::Space));
    assert!(!sess.state().preview_open());
}

#[test]
fn cmd_k_toggles_action_panel() {
    let mut sess = session();
    sess.handle(&UiEvent::Key(Key::CmdK));
    assert!(sess.state().actions_open());
    sess.handle(&UiEvent::Key(Key::CmdK));
    assert!(!sess.state().actions_open());
}

#[test]
fn typing_resets_selection_to_first_visible() {
    let mut sess = session();
    sess.handle(&UiEvent::Key(Key::Right));
    sess.handle(&UiEvent::Key(Key::Right));
    assert_eq!(sess.state().selection(), Selection::Index(2));
    sess.handle(&UiEvent::Char('a'));
    assert_eq!(sess.state().selection(), Selection::Index(0));
}

#[test]
fn search_filters_visible_rows() {
    let mut sess = session();
    sess.handle(&UiEvent::QueryChanged("bra".to_string()));
    let view = sess.view();
    assert_eq!(view.rows.len(), 1);
    assert_eq!(view.rows[0].id, "2");
    assert_eq!(view.selected_index, Some(0));
}

#[test]
fn view_exposes_focus_and_status() {
    let sess = session();
    let view = sess.view();
    assert_eq!(view.focus, Focus::Search);
    assert_eq!(view.rows.len(), 3);
    assert!(view.status.contains('3'), "状态行应带上可见条数");
}

#[test]
fn canonical_text_escapes_backslashes() {
    let mut sess = session();
    sess.handle(&UiEvent::QueryChanged("a\\b".to_string()));
    let text = sess.view().canonical_text();
    assert!(text.contains("query=a\\\\b"), "反斜杠必须被转义：{text}");
}

#[test]
fn canonical_text_has_the_agreed_row_format() {
    let sess = session();
    let text = sess.view().canonical_text();
    assert!(
        text.contains("row 0 id=1 kind=text selected=1 title=alpha"),
        "行格式必须固定：{text}"
    );
    assert!(text.contains("preview_id=-"));
    assert!(text.contains("count=3"));
    let again = sess.view().canonical_text();
    assert_eq!(text, again, "同一状态必须产出同一份文本");
}
