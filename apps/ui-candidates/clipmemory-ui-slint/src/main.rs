//! Slint 候选 —— QuickBar 骨架（阶段 1 B 线第 3 步）。
//!
//! ## 它证明什么
//!
//! 1. **同一条链路**：命令 → **单写者** → 不可变快照 → 会话 → 视图 → 本候选的渲染结构。
//!    （这条链路与 Tauri 候选**逐字相同** ⇒ 「同一条链路」不是口号。）
//! 2. **同一套令牌**：颜色**只**来自 `design/tokens.css`（Rust 侧解析后注入）
//!    ⇒ 本文件**不含任何十六进制颜色**。
//! 3. **同一份键盘契约**：事件序列与状态机都在 bridge 里（候选只负责「把事件送进去」）。
//!
//! ## 两种运行模式
//!
//! · `--dump`：跑一遍标准序列，把**本候选自己的渲染结构**导出成规范化文本
//!   （**不需要显示器** ⇒ CI 可跑）。
//! · 无参：起真实窗口。

use std::path::PathBuf;

use clipmemory_ui_bridge::{
    escape, sentinel_ingest_items, standard_trace, Command, Effect, Focus, InMemoryStore, Query,
    QueryResult, QuickBarSession, QuickBarView, SerialWriter, TokenSet, TokenTheme,
};

slint::include_modules!();

// ── 令牌 ───────────────────────────────────────────────────────────────────

fn tokens_path() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../..")
        .join("design/tokens.css")
}

fn load_tokens() -> TokenSet {
    let path = tokens_path();
    let css = std::fs::read_to_string(&path).expect("读不到 design/tokens.css");
    TokenSet::parse(&css).expect("令牌解析失败")
}

fn parse_color(value: &str) -> slint::Color {
    let hex = value.trim().trim_start_matches('#');
    let byte = |slice: &str| u8::from_str_radix(slice, 16).unwrap_or(0);
    slint::Color::from_rgb_u8(byte(&hex[0..2]), byte(&hex[2..4]), byte(&hex[4..6]))
}

fn apply_tokens(ui: &QuickBarWindow, tokens: &TokenSet) {
    let theme = TokenTheme::Light;
    let pick =
        |name: &str| -> slint::Color { parse_color(tokens.get(theme, name).unwrap_or_default()) };
    ui.set_surface_base(pick("--surface-base"));
    ui.set_surface_raised(pick("--surface-raised"));
    ui.set_surface_overlay(pick("--surface-overlay"));
    ui.set_content_primary(pick("--content-primary"));
    ui.set_content_secondary(pick("--content-secondary"));
    ui.set_line_border(pick("--line-border"));
    ui.set_accent_primary(pick("--accent-primary"));
    ui.set_font_sans(tokens.get(theme, "--font-sans").unwrap_or_default().into());
}

// ── 本候选自己的渲染结构 ──────────────────────────────────────────────────
//
// ⚠️ **刻意不直接用 bridge 的 QuickBarView**：
//   这一层是「**本候选怎么把视图映射成自己的东西**」⇒ 它的差异**正是要对比的东西**。

// ⚠️ **刻意不复制 `RowView.preview`**（每行的内容预览）：
//   · bridge 提供了它，但**两个候选的行渲染都没展示它**
//     （Tauri 侧的 `render.js` 同样只画 kind / source / title）
//   ⇒ 只在**一侧**加这个展示点会造成「候选信息不对称」⇒ 本轮**两边都不加**
//   ⇒ 登记为待办：行预览该不该展示，交给 G1-2 的并排样稿决定。
#[derive(Debug, Clone)]
struct SlintRow {
    id: String,
    kind: String,
    title: String,
    source: String,
    selected: bool,
}

#[derive(Debug, Clone)]
struct SlintView {
    query: String,
    actions_open: bool,
    preview_open: bool,
    focus: Focus,
    rows: Vec<SlintRow>,
    preview: Option<(String, String)>,
    status: String,
}

impl SlintView {
    fn from_view(view: &QuickBarView) -> Self {
        Self {
            query: view.query.clone(),
            actions_open: view.actions_open,
            preview_open: view.preview_open,
            focus: view.focus,
            rows: view
                .rows
                .iter()
                .map(|row| SlintRow {
                    id: row.id.clone(),
                    kind: row.kind.clone(),
                    title: row.title.clone(),
                    source: row.source.clone(),
                    selected: row.selected,
                })
                .collect(),
            preview: view
                .preview
                .as_ref()
                .map(|p| (p.id.clone(), p.title.clone())),
            status: view.status.clone(),
        }
    }

    /// **规范化文本**（对比契约）。
    ///
    /// ⚠️ 转义用 bridge 的 `escape`（**对比契约的一部分**，共用）
    ///   ⇒ 差异只能来自**本候选的映射**，不会来自转义实现不同。
    fn canonical_text(&self) -> String {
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
            Some((id, title)) => {
                out.push_str("preview_id=");
                out.push_str(&escape(id));
                out.push('\n');
                out.push_str("preview_title=");
                out.push_str(&escape(title));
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

    /// 行文本（**预渲染** ⇒ 避开 Slint 1.12 的模型构造 API ⇒ 已登记的取舍）。
    fn rows_text(&self) -> String {
        self.rows
            .iter()
            .map(|row| {
                format!(
                    "{}{} · {} · {}",
                    if row.selected { "▸ " } else { "  " },
                    row.kind,
                    row.title,
                    row.source
                )
            })
            .collect::<Vec<_>>()
            .join("\n")
    }

    /// 当前选中项的标题（空串 = 没选中）。
    fn selected_title(&self) -> String {
        self.rows
            .iter()
            .find(|row| row.selected)
            .map(|row| row.title.clone())
            .unwrap_or_default()
    }
}

// ── 同一条链路（两个候选逐字相同）─────────────────────────────────────────

fn build_chain(tokens: TokenSet) -> QuickBarSession {
    let writer = SerialWriter::spawn(InMemoryStore::new(), tokens);
    for item in sentinel_ingest_items() {
        writer
            .submit(Command::Ingest { item })
            .expect("哨兵入库失败");
    }
    let snapshot = match writer
        .query(Query::List {
            limit: 100,
            offset: 0,
        })
        .expect("查询失败")
    {
        QueryResult::List(list) => list,
        other => panic!("期望列表快照，实际：{other:?}"),
    };
    QuickBarSession::new(snapshot.items)
}

fn run_trace(session: &mut QuickBarSession) {
    for event in standard_trace() {
        for effect in session.handle(&event) {
            if let Effect::CopyToClipboard { id } = effect {
                eprintln!("[slint] 回贴 {id}");
            }
        }
    }
}

/// **终态会话**（`--dump` / `--canonical` / `--dump-json` / `--gui` **四条路径共用**）。
///
/// ⚠️ **为什么必须是同一个函数**（第三十五轮**截图比对**抓到的真 bug）：
///   修复前本候选的 GUI 跑整条 trace（停在终态），而 Tauri 候选的 GUI **没跑**
///   ⇒ 两个窗口**状态不同**（选中项落在不同行）⇒ G1-2 的并排样稿会拿两个状态比
///   ⇒ 而规范化文本比对**抓不到**（它比的是 dump 路径，不是 GUI 路径）
///   ⇒ 现在两边都用「**一个函数**」产生状态 ⇒ GUI 与 dump **不可能再分家**。
fn terminal_session(tokens: TokenSet) -> QuickBarSession {
    let mut session = build_chain(tokens);
    run_trace(&mut session);
    session
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    // ⚠️ **未知参数必须响亮地失败**（不能落进 GUI 模式挂死）
    //   ⇒ 第一版没加这个，导致对比脚本传了本候选不认识的参数时**进程挂住**
    //   ⇒ 现在：未知参数 ⇒ usage + 退出码 2。
    const KNOWN: [&str; 6] = [
        "--dump",
        "--canonical",
        "--dump-json",
        "--tokens",
        "--gui",
        "--help",
    ];
    for arg in &args {
        if !KNOWN.contains(&arg.as_str()) {
            eprintln!(
                "未知参数 {arg}；用法：clipmem-slint [--dump | --canonical | --dump-json | --tokens | --gui]"
            );
            std::process::exit(2);
        }
    }
    if args.iter().any(|a| a == "--help") {
        println!("用法：clipmem-slint [--dump | --canonical | --dump-json | --tokens | --gui]");
        return;
    }

    let tokens = load_tokens();

    if args.iter().any(|a| a == "--tokens") {
        // 令牌清单（name=value 每行）⇒ 守卫脚本拿它与 tokens.css 现解析的值比对
        for name in tokens.names() {
            let value = tokens.get(TokenTheme::Light, name).unwrap_or_default();
            println!("{name}={value}");
        }
        return;
    }

    if args.iter().any(|a| a == "--dump" || a == "--canonical") {
        // ⚠️ `--dump` 与 `--canonical` **同义**（两个候选认**同一组**模式名 ⇒ 形状一致）
        let session = terminal_session(tokens);
        let model = SlintView::from_view(&session.view());
        print!("{}", model.canonical_text());
        return;
    }

    if args.iter().any(|a| a == "--dump-json") {
        // 视图 JSON（bridge 的 `to_json`）⇒ 对比脚本用它比**状态层**（规范化文本比的是**渲染层**）
        let session = terminal_session(tokens);
        println!("{}", session.view().to_json());
        return;
    }

    if !args.iter().any(|a| a == "--gui") {
        eprintln!("未指定模式：加 --gui 起窗口 / --dump 输出规范化文本 / --tokens 输出令牌");
        std::process::exit(2);
    }

    let ui = QuickBarWindow::new().expect("创建 Slint 窗口失败");
    apply_tokens(&ui, &tokens);
    // ⚠️ **必须走 `terminal_session`**（与 `--dump` / `--canonical` / `--dump-json` 同一条路径）
    //   ⇒ 窗口停在**轨迹终态**，与 Tauri 候选的 GUI **同一个状态**
    //   ⇒ 否则并排样稿会拿两个状态比（第三十五轮**截图比对**抓到的真 bug）
    let session = terminal_session(tokens);
    let model = SlintView::from_view(&session.view());
    ui.set_rows_text(model.rows_text().into());
    ui.set_selected_title(model.selected_title().into());
    ui.set_query(model.query.clone().into());
    ui.set_preview_open(model.preview_open);
    ui.set_status(model.status.clone().into());
    ui.run().expect("Slint 事件循环失败");
}
