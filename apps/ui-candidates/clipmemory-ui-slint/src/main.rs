//! Slint 候选 —— QuickBar（阶段 1 B 线第 3 步的空壳 + 第 4 步的 G1-2 硬门前置）。
//!
//! ## 它证明什么
//!
//! 1. **同一条链路**：命令 → **单写者** → 不可变快照 → 会话 → 视图 → 本候选的渲染结构。
//!    （这条链路与 Tauri 候选**逐字相同** ⇒ 「同一条链路」不是口号。）
//! 2. **同一套令牌**：颜色**只**来自 `design/tokens.css`（Rust 侧解析后注入）
//!    ⇒ 本文件**不含任何十六进制颜色**。
//! 3. **同一份键盘契约**：事件序列与状态机都在 bridge 里（候选只负责「把事件送进去」）。
//!
//! ## 第三十六轮新增（G1-2 硬门前置）
//!
//! · **窗口化**：模型里只装**窗口内的行** ⇒ 10K 语料下只创建窗口大小个 item。
//! · **键位接线**：`FocusScope` / `TextInput` 的 `key-pressed` → 平台无关事件名 → bridge。
//! · **IME**：查询框用 `TextInput`（`preedit-text` 由平台处理组合态）⇒ 提交走 `edited`。
//! · **深浅色 / 动态字体 / 减少动态效果**：`--theme` / `--font-scale` / `--reduce-motion`。
//! · **锁定态**：`--locked` ⇒ 不渲染条目、不显示计数（应用锁契约 L-1 / L-2）。
//! · **离屏渲染**：`--render-frame` ⇒ 视觉回归基线的**像素来源**（不依赖图形会话）。

use std::path::PathBuf;
use std::rc::Rc;

use clipmemory_ui_bridge::{
    bench, corpus_items, escape, sentinel_ingest_items, standard_trace, Command, Effect, Focus,
    InMemoryStore, Key, Query, QueryResult, QuickBarSession, QuickBarView, SerialWriter, TokenSet,
    TokenTheme, UiEvent, DEFAULT_WINDOW_LIMIT,
};
use slint::{ComponentHandle, ModelRc, SharedString, VecModel};

slint::include_modules!();

/// 卡片宽（**像素**）—— 横向 strip 的窗口化算 offset 要用。
///
/// 第三十八轮（C 项）：行形态从「纵向 list」改成「**横向卡片 strip**」
///   ⇒ 窗口化的 offset 单位从「行高」变成「**卡步距**」。
const CARD_WIDTH_PX: f32 = 200.0;
/// 卡片**间距**（**像素**）—— 与 Tauri 候选的 flex gap 同值 ⇒ 两个候选同款。
const CARD_GAP_PX: f32 = 8.0;
/// 卡片**步距**（卡宽 + 间距）—— 横向排布与滚动换算**都**用它。
const CARD_PITCH_PX: f32 = CARD_WIDTH_PX + CARD_GAP_PX;
/// 卡片 meta 行（类型·来源）的字号比例（相对 BASE_FONT_PX）—— 跟着 --font-scale 走。
const META_FONT_RATIO: f32 = 11.0 / 13.0;
/// 默认字号（**令牌无关**：字号缩放作用在它上面）。
const BASE_FONT_PX: f32 = 13.0;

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

fn apply_tokens(ui: &QuickBarWindow, tokens: &TokenSet, theme: TokenTheme) {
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
//
// ⚠️ **刻意不复制 `RowView.preview`**（每行的内容预览）：
//   两个候选的行渲染都没展示它 ⇒ 只在**一侧**加会造成「候选信息不对称」
//   ⇒ 两边都不加 ⇒ 登记为待办：行预览该不该展示，交给 G1-2 的并排样稿决定。
#[derive(Debug, Clone)]
struct SlintRow {
    index: usize,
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
    preview: Option<(String, String, String)>,
    status: String,
    total_visible: Option<usize>,
    window_offset: usize,
    window_len: usize,
    locked: bool,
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
                    index: row.index,
                    id: row.id.clone(),
                    kind: row.kind.clone(),
                    title: row.title.clone(),
                    source: row.source.clone(),
                    selected: row.selected,
                })
                .collect(),
            // 第三十八轮（A 项）：预览**内容**（RowView.preview）也要带过来
            preview: view
                .preview
                .as_ref()
                .map(|p| (p.id.clone(), p.title.clone(), p.preview.clone())),
            status: view.status.clone(),
            total_visible: view.total_visible,
            window_offset: view.window_offset,
            window_len: view.window_len,
            locked: view.locked,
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
        for (index, row) in self.rows.iter().enumerate() {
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
            let _ = index;
        }
        match &self.preview {
            Some((id, title, preview)) => {
                out.push_str("preview_id=");
                out.push_str(&escape(id));
                out.push('\n');
                out.push_str("preview_title=");
                out.push_str(&escape(title));
                out.push('\n');
                // 第三十八轮（A 项）：面板内容（选中项的内容预览）
                out.push_str("preview_preview=");
                out.push_str(&escape(preview));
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

    /// 卡片 meta 文本（**本候选自己的行渲染**：类型 + 来源）。
    ///
    /// 第三十八轮（C 项）：横向卡片 ⇒ 标题**单独一段**（原样，不加任何标记）
    ///   ⇒ 选中态由**卡片边框**表示（不再塞进文本里）
    ///   ⇒ 标题原样进对比契约（不能带标记前缀）。
    fn meta_text(&self, row: &SlintRow) -> String {
        format!("{} · {}", row.kind, row.source)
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

/// **10K 语料的会话**（硬门 2 的输入）。
///
/// ⚠️ 语料**直接注入会话边界**（与 bridge 的 bench 同口径）
///   ⇒ 测的是「检索与渲染」，不是存储的插入算法。
fn build_corpus_session(count: usize) -> QuickBarSession {
    QuickBarSession::new(corpus_items(count))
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
///   ⇒ 现在：两边都用「**一个函数**」产生状态 ⇒ GUI 与 dump **不可能再分家**。
fn terminal_session(tokens: TokenSet) -> QuickBarSession {
    let mut session = build_chain(tokens);
    run_trace(&mut session);
    session
}

/// **强制打开就地预览**（第三十八轮 A 项新增的参数）—— 让「预览打开态」也能被机器比对。
///
/// ⚠️ **为什么需要它**：标准 trace 的终态是**预览已关**（Esc 递进把它关掉了）
///   ⇒ 只比终态的话，新增的 preview_preview 那行**永远是 -** ⇒ 判据没有牙齿。
fn open_preview(session: &mut QuickBarSession) {
    // ⚠️ **Space 在 bridge 侧不产生任何 effect**（只有状态副作用：预览展开）
    //   ⇒ 这里只取状态；**不要**去 match effect（那个分支永远进不去 ⇒ 死代码）
    let _ = session.handle(&UiEvent::Key(Key::Space));
}

// ── 平台无关事件名 → bridge 事件 ─────────────────────────────────────────
//
// ⚠️ **两个候选用**同一套**名字**（Tauri 侧的 `keyName` 同名）
//   ⇒ 键位映射表只在 bridge 汇合一次 ⇒ 候选之间不可能跑出不同的按键语义。
fn event_from_name(name: &str) -> Option<UiEvent> {
    match name {
        "Left" => Some(UiEvent::Key(Key::Left)),
        "Right" => Some(UiEvent::Key(Key::Right)),
        "Up" => Some(UiEvent::Key(Key::Up)),
        "Down" => Some(UiEvent::Key(Key::Down)),
        "Enter" => Some(UiEvent::Key(Key::Enter)),
        "Space" => Some(UiEvent::Key(Key::Space)),
        "Escape" => Some(UiEvent::Key(Key::Escape)),
        "Backspace" => Some(UiEvent::Key(Key::Backspace)),
        "Meta:k" | "Meta:K" => Some(UiEvent::Key(Key::CmdK)),
        other => {
            // 其它带 ⌘ 的组合键**不认**（契约里没定义的组合不得自己发明）。
            let _ = other;
            None
        }
    }
}

/// 把窗口刷新到界面上（**只物化窗口内的行** ⇒ 虚拟化）。
fn refresh(ui: &QuickBarWindow, session: &mut QuickBarSession, window_limit: usize) {
    let view = session.view_windowed(session.window_offset(), window_limit);
    let model_view = SlintView::from_view(&view);

    // ⚠️ **只把窗口内的行进模型**（10K 语料下物化量 = 窗口大小）
    // 第三十八轮（C 项）：横向卡片 ⇒ **三个并行模型**（长度一致、按下标对齐）
    let metas: Vec<SharedString> = model_view
        .rows
        .iter()
        .map(|row| SharedString::from(model_view.meta_text(row)))
        .collect();
    let titles: Vec<SharedString> = model_view
        .rows
        .iter()
        .map(|row| SharedString::from(row.title.clone()))
        .collect();
    let selecteds: Vec<bool> = model_view.rows.iter().map(|row| row.selected).collect();
    ui.set_row_metas(ModelRc::from(Rc::new(VecModel::from(metas))));
    ui.set_row_titles(ModelRc::from(Rc::new(VecModel::from(titles))));
    ui.set_row_selecteds(ModelRc::from(Rc::new(VecModel::from(selecteds))));

    ui.set_query(view.query.clone().into());
    ui.set_preview_open(view.preview_open);
    ui.set_preview_title(
        view.preview
            .as_ref()
            .map(|p| p.title.clone())
            .unwrap_or_default()
            .into(),
    );
    // 第三十八轮（A 项）：就地预览面板的**内容**
    ui.set_preview_content(
        view.preview
            .as_ref()
            .map(|p| p.preview.clone())
            .unwrap_or_default()
            .into(),
    );
    ui.set_status(view.status.clone().into());
    ui.set_locked(view.locked);
    // ⚠️ **只注入卡宽与间距**：步距由 .slint 按「卡宽 + 间距」现算
    //   ⇒ 改间距**不会**与步距脱节（把步距写死是个不一致的陷阱）
    ui.set_card_width(CARD_WIDTH_PX);
    ui.set_card_gap(CARD_GAP_PX);
    // ⚠️ **卡片绝对定位**：偏移 = 窗口起点 × 步距
        // ⚠️ **滚动位置与 Tauri 候选同口径**（scrollLeft = windowOffset × 步距）
    ui.set_scroll_x((view.window_offset as f32) * CARD_PITCH_PX);
}

/// **接线三个 UI 回调**（GUI 模式与 `--auto-keys` 模式**共用** ⇒ 测的是同一条路径）。
fn wire_callbacks(
    ui: &QuickBarWindow,
    session: Rc<std::cell::RefCell<QuickBarSession>>,
    window_limit: usize,
) {
    // ⚠️ **键位接线**：.slint 侧只给「平台无关的名字」⇒ 映射表在 bridge 汇合
    //   ⇒ 三个回调共享同一份会话 ⇒ 用 Rc<RefCell<>>（**UI 线程内，无并发**）。
    {
        let ui_weak = ui.as_weak();
        let session = session.clone();
        ui.on_key_event(move |name| {
            let Some(ui) = ui_weak.upgrade() else {
                return;
            };
            let Some(event) = event_from_name(&name) else {
                return;
            };
            let mut session = session.borrow_mut();
            for effect in session.handle(&event) {
                if let Effect::CopyToClipboard { id } = effect {
                    eprintln!("[slint] 回贴 {id}");
                }
            }
            session.scroll_to_selection(window_limit);
            refresh(&ui, &mut session, window_limit);
        });
    }

    // —— IME / 文本编辑 → QueryChanged ——
    {
        let ui_weak = ui.as_weak();
        let session = session.clone();
        ui.on_query_changed(move |text| {
            let Some(ui) = ui_weak.upgrade() else {
                return;
            };
            let mut session = session.borrow_mut();
            session.handle(&UiEvent::QueryChanged(text.to_string()));
            refresh(&ui, &mut session, window_limit);
        });
    }

    // ⚠️ **第三十八轮**：滚动回调已删除（**不是漏了，是它已经没人触发**）
    //   ⇒ 原先它绑在 Flickable 的 viewport-x 变化上；本轮把横向 strip 改成
    //     **手动平移**（内容层 x = -scroll-x）⇒ Flickable 整个移除 ⇒ 无人触发
    //   ⇒ 保留会是死代码，而且会让人误以为「鼠标滚轮能滚」
    //   ⇒ **键盘滚动仍然可用**：按键 → bridge 的 scroll_to_selection → 窗口起点变
    //     → scroll-x 变 → 内容层平移（见 refresh()）
}

/// **离屏渲染平台**（视觉回归基线的像素来源，**不依赖图形会话**）。
struct OffscreenPlatform {
    window: Rc<slint::platform::software_renderer::MinimalSoftwareWindow>,
}

impl slint::platform::Platform for OffscreenPlatform {
    fn create_window_adapter(
        &self,
    ) -> Result<Rc<dyn slint::platform::WindowAdapter>, slint::platform::PlatformError> {
        Ok(self.window.clone())
    }
    fn run_event_loop(&self) -> Result<(), slint::platform::PlatformError> {
        Ok(())
    }
}

/// 写一张 **PPM**（P6）⇒ Python 侧转 PNG（⇒ 基线与像素差分在 Python 里做）。
fn write_ppm(path: &str, width: u32, height: u32, pixels: &[u8]) -> std::io::Result<()> {
    let mut out = Vec::with_capacity(pixels.len() + 32);
    out.extend_from_slice(format!("P6\n{width} {height}\n255\n").as_bytes());
    out.extend_from_slice(pixels);
    std::fs::write(path, out)
}

// ── 主程序 ─────────────────────────────────────────────────────────────────

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();

    // ⚠️ **未知参数必须响亮地失败**（不能落进 GUI 模式挂死）
    const KNOWN: [&str; 17] = [
        "--dump",
        "--preview-open",
        "--canonical",
        "--dump-json",
        "--tokens",
        "--gui",
        "--bench",
        "--auto-keys",
        "--help",
        "--theme",
        "--font-scale",
        "--reduce-motion",
        "--locked",
        "--corpus",
        "--window-limit",
        "--window-offset",
        "--render-frame",
    ];
    let mut index = 0usize;
    while index < args.len() {
        let arg = &args[index];
        if !KNOWN.contains(&arg.as_str()) {
            eprintln!("未知参数 {arg}；用法：clipmem-slint [--dump | --canonical | --dump-json | --tokens | --bench | --gui]");
            std::process::exit(2);
        }
        // 带值的参数跳过它的值
        if matches!(
            arg.as_str(),
            "--theme"
                | "--font-scale"
                | "--corpus"
                | "--window-limit"
                | "--window-offset"
                | "--render-frame"
        ) {
            index += 1;
            if index >= args.len() {
                eprintln!("参数 {arg} 缺值");
                std::process::exit(2);
            }
        }
        index += 1;
    }
    if args.iter().any(|a| a == "--help") {
        println!("用法：clipmem-slint [--dump | --canonical | --dump-json | --tokens | --bench | --gui] [--preview-open] [--theme light|dark] [--font-scale N] [--reduce-motion] [--locked] [--corpus N] [--window-limit N] [--window-offset N] [--render-frame PATH]");
        return;
    }

    // —— 选项 ——
    let theme = if let Some(pos) = args.iter().position(|a| a == "--theme") {
        match args.get(pos + 1).map(String::as_str) {
            Some("dark") => TokenTheme::Dark,
            Some("light") => TokenTheme::Light,
            other => {
                eprintln!("--theme 只接受 light|dark，实际：{other:?}");
                std::process::exit(2);
            }
        }
    } else {
        TokenTheme::Light
    };
    let font_scale: f32 = args
        .iter()
        .position(|a| a == "--font-scale")
        .and_then(|pos| args.get(pos + 1))
        .and_then(|v| v.parse::<f32>().ok())
        .unwrap_or(1.0);
    let reduce_motion = args.iter().any(|a| a == "--reduce-motion");
    // ⚠️ **第三十八轮（A 项）**：强制「就地预览打开」的 dump 状态
    //   ⇒ 新增的 preview_preview 契约行在这个状态下**才有内容**（否则永远是 -）
    let preview_open = args.iter().any(|a| a == "--preview-open");
    let locked = args.iter().any(|a| a == "--locked");
    let corpus: Option<usize> = args
        .iter()
        .position(|a| a == "--corpus")
        .and_then(|pos| args.get(pos + 1))
        .and_then(|v| v.parse::<usize>().ok());
    let window_limit: usize = args
        .iter()
        .position(|a| a == "--window-limit")
        .and_then(|pos| args.get(pos + 1))
        .and_then(|v| v.parse::<usize>().ok())
        .unwrap_or(DEFAULT_WINDOW_LIMIT);
    let window_offset: usize = args
        .iter()
        .position(|a| a == "--window-offset")
        .and_then(|pos| args.get(pos + 1))
        .and_then(|v| v.parse::<usize>().ok())
        .unwrap_or(0);
    let frame_out: Option<String> = args
        .iter()
        .position(|a| a == "--render-frame")
        .and_then(|pos| args.get(pos + 1))
        .cloned();

    let tokens = load_tokens();

    // —— 令牌清单 ——
    if args.iter().any(|a| a == "--tokens") {
        for name in tokens.names() {
            let value = tokens.get(theme, name).unwrap_or_default();
            println!("{name}={value}");
        }
        return;
    }

    // —— 基准（硬门 2 的候选侧数字）——
    if args.iter().any(|a| a == "--bench") {
        let size = corpus.unwrap_or(10_000);
        let session = build_corpus_session(size);
        let report = bench::run(size, 200, window_limit);

        // 候选自己的「渲染结构构建耗时」：只把窗口内的行进模型
        let mut render_samples: Vec<f64> = Vec::with_capacity(200);
        for _ in 0..200 {
            let view = session.view_windowed(session.window_offset(), window_limit);
            let model_view = SlintView::from_view(&view);
            let start = std::time::Instant::now();
            // ⚠️ **口径必须与 refresh() 一致**（三个并行模型）⇒ 否则这个数字
            //   **不再代表真实渲染路径**的成本（本轮 C 项把行形态改成了三段卡片）
            let metas: Vec<SharedString> = model_view
                .rows
                .iter()
                .map(|row| SharedString::from(model_view.meta_text(row)))
                .collect();
            let titles: Vec<SharedString> = model_view
                .rows
                .iter()
                .map(|row| SharedString::from(row.title.clone()))
                .collect();
            let selecteds: Vec<bool> = model_view.rows.iter().map(|row| row.selected).collect();
            let _ = ModelRc::from(Rc::new(VecModel::from(metas)));
            let _ = ModelRc::from(Rc::new(VecModel::from(titles)));
            let _ = ModelRc::from(Rc::new(VecModel::from(selecteds)));
            render_samples.push(start.elapsed().as_secs_f64() * 1000.0);
        }
        let mut sorted = render_samples.clone();
        sorted.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
        let render_p95 =
            sorted[((0.95 * sorted.len() as f64).ceil() as usize).clamp(1, sorted.len()) - 1];

        let view = session.view_windowed(session.window_offset(), window_limit);
        println!(
            "{{\"candidate\":\"slint\",\"corpus_size\":{},\"window_limit\":{},\"iterations\":{},\"search_p95_ms\":{:.4},\"selection_p95_ms\":{:.4},\"view_build_p95_ms\":{:.4},\"render_build_p95_ms\":{:.4},\"materialized_rows\":{},\"total_visible\":{}}}",
            report.corpus_size,
            report.window_limit,
            report.iterations,
            report.search_p95_ms,
            report.selection_p95_ms,
            report.view_build_p95_ms,
            render_p95,
            view.rows.len(),
            view.total_visible.unwrap_or(0)
        );
        return;
    }

    // —— 视图 JSON / 规范化文本 ——
    if args.iter().any(|a| a == "--dump-json") {
        let mut session = match corpus {
            Some(size) => build_corpus_session(size),
            None => terminal_session(tokens.clone()),
        };
        if locked {
            session.set_locked(true);
        }
        if preview_open {
            open_preview(&mut session);
        }
        println!(
            "{}",
            session.view_windowed(window_offset, window_limit).to_json()
        );
        return;
    }

    if args.iter().any(|a| a == "--dump" || a == "--canonical") {
        let mut session = match corpus {
            Some(size) => build_corpus_session(size),
            None => terminal_session(tokens.clone()),
        };
        if locked {
            session.set_locked(true);
        }
        if preview_open {
            open_preview(&mut session);
        }
        let model = SlintView::from_view(&session.view_windowed(window_offset, window_limit));
        print!("{}", model.canonical_text());
        return;
    }

    // —— 离屏渲染一帧（视觉回归基线）——
    if let Some(path) = frame_out {
        // ⚠️ **离屏模式要先装平台再建窗口** ⇒ 这里重新建一份会话与窗口
        let mut session = match corpus {
            Some(size) => build_corpus_session(size),
            None => terminal_session(tokens.clone()),
        };
        if locked {
            session.set_locked(true);
        }
        // ⚠️ **第三十八轮（A 项）**：离屏帧也要能强制「就地预览打开」
        //   ⇒ 否则视觉基线画的不是应用的样子（预览默认是关的）
        if preview_open {
            open_preview(&mut session);
        }
        let view = session.view_windowed(window_offset, window_limit);
        let model_view = SlintView::from_view(&view);
        // 第三十八轮（C 项）：横向卡片 ⇒ **三个并行模型**（与 refresh() 同一条路径）
        let metas: Vec<SharedString> = model_view
            .rows
            .iter()
            .map(|row| SharedString::from(model_view.meta_text(row)))
            .collect();
        let titles: Vec<SharedString> = model_view
            .rows
            .iter()
            .map(|row| SharedString::from(row.title.clone()))
            .collect();
        let selecteds: Vec<bool> = model_view.rows.iter().map(|row| row.selected).collect();
        let meta_model: VecModel<SharedString> = VecModel::from(metas);
        let title_model: VecModel<SharedString> = VecModel::from(titles);
        let selected_model: VecModel<bool> = VecModel::from(selecteds);

        let backend: Rc<slint::platform::software_renderer::MinimalSoftwareWindow> =
            slint::platform::software_renderer::MinimalSoftwareWindow::new(
                slint::platform::software_renderer::RepaintBufferType::NewBuffer,
            );
        slint::platform::set_platform(Box::new(OffscreenPlatform {
            window: backend.clone(),
        }))
        .expect("装离屏平台失败");

        let ui = QuickBarWindow::new().expect("创建 Slint 窗口失败");
        apply_tokens(&ui, &tokens, theme);
        ui.set_font_size(BASE_FONT_PX * font_scale);
        ui.set_font_size_meta(BASE_FONT_PX * font_scale * META_FONT_RATIO);
        ui.set_reduce_motion(reduce_motion);
        ui.set_row_metas(ModelRc::from(Rc::new(meta_model)));
        ui.set_row_titles(ModelRc::from(Rc::new(title_model)));
        ui.set_row_selecteds(ModelRc::from(Rc::new(selected_model)));
        ui.set_query(view.query.clone().into());
        ui.set_status(view.status.clone().into());
        ui.set_locked(view.locked);
        // ⚠️ **第三十八轮（A 项 + C 项）**：离屏帧也必须和真 GUI **同一状态**
        //   ⇒ 预览开合 + 预览内容 + 横向坐标都要给（否则基线画的不是应用的样子）
        ui.set_preview_open(view.preview_open);
        ui.set_preview_title(
            view.preview
                .as_ref()
                .map(|p| p.title.clone())
                .unwrap_or_default()
                .into(),
        );
        ui.set_preview_content(
            view.preview
                .as_ref()
                .map(|p| p.preview.clone())
                .unwrap_or_default()
                .into(),
        );
        ui.set_card_width(CARD_WIDTH_PX);
        ui.set_card_gap(CARD_GAP_PX);
        ui.set_scroll_x((view.window_offset as f32) * CARD_PITCH_PX);
        backend.set_size(slint::LogicalSize::new(720.0, 320.0));
        let _ = ui.show();
        ui.window().request_redraw();

        let (w, h) = (720usize, 320usize);
        let mut buffer = vec![slint::platform::software_renderer::Rgb565Pixel(0u16); w * h];
        backend.draw_if_needed(|renderer| {
            renderer.render(&mut buffer, w);
        });
        let mut rgb = Vec::with_capacity(w * h * 3);
        for pixel in &buffer {
            let v = pixel.0;
            // ⚠️ **必须用 u32 算**（u8 * 255 会溢出 ⇒ 第一版真的 panic 了）
            rgb.push((((v >> 11) & 0x1f) as u32 * 255 / 31).min(255) as u8);
            rgb.push((((v >> 5) & 0x3f) as u32 * 255 / 63).min(255) as u8);
            rgb.push(((v & 0x1f) as u32 * 255 / 31).min(255) as u8);
        }
        write_ppm(&path, w as u32, h as u32, &rgb).expect("写 PPM 失败");
        eprintln!("[slint] 已离屏渲染 → {path}");
        return;
    }

    // —— **键盘自动化**（**真事件派发** ⇒ 测的是 .slint 的接线本身）——
    if args.iter().any(|a| a == "--auto-keys") {
        use slint::platform::software_renderer::{MinimalSoftwareWindow, RepaintBufferType};
        use slint::platform::WindowEvent;

        let backend: Rc<MinimalSoftwareWindow> =
            MinimalSoftwareWindow::new(RepaintBufferType::NewBuffer);
        slint::platform::set_platform(Box::new(OffscreenPlatform {
            window: backend.clone(),
        }))
        .expect("装离屏平台失败");

        let ui = QuickBarWindow::new().expect("创建 Slint 窗口失败");
        apply_tokens(&ui, &tokens, theme);
        let session = Rc::new(std::cell::RefCell::new(terminal_session(tokens.clone())));
        refresh(&ui, &mut session.borrow_mut(), window_limit);
        wire_callbacks(&ui, session.clone(), window_limit);
        backend.set_size(slint::LogicalSize::new(720.0, 320.0));
        let _ = ui.show();

        // ⚠️ **派发真事件**（不是直接调 Rust 处理函数）
        //   ⇒ 走 .slint 的 key-pressed ⇒ 走 bridge ⇒ 走状态机
        for _ in 0..2 {
            ui.window().dispatch_event(WindowEvent::KeyPressed {
                text: slint::platform::Key::RightArrow.into(),
            });
        }
        let view = session.borrow().view_windowed(window_offset, window_limit);
        let model = SlintView::from_view(&view);
        print!("{}", model.canonical_text());
        return;
    }

    if !args.iter().any(|a| a == "--gui") {
        eprintln!("未指定模式：加 --gui 起窗口 / --dump 输出规范化文本 / --tokens 输出令牌 / --bench 输出基准");
        std::process::exit(2);
    }

    // —— GUI ——
    let mut session = match corpus {
        Some(size) => build_corpus_session(size),
        None => terminal_session(tokens.clone()),
    };
    if locked {
        session.set_locked(true);
    }
    session.set_window_offset(window_offset);
    // ⚠️ **第三十八轮（A 项）**：GUI 路径也要认 --preview-open
    //   ⇒ 否则用户启动窗口后**看不到就地预览面板**（预览默认是关的）
    if preview_open {
        open_preview(&mut session);
    }

    let ui = QuickBarWindow::new().expect("创建 Slint 窗口失败");
    apply_tokens(&ui, &tokens, theme);
    ui.set_font_size(BASE_FONT_PX * font_scale);
    ui.set_font_size_meta(BASE_FONT_PX * font_scale * META_FONT_RATIO);
    ui.set_reduce_motion(reduce_motion);
    refresh(&ui, &mut session, window_limit);

    let session = Rc::new(std::cell::RefCell::new(session));
    wire_callbacks(&ui, session, window_limit);

    ui.run().expect("Slint 事件循环失败");
}
