//! QuickBar 会话 —— **状态机 + 可见列表 → 一份可渲染的视图**。
//!
//! ⚠️ **视图是「不可变快照」**（总纲 §4.2 规则 2）⇒ 渲染层拿到的就是最终状态，
//!   渲染层**不做任何业务判断**（不查存储、不改状态）⇒ 候选之间没有行为差异的空间。
//!
//! ⚠️ **规范化文本（`canonical_text`）是对比契约**：
//!   两个 UI 候选**各自实现**自己的渲染层，再各自把渲染结果**导出成同一份规范化文本**
//!   ⇒ 逐字节比对 ⇒ 差异只可能来自实现 ⇒ 这就是阶段 1 第 3 步的「同一份输出」判据。

use crate::quickbar::{Effect, Focus, Selection, UiEvent};
use crate::snapshot::ItemSnapshot;

/// 召回条上的一行。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RowView {
    /// 条目 id。
    pub id: String,
    /// 主表示类型。
    pub kind: String,
    /// 标题。
    pub title: String,
    /// 预览。
    pub preview: String,
    /// 来源应用。
    pub source: String,
    /// 是否被选中。
    pub selected: bool,
}

/// QuickBar 的完整视图。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct QuickBarView {
    /// 当前搜索词。
    pub query: String,
    /// 可见行。
    pub rows: Vec<RowView>,
    /// 选中行下标（`None` = 没选中）。
    pub selected_index: Option<usize>,
    /// 预览是否展开。
    pub preview_open: bool,
    /// 预览内容（展开且有选中时才有）。
    pub preview: Option<RowView>,
    /// 动作面板是否展开。
    pub actions_open: bool,
    /// 动作面板的搜索词。
    pub action_query: String,
    /// 当前焦点。
    pub focus: Focus,
    /// 状态行文字。
    pub status: String,
}

impl QuickBarView {
    /// **规范化文本**（对比契约的**参考实现**）。
    ///
    /// ⚠️ 每个 UI 候选**自己实现一份**（从它自己的渲染结构导出）
    ///   ⇒ 本函数是**规格**，不是「两边都调它 ⇒ 必然相同」。
    pub fn canonical_text(&self) -> String {
        let mut out = String::new();
        out.push_str("query=");
        out.push_str(&escape(&self.query));
        out.push('\n');
        out.push_str("actions=");
        out.push_str(if self.actions_open { "open" } else { "closed" });
        out.push('\n');
        out.push_str("preview=");
        out.push_str(if self.preview_open { "open" } else { "closed" });
        out.push('\n');
        out.push_str("focus=");
        out.push_str(self.focus.as_str());
        out.push('\n');
        out.push_str("count=");
        out.push_str(&self.rows.len().to_string());
        out.push('\n');
        for (index, row) in self.rows.iter().enumerate() {
            out.push_str("row ");
            out.push_str(&index.to_string());
            out.push_str(" id=");
            out.push_str(&escape(&row.id));
            out.push_str(" kind=");
            out.push_str(&escape(&row.kind));
            out.push_str(" selected=");
            out.push_str(if row.selected { "1" } else { "0" });
            out.push_str(" title=");
            out.push_str(&escape(&row.title));
            out.push('\n');
        }
        match &self.preview {
            Some(preview) => {
                out.push_str("preview_id=");
                out.push_str(&escape(&preview.id));
                out.push('\n');
                out.push_str("preview_title=");
                out.push_str(&escape(&preview.title));
                out.push('\n');
            }
            None => {
                out.push_str("preview_id=-\n");
                out.push_str("preview_title=-\n");
            }
        }
        out.push_str("status=");
        out.push_str(&escape(&self.status));
        out.push('\n');
        out
    }

    /// **手写 JSON 序列化**（与 `core` 的「序列化格式自己手写」同风格
    ///   —— bridge **零依赖**，不引 serde）。
    ///
    /// ⚠️ **为什么需要它**：Tauri 候选要把视图交给 Web 前端
    ///   ⇒ 需要一个跨进程边界的表示 ⇒ 而 bridge 不能为了一个候选去引 serde
    ///   ⇒ 手写（字段顺序固定 ⇒ 同一状态永远得到同一串字节）。
    pub fn to_json(&self) -> String {
        let mut out = String::from("{\"query\":");
        out.push_str(&json_string(&self.query));
        out.push_str(",\"actionsOpen\":");
        out.push_str(if self.actions_open { "true" } else { "false" });
        out.push_str(",\"previewOpen\":");
        out.push_str(if self.preview_open { "true" } else { "false" });
        out.push_str(",\"focus\":");
        out.push_str(&json_string(self.focus.as_str()));
        out.push_str(",\"status\":");
        out.push_str(&json_string(&self.status));
        out.push_str(",\"rows\":[");
        for (index, row) in self.rows.iter().enumerate() {
            if index > 0 {
                out.push(',');
            }
            out.push_str("{\"id\":");
            out.push_str(&json_string(&row.id));
            out.push_str(",\"kind\":");
            out.push_str(&json_string(&row.kind));
            out.push_str(",\"title\":");
            out.push_str(&json_string(&row.title));
            out.push_str(",\"preview\":");
            out.push_str(&json_string(&row.preview));
            out.push_str(",\"source\":");
            out.push_str(&json_string(&row.source));
            out.push_str(",\"selected\":");
            out.push_str(if row.selected { "true" } else { "false" });
            out.push('}');
        }
        out.push_str("],\"previewItem\":");
        match &self.preview {
            Some(item) => {
                out.push_str("{\"id\":");
                out.push_str(&json_string(&item.id));
                out.push_str(",\"title\":");
                out.push_str(&json_string(&item.title));
                out.push('}');
            }
            None => out.push_str("null"),
        }
        out.push('}');
        out
    }
}

/// JSON 字符串转义（**手写**，不引 serde）。
fn json_string(value: &str) -> String {
    let mut out = String::with_capacity(value.len() + 2);
    out.push('"');
    for ch in value.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

/// 规范化转义（**对比契约的一部分**：两个候选必须用同一套转义）。
pub fn escape(input: &str) -> String {
    let mut out = String::with_capacity(input.len());
    for ch in input.chars() {
        match ch {
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            _ => out.push(ch),
        }
    }
    out
}

/// QuickBar 会话（**状态 + 语料**）。
#[derive(Debug, Clone)]
pub struct QuickBarSession {
    state: crate::quickbar::QuickBarState,
    items: Vec<ItemSnapshot>,
}

impl QuickBarSession {
    /// 用一组条目建会话。
    pub fn new(items: Vec<ItemSnapshot>) -> Self {
        Self {
            state: crate::quickbar::QuickBarState::new(),
            items,
        }
    }

    /// 替换语料（捕获到新内容时）。
    pub fn set_items(&mut self, items: Vec<ItemSnapshot>) {
        self.items = items;
        let len = self.visible_items().len();
        self.state.reconcile(len);
    }

    /// 当前语料。
    pub fn items(&self) -> &[ItemSnapshot] {
        &self.items
    }

    /// 状态机（只读）。
    pub fn state(&self) -> &crate::quickbar::QuickBarState {
        &self.state
    }

    /// **可见列表**（按搜索词过滤，**子串语义**）。
    pub fn visible_items(&self) -> Vec<&ItemSnapshot> {
        let term = self.state.query().trim().to_lowercase();
        if term.is_empty() {
            return self.items.iter().collect();
        }
        self.items
            .iter()
            .filter(|item| {
                item.title.to_lowercase().contains(&term)
                    || item.preview.to_lowercase().contains(&term)
                    || item.source.to_lowercase().contains(&term)
            })
            .collect()
    }

    /// 处理一个事件（**返回要宿主执行的副作用**）。
    pub fn handle(&mut self, event: &UiEvent) -> Vec<Effect> {
        let ids: Vec<String> = self
            .visible_items()
            .iter()
            .map(|item| item.id.clone())
            .collect();
        let effects = self.state.reduce(event, &ids);
        let len = self.visible_items().len();
        self.state.reconcile(len);
        effects
    }

    /// 当前视图（**不可变快照**）。
    pub fn view(&self) -> QuickBarView {
        let visible = self.visible_items();
        let selected_index = match self.state.selection() {
            Selection::None => None,
            Selection::Index(i) if i < visible.len() => Some(i),
            Selection::Index(_) => None,
        };
        let rows: Vec<RowView> = visible
            .iter()
            .enumerate()
            .map(|(index, item)| RowView {
                id: item.id.clone(),
                kind: item.kind.clone(),
                title: item.title.clone(),
                preview: item.preview.clone(),
                source: item.source.clone(),
                selected: selected_index == Some(index),
            })
            .collect();
        let preview = if self.state.preview_open() {
            selected_index.and_then(|index| rows.get(index).cloned())
        } else {
            None
        };
        let status = format!("{} 条", rows.len());
        QuickBarView {
            query: self.state.query().to_string(),
            rows,
            selected_index,
            preview_open: self.state.preview_open(),
            preview,
            actions_open: self.state.actions_open(),
            action_query: self.state.action_query().to_string(),
            focus: self.state.focus(),
            status,
        }
    }
}
