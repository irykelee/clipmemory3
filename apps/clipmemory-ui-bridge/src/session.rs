//! QuickBar 会话 —— **状态机 + 可见列表 → 一份可渲染的视图**。
//!
//! ⚠️ **视图是「不可变快照」**（总纲 `4.2 规则 2）⇒ 渲染层拿到的就是最终状态，
//!   渲染层**不做任何业务判断**（不查存储、不改状态）⇒ 候选之间没有行为差异的空间。
//!
//! ⚠️ **规范化文本（`canonical_text`）是对比契约**：
//!   两个 UI 候选**各自实现**自己的渲染层，再各自把渲染结果**导出成同一份规范化文本**
//!   ⇒ 逐字节比对 ⇒ 差异只可能来自实现 ⇒ 这就是阶段 1 第 3 步的「同一份输出」判据。
//!
//! ## 第三十六轮新增的三件事（G1-2 硬门的前置）
//!
//! 1. **归一化检索索引**（`NormalizedRow`）—— 小写化只做一次
//!    ⇒ 检索时**零分配**（旧实现每次按键都要对每条做一次 `to_lowercase`）。
//! 2. **窗口化视图**（`view_windowed`）—— 视图只装**窗口内**的行
//!    ⇒ 10K 语料下物化的行数是**窗口大小**，不是 10K
//!    ⇒ 这是硬门 2「可虚拟化滚动」的结构前提。
//! 3. **锁定态**（`set_locked`）—— 应用锁契约（ID-V3-0010）L-1 / L-2 / L-3
//!    ⇒ 锁定时**销毁检索索引**、**不渲染任何条目**、**不显示任何派生计数**、**拒绝搜索**。

use crate::quickbar::{Effect, Focus, Selection, StateEffect, UiEvent};
use crate::snapshot::ItemSnapshot;

/// 默认窗口大小（**一次物化多少行**）。
pub const DEFAULT_WINDOW_LIMIT: usize = 32;

/// 归一化检索行（**小写化后的副本** ⇒ 检索时零分配）。
#[derive(Debug, Clone, Default)]
struct NormalizedRow {
    title: String,
    preview: String,
    source: String,
}

impl NormalizedRow {
    /// 子串匹配（**大小写不敏感** ⇒ 两侧都已小写化）。
    fn matches(&self, term: &str) -> bool {
        self.title.contains(term) || self.preview.contains(term) || self.source.contains(term)
    }
}

/// 召回条上的一行。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RowView {
    /// 该行在**全量可见列表**里的下标（**不是窗口内下标** ⇒ 窗口位置一眼可见）。
    pub index: usize,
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
    /// **窗口内**的行（**只有这些行被物化** ⇒ 虚拟化的直接证据）。
    pub rows: Vec<RowView>,
    /// 全量可见条数（`None` = **锁定态 ⇒ 不显示任何派生计数**）。
    pub total_visible: Option<usize>,
    /// 窗口起点（**全量可见列表里的下标**）。
    pub window_offset: usize,
    /// 窗口内实际行数。
    pub window_len: usize,
    /// 选中行下标（**全量可见列表里的下标**；`None` = 没选中）。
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
    /// 状态行文字（**锁定态为空** ⇒ 不泄露计数）。
    pub status: String,
    /// 是否处于**应用锁**状态。
    pub locked: bool,
}

impl QuickBarView {
    /// **规范化文本**（对比契约的**参考实现**）。
    ///
    /// ⚠️ 每个 UI 候选**自己实现一份**（从它自己的渲染结构导出）
    ///   ⇒ 本函数是**规格**，不是「两边都调它 ⇒ 必然相同」。
    ///
    /// ⚠️ **第三十六轮新增三行**：`count=`（全量可见数，锁定态为 `-`）、
    ///   `window=起:长`（窗口位置与长度）、`locked=0|1`（锁定态）
    ///   ⇒ 这三行是硬门 2（虚拟化）与硬门 5（锁定）的**机器可比对载体**。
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
        match self.total_visible {
            Some(total) => out.push_str(&total.to_string()),
            None => out.push('-'),
        }
        out.push('\n');
        out.push_str("window=");
        out.push_str(&self.window_offset.to_string());
        out.push(':');
        out.push_str(&self.window_len.to_string());
        out.push('\n');
        out.push_str("locked=");
        out.push_str(if self.locked { "1" } else { "0" });
        out.push('\n');
        for row in self.rows.iter() {
            out.push_str("row ");
            out.push_str(&row.index.to_string());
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
                // 第三十八轮（A 项）新增：就地预览面板显示的是**选中项的内容预览**
                // => 行行不变（每行仍不带 preview）=> 这行只是「面板内容」
                out.push_str("preview_preview=");
                out.push_str(&escape(&preview.preview));
                out.push('\n');
            }
            None => {
                out.push_str("preview_id=-\n");
                out.push_str("preview_title=-\n");
                out.push_str("preview_preview=-\n");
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
        out.push_str(",\"locked\":");
        out.push_str(if self.locked { "true" } else { "false" });
        out.push_str(",\"totalVisible\":");
        match self.total_visible {
            Some(total) => out.push_str(&total.to_string()),
            None => out.push_str("null"),
        }
        out.push_str(",\"windowOffset\":");
        out.push_str(&self.window_offset.to_string());
        out.push_str(",\"windowLen\":");
        out.push_str(&self.window_len.to_string());
        out.push_str(",\"rows\":[");
        for (index, row) in self.rows.iter().enumerate() {
            if index > 0 {
                out.push(',');
            }
            out.push_str("{\"index\":");
            out.push_str(&row.index.to_string());
            out.push_str(",\"id\":");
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
                // 第三十八轮（A 项）新增：前端要显示选中项的内容预览
                out.push_str(",\"preview\":");
                out.push_str(&json_string(&item.preview));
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

/// QuickBar 会话（**状态 + 语料 + 检索索引 + 窗口**）。
#[derive(Debug, Clone)]
pub struct QuickBarSession {
    state: crate::quickbar::QuickBarState,
    items: Vec<ItemSnapshot>,
    /// 归一化检索索引（**与 `items` 平行** ⇒ 下标即 item 下标）。
    normalized: Vec<NormalizedRow>,
    /// 当前可见项在 `items` 里的下标（**按显示顺序**）。
    visible: Vec<usize>,
    /// 窗口起点（**全量可见列表里的下标**）。
    window_offset: usize,
    /// 上一次算过的检索词（**用来判断查询词有没有变** ⇒ 方向键不必重算）。
    cached_query: String,
    /// 是否处于**应用锁**状态。
    locked: bool,
}

impl QuickBarSession {
    /// 用一组条目建会话。
    pub fn new(items: Vec<ItemSnapshot>) -> Self {
        let mut session = Self {
            state: crate::quickbar::QuickBarState::new(),
            items,
            normalized: Vec::new(),
            visible: Vec::new(),
            window_offset: 0,
            cached_query: String::new(),
            locked: false,
        };
        session.rebuild_normalized();
        session.recompute_visible();
        session
    }

    /// 替换语料（捕获到新内容时）。
    pub fn set_items(&mut self, items: Vec<ItemSnapshot>) {
        self.items = items;
        self.rebuild_normalized();
        self.cached_query = self.state.query().to_string();
        self.recompute_visible();
        self.window_offset = 0;
        self.state.reconcile(self.visible.len());
    }

    /// 当前语料。
    pub fn items(&self) -> &[ItemSnapshot] {
        &self.items
    }

    /// 状态机（只读）。
    pub fn state(&self) -> &crate::quickbar::QuickBarState {
        &self.state
    }

    /// 是否处于**应用锁**状态。
    pub fn is_locked(&self) -> bool {
        self.locked
    }

    /// **进入 / 退出应用锁**（应用锁契约 ID-V3-0010）。
    ///
    /// ⚠️ **锁定 = 真销毁，不是遮罩**（契约 `3.2）：
    ///   ① 销毁内存搜索索引（`normalized` 清空并归还内存）
    ///   ② 清空可见集（搜索结果与选中项一起没了）
    ///   ③ 关闭预览 / 检查器 / 动作面板
    ///   ④ 视图里**不出现任何条目**与**任何派生计数**
    /// ⚠️ **解锁后重建索引**（契约 `3.2 第 2 步：认证通过后才重建）。
    pub fn set_locked(&mut self, locked: bool) {
        if locked == self.locked {
            return;
        }
        self.locked = locked;
        if locked {
            self.normalized.clear();
            self.normalized.shrink_to_fit();
            self.visible.clear();
            self.cached_query.clear();
            self.state.reset_for_lock();
            self.window_offset = 0;
        } else {
            self.rebuild_normalized();
            self.cached_query = self.state.query().to_string();
            self.recompute_visible();
            self.state.reconcile(self.visible.len());
        }
    }

    /// **可见列表**（按搜索词过滤，**子串语义**）。
    pub fn visible_items(&self) -> Vec<&ItemSnapshot> {
        self.visible.iter().map(|i| &self.items[*i]).collect()
    }

    /// 可见列表长度（**全量**，不是窗口大小）。
    pub fn visible_len(&self) -> usize {
        self.visible.len()
    }

    /// 窗口起点。
    pub fn window_offset(&self) -> usize {
        self.window_offset
    }

    /// 设置窗口起点（**滚动时调用** ⇒ 越界会被夹住）。
    pub fn set_window_offset(&mut self, offset: usize) {
        let max = self.visible.len();
        self.window_offset = offset.min(max);
    }

    /// **把选中项滚进窗口**（键盘移动后必须调用 ⇒ 选中项永远看得见）。
    pub fn scroll_to_selection(&mut self, window_len: usize) {
        if window_len == 0 {
            return;
        }
        if let Selection::Index(i) = self.state.selection() {
            if i < self.window_offset {
                self.window_offset = i;
            } else if i >= self.window_offset + window_len {
                self.window_offset = i + 1 - window_len;
            }
        }
    }

    /// 处理一个事件（**返回要宿主执行的副作用**）。
    pub fn handle(&mut self, event: &UiEvent) -> Vec<Effect> {
        // ⚠️ **锁定态拒绝一切输入**（应用锁契约 `2：QuickBar 只留「解锁入口」）
        //   ⇒ 搜索被拒绝、选中被拒绝、预览被拒绝。
        if self.locked {
            return Vec::new();
        }
        let visible_len = self.visible.len();
        let state_effects = self.state.reduce(event, visible_len);
        let mut effects = Vec::with_capacity(state_effects.len());
        for effect in state_effects {
            match effect {
                StateEffect::CopyAt(index) => {
                    if let Some(id) = self.visible.get(index).map(|i| self.items[*i].id.clone()) {
                        effects.push(Effect::CopyToClipboard { id });
                    }
                }
                StateEffect::Dismiss => effects.push(Effect::Dismiss),
                StateEffect::FocusSearch => effects.push(Effect::FocusSearch),
            }
        }
        // ⚠️ **只有查询词真变了才重算可见集**
        //   ⇒ 方向键 / 空格 / ⌘K 都是 O(1)（10K 规模下键盘选择才不阻塞）。
        if self.state.query() != self.cached_query.as_str() {
            self.cached_query = self.state.query().to_string();
            self.recompute_visible();
        }
        self.state.reconcile(self.visible.len());
        effects
    }

    /// 当前视图（**不可变快照**，窗口大小 = `DEFAULT_WINDOW_LIMIT`）。
    pub fn view(&self) -> QuickBarView {
        self.view_windowed(self.window_offset, DEFAULT_WINDOW_LIMIT)
    }

    /// **窗口化视图**（**只物化窗口内的行** ⇒ 10K 语料下物化量恒为窗口大小）。
    ///
    /// ⚠️ **锁定态**（应用锁契约 L-1 / L-2 / L-3）：
    ///   · 不返回任何条目（`rows` 为空）
    ///   · `total_visible = None` ⇒ **不显示任何派生计数**
    ///   · `status` 为空 ⇒ 状态行也不带计数
    ///   · `query` 为空 ⇒ 搜索词都不留
    pub fn view_windowed(&self, offset: usize, limit: usize) -> QuickBarView {
        if self.locked {
            return QuickBarView {
                query: String::new(),
                rows: Vec::new(),
                total_visible: None,
                window_offset: 0,
                window_len: 0,
                selected_index: None,
                preview_open: false,
                preview: None,
                actions_open: false,
                action_query: String::new(),
                focus: self.state.focus(),
                status: String::new(),
                locked: true,
            };
        }

        let total = self.visible.len();
        let start = offset.min(total);
        let end = start.saturating_add(limit).min(total);
        let selection = self.state.selection();

        let rows: Vec<RowView> = self.visible[start..end]
            .iter()
            .enumerate()
            .map(|(offset_in_window, &item_index)| {
                let item = &self.items[item_index];
                let global = start + offset_in_window;
                RowView {
                    index: global,
                    id: item.id.clone(),
                    kind: item.kind.clone(),
                    title: item.title.clone(),
                    preview: item.preview.clone(),
                    source: item.source.clone(),
                    selected: selection == Selection::Index(global),
                }
            })
            .collect();

        let selected_index = match selection {
            Selection::None => None,
            Selection::Index(i) if i < total => Some(i),
            Selection::Index(_) => None,
        };

        // ⚠️ 预览取的是**选中项**（不在窗口内也照样能预览）
        let preview = if self.state.preview_open() {
            selected_index.and_then(|i| {
                self.visible.get(i).map(|&item_index| {
                    let item = &self.items[item_index];
                    RowView {
                        index: i,
                        id: item.id.clone(),
                        kind: item.kind.clone(),
                        title: item.title.clone(),
                        preview: item.preview.clone(),
                        source: item.source.clone(),
                        selected: true,
                    }
                })
            })
        } else {
            None
        };

        let status = format!("{} 条", total);
        QuickBarView {
            query: self.state.query().to_string(),
            rows,
            total_visible: Some(total),
            window_offset: start,
            window_len: end - start,
            selected_index,
            preview_open: self.state.preview_open(),
            preview,
            actions_open: self.state.actions_open(),
            action_query: self.state.action_query().to_string(),
            focus: self.state.focus(),
            status,
            locked: false,
        }
    }

    /// 重建归一化检索索引（**小写化只在这里做一次**）。
    fn rebuild_normalized(&mut self) {
        self.normalized = self
            .items
            .iter()
            .map(|item| NormalizedRow {
                title: item.title.to_lowercase(),
                preview: item.preview.to_lowercase(),
                source: item.source.to_lowercase(),
            })
            .collect();
    }

    /// 重算可见集（**按当前查询词过滤**）。
    fn recompute_visible(&mut self) {
        self.visible.clear();
        if self.locked {
            return;
        }
        let term = self.state.query().trim().to_lowercase();
        if term.is_empty() {
            self.visible.extend(0..self.items.len());
            return;
        }
        for (index, row) in self.normalized.iter().enumerate() {
            if row.matches(&term) {
                self.visible.push(index);
            }
        }
    }
}
