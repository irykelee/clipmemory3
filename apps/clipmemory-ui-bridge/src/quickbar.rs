//! QuickBar 状态机 —— **键盘契约的可测绑定**。
//!
//! ⚠️ **本模块是纯函数**（无 IO、无时钟、无平台调用）⇒ 键盘契约
//!   （`design/interaction.md`）可以被**完全单测** ⇒ 契约不再只是散文。
//!
//! ⚠️ **契约的原文出处**（逐条对应，勿凭记忆改）：
//!   · §2.1 —— QuickBar 是**横向召回条** ⇒ `↑↓` 与 `←→` **等效**
//!   · §2.2 —— `Enter` 是**唯一主动作**（回贴）；`Space` 预览；`⌘K` 动作面板
//!   · §2.3 —— `Esc` **多级递进**（不可逆）

/// 一个按键（**平台无关**的名字 ⇒ 两个候选的键位映射表在这里汇合）。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Key {
    /// 左方向键。
    Left,
    /// 右方向键。
    Right,
    /// 上方向键。
    Up,
    /// 下方向键。
    Down,
    /// 回车（**唯一主动作**：回贴）。
    Enter,
    /// 空格（展开 / 收起预览）。
    Space,
    /// 退出键（多级递进）。
    Escape,
    /// 退格。
    Backspace,
    /// `⌘K` / `Ctrl+K`（开关动作面板）。
    CmdK,
}

/// 焦点区域。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Focus {
    /// 搜索框。
    Search,
    /// 条目列表。
    List,
}

impl Focus {
    /// 稳定名字（写进规范化文本用）。
    pub fn as_str(self) -> &'static str {
        match self {
            Focus::Search => "search",
            Focus::List => "list",
        }
    }
}

/// 选中状态。
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Selection {
    /// **没有选中任何条目**（`Esc` 第五级的结果）。
    None,
    /// 选中了可见列表中的第 N 项（N 由 `reconcile` 保证有效）。
    Index(usize),
}

/// 状态机产生的副作用（**由宿主执行**，状态机自己不碰 IO）。
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Effect {
    /// 回贴：把该 id 的内容写回剪贴板。
    CopyToClipboard {
        /// 条目 id。
        id: String,
    },
    /// 关闭整个 QuickBar（`Esc` 递进到底）。
    Dismiss,
    /// 把焦点移到搜索框。
    FocusSearch,
}

/// 一个 UI 事件（**回调线程只造这个，不做别的** —— 总纲 §4.2 规则 4）。
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum UiEvent {
    /// 一个按键。
    Key(Key),
    /// 打进搜索框的一个字符。
    Char(char),
    /// 搜索框整体内容变化（输入控件直接给出全文时用）。
    QueryChanged(String),
    /// 直接选中第 N 项（指针点击）。
    SelectIndex(usize),
    /// 开关动作面板。
    ToggleActions,
    /// 开关预览。
    TogglePreview,
    /// 把焦点移到搜索框。
    FocusSearch,
}

/// QuickBar 状态。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct QuickBarState {
    query: String,
    selection: Selection,
    preview_open: bool,
    actions_open: bool,
    action_query: String,
    focus: Focus,
}

impl Default for QuickBarState {
    fn default() -> Self {
        Self::new()
    }
}

impl QuickBarState {
    /// 初始状态。
    ///
    /// ⚠️ 初始选中是 `Selection::Index(0)`（**乐观值**）⇒ 列表为空时
    ///   由 `reconcile` 收敛成 `Selection::None`。
    pub fn new() -> Self {
        Self {
            query: String::new(),
            selection: Selection::Index(0),
            preview_open: false,
            actions_open: false,
            action_query: String::new(),
            focus: Focus::Search,
        }
    }

    /// 当前搜索词。
    pub fn query(&self) -> &str {
        &self.query
    }

    /// 动作面板的搜索词。
    pub fn action_query(&self) -> &str {
        &self.action_query
    }

    /// 当前选中。
    pub fn selection(&self) -> Selection {
        self.selection
    }

    /// 预览是否展开。
    pub fn preview_open(&self) -> bool {
        self.preview_open
    }

    /// 动作面板是否展开。
    pub fn actions_open(&self) -> bool {
        self.actions_open
    }

    /// 当前焦点。
    pub fn focus(&self) -> Focus {
        self.focus
    }

    /// 把选中项收敛到合法范围（**列表变了之后必须调用**）。
    pub fn reconcile(&mut self, visible_len: usize) {
        if let Selection::Index(i) = self.selection {
            if visible_len == 0 {
                self.selection = Selection::None;
            } else if i >= visible_len {
                self.selection = Selection::Index(0);
            }
        }
    }

    /// 处理一个事件，返回要宿主执行的副作用。
    ///
    /// @param visible_ids 当前**可见列表**的 id（按显示顺序）—— 状态机只靠它做
    ///   「选中第几项 → 哪个 id」的映射 ⇒ 状态机**不需要知道条目的内容**。
    pub fn reduce(&mut self, event: &UiEvent, visible_ids: &[String]) -> Vec<Effect> {
        match event {
            UiEvent::Key(Key::Escape) => self.on_escape(),
            UiEvent::Key(Key::Enter) => match self.current_id(visible_ids) {
                Some(id) => vec![Effect::CopyToClipboard { id }],
                None => Vec::new(),
            },
            UiEvent::Key(Key::Space) => {
                self.preview_open = !self.preview_open;
                Vec::new()
            }
            UiEvent::Key(Key::CmdK) => {
                self.toggle_actions();
                Vec::new()
            }
            UiEvent::Key(Key::Left) | UiEvent::Key(Key::Up) => {
                self.move_selection(-1, visible_ids.len());
                Vec::new()
            }
            UiEvent::Key(Key::Right) | UiEvent::Key(Key::Down) => {
                self.move_selection(1, visible_ids.len());
                Vec::new()
            }
            UiEvent::Key(Key::Backspace) => {
                if self.actions_open {
                    self.action_query.pop();
                } else {
                    self.query.pop();
                    self.selection = Selection::Index(0);
                }
                Vec::new()
            }
            UiEvent::Char(c) => {
                if self.actions_open {
                    self.action_query.push(*c);
                } else {
                    self.query.push(*c);
                    self.selection = Selection::Index(0);
                }
                Vec::new()
            }
            UiEvent::QueryChanged(text) => {
                if self.actions_open {
                    self.action_query = text.clone();
                } else {
                    self.query = text.clone();
                    self.selection = Selection::Index(0);
                }
                Vec::new()
            }
            UiEvent::SelectIndex(i) => {
                self.selection = Selection::Index(*i);
                Vec::new()
            }
            UiEvent::ToggleActions => {
                self.toggle_actions();
                Vec::new()
            }
            UiEvent::TogglePreview => {
                self.preview_open = !self.preview_open;
                Vec::new()
            }
            UiEvent::FocusSearch => {
                self.focus = Focus::Search;
                vec![Effect::FocusSearch]
            }
        }
    }

    /// `Esc` 的**多级递进**（契约 §2.3）。
    ///
    /// ⚠️ **契约第 3 步与第 4 步在同一次按下里一起完成**
    ///   （契约原文第 3 步「清空搜索词（若搜索框非空）」、第 4 步「若搜索词非空 ⇒
    ///   恢复列表并把选中项重置为首个可见项」）。
    ///   ⇒ 若严格逐级判定，第 4 步**永远不会触发**（第 3 步已把搜索词清空）
    ///   ⇒ 第 4 步是**死条款** ⇒ 本实现把两者合并为一次按下。
    ///
    /// ⚠️ **第 6 级（本轮新增）**：五级都关完 ⇒ 关闭面板。
    ///   契约只列了 5 级，但 QuickBar 总要有关闭路径 ⇒ 新增级别**显式标注**，
    ///   不伪装成契约原文（与契约第 5 步同样的标注方式）。
    fn on_escape(&mut self) -> Vec<Effect> {
        if self.actions_open {
            self.actions_open = false;
            return Vec::new();
        }
        if self.preview_open {
            self.preview_open = false;
            return Vec::new();
        }
        if !self.query.is_empty() {
            self.query.clear();
            self.selection = Selection::Index(0);
            return Vec::new();
        }
        if matches!(self.selection, Selection::Index(_)) {
            self.selection = Selection::None;
            return Vec::new();
        }
        vec![Effect::Dismiss]
    }

    /// 开关动作面板（`⌘K`）。
    fn toggle_actions(&mut self) {
        self.actions_open = !self.actions_open;
    }

    /// 移动选中项（**回绕**，与冻结原型实测一致：
    /// `list[(index + delta + list.length) % list.length]`）。
    ///
    /// ⚠️ **未选中时的落点（本轮决策，已登记）**：原型用
    ///   `Math.max(0, list.findIndex(...))` ⇒ 找不到时 index 被钳到 0
    ///   ⇒ 再 `+1` 会落到**第 2 项**（跳过第 1 项）。
    ///   ⇒ 但**契约第 5 级的「取消选中」状态在原型里不存在** ⇒ 原型公式覆盖不到它。
    ///   ⇒ 本实现把「未选中」当作**虚拟下标 -1** ⇒ `→` 落到**第 1 项**
    ///   （与所有列表 UI 的直觉一致）⇒ **这是对原型公式的有意分歧，已登记**。
    fn move_selection(&mut self, delta: i64, len: usize) {
        if len == 0 {
            self.selection = Selection::None;
            return;
        }
        let n = len as i64;
        let current = match self.selection {
            Selection::Index(i) => i as i64,
            Selection::None => -1,
        };
        let next = ((current + delta) % n + n) % n;
        self.selection = Selection::Index(next as usize);
    }

    /// 当前选中项的 id。
    fn current_id(&self, visible_ids: &[String]) -> Option<String> {
        match self.selection {
            Selection::Index(i) => visible_ids.get(i).cloned(),
            Selection::None => None,
        }
    }
}
