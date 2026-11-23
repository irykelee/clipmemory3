//! Tauri 候选 —— QuickBar（阶段 1 B 线第 3 步的空壳 + 第 4 步的 G1-2 硬门前置）。
//!
//! ## 它证明什么
//!
//! 1. **同一条链路**：命令 → **单写者** → 不可变快照 → 会话 → 视图 → 交给 Web 前端。
//!    （与 Slint 候选**逐字相同**的链路，只是最后一跳不同。）
//! 2. **同一套令牌**：颜色**只**来自 `design/tokens.css`（Rust 侧解析后注入 CSS 变量）
//!    ⇒ 前端 CSS **不含任何十六进制颜色**。
//! 3. **零 npm**：前端是静态文件（无打包器、无 node_modules）⇒ 依赖树小、可复现。
//!
//! ## 第三十六轮新增（G1-2 硬门前置）
//!
//! · **窗口化**：`get_view` 只返回**窗口内**的行 ⇒ 10K 语料下 DOM 里只有窗口大小的行。
//! · **IME**：`compositionend` → `set_query`（组合态不进搜索）。
//! · **可访问性语义**：listbox / option / aria-selected（硬门 3 的基础路径）。
//! · **深浅色 / 动态字体 / 减少动态效果**：`--theme` / `--font-scale` / `--reduce-motion`。
//! · **锁定态**：`--locked` ⇒ 不渲染条目、不显示计数（应用锁契约 L-1 / L-2）。

use std::path::PathBuf;
use std::sync::Mutex;

use clipmemory_ui_bridge::{
    bench, corpus_items, sentinel_ingest_items, standard_trace, Command, Effect, InMemoryStore,
    Key, Query, QueryResult, QuickBarSession, SerialWriter, TokenSet, TokenTheme, UiEvent,
    DEFAULT_WINDOW_LIMIT,
};
use tauri::State;

/// 应用状态（**只放快照与不可变令牌** ⇒ 不持存储锁）。
struct AppState {
    session: Mutex<QuickBarSession>,
    tokens_css: String,
    theme: String,
    font_scale: f32,
    reduce_motion: bool,
    window_limit: usize,
}

// ── Tauri 命令 ─────────────────────────────────────────────────────────────

#[tauri::command]
fn get_view(state: State<AppState>) -> String {
    let session = state.session.lock().expect("会话锁中毒");
    session
        .view_windowed(session.window_offset(), state.window_limit)
        .to_json()
}

#[tauri::command]
fn apply_event(state: State<AppState>, name: String) -> String {
    let mut session = state.session.lock().expect("会话锁中毒");
    for effect in session.handle(&event_from_name(&name)) {
        if let Effect::CopyToClipboard { id } = effect {
            eprintln!("[tauri] 回贴 {id}");
        }
    }
    session
        .view_windowed(session.window_offset(), state.window_limit)
        .to_json()
}

/// **IME 提交 / 输入框变化**（组合态定稿后才进搜索）。
#[tauri::command]
fn set_query(state: State<AppState>, text: String) -> String {
    let mut session = state.session.lock().expect("会话锁中毒");
    session.handle(&UiEvent::QueryChanged(text));
    session
        .view_windowed(session.window_offset(), state.window_limit)
        .to_json()
}

/// **滚动 → 改窗口起点**（虚拟化的驱动）。
#[tauri::command]
fn set_window_offset(state: State<AppState>, offset: usize) -> String {
    let mut session = state.session.lock().expect("会话锁中毒");
    session.set_window_offset(offset);
    session
        .view_windowed(session.window_offset(), state.window_limit)
        .to_json()
}

#[tauri::command]
fn tokens_css(state: State<AppState>) -> String {
    state.tokens_css.clone()
}

/// 主题 / 字号 / 减少动效（**前端据此设 data-* 与 CSS 变量**）。
#[tauri::command]
fn render_meta(state: State<AppState>) -> String {
    format!(
        "{{\"theme\":\"{}\",\"fontScale\":{},\"reduceMotion\":{}}}",
        state.theme, state.font_scale, state.reduce_motion
    )
}

/// 平台键名 → **平台无关**的 UI 事件（**契约层只认后者**）。
fn event_from_name(name: &str) -> UiEvent {
    match name {
        "Left" => UiEvent::Key(Key::Left),
        "Right" => UiEvent::Key(Key::Right),
        "Up" => UiEvent::Key(Key::Up),
        "Down" => UiEvent::Key(Key::Down),
        "Enter" => UiEvent::Key(Key::Enter),
        "Space" => UiEvent::Key(Key::Space),
        "Escape" => UiEvent::Key(Key::Escape),
        "Backspace" => UiEvent::Key(Key::Backspace),
        "CmdK" => UiEvent::Key(Key::CmdK),
        other => match other.strip_prefix("Char:") {
            Some(chars) => {
                let mut iter = chars.chars();
                match iter.next() {
                    Some(ch) => UiEvent::Char(ch),
                    None => UiEvent::FocusSearch,
                }
            }
            None => UiEvent::FocusSearch,
        },
    }
}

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

/// **10K 语料的会话**（硬门 2 的输入；与 bridge 的 bench 同口径）。
fn build_corpus_session(count: usize) -> QuickBarSession {
    QuickBarSession::new(corpus_items(count))
}

fn run_trace(session: &mut QuickBarSession) {
    for event in standard_trace() {
        for effect in session.handle(&event) {
            if let Effect::CopyToClipboard { id } = effect {
                eprintln!("[tauri] 回贴 {id}");
            }
        }
    }
}

/// **终态会话**（`--dump-json` / `--canonical` / `--gui` **三条路径共用**）。
///
/// ⚠️ **为什么必须是同一个函数**（第三十五轮**截图比对**抓到的真 bug）：
///   修复前 `--gui` 自己建了一个**没跑 trace** 的会话 ⇒ 窗口停在**初始态**，
///   而 Slint 候选的 GUI 跑了整条 trace ⇒ 停在**轨迹终态**
///   ⇒ 两个窗口**状态不同** ⇒ G1-2 的并排样稿会拿两个状态比 ⇒ 「可比」被破坏。
///   ⇒ 改成三条路径**共用一个函数** ⇒ GUI 与 dump **不可能再分家**。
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

/// 把视图 JSON 交给**本候选自己的渲染层**（node 跑 `ui/canonical.mjs`）。
fn canonical_via_node(view_json: &str) -> Result<String, String> {
    run_node("ui/canonical.mjs", view_json)
}

/// 跑一个 node 脚本，把 stdin 喂给它，返回 stdout。
fn run_node(script_rel: &str, payload: &str) -> Result<String, String> {
    use std::io::Write;
    let script = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join(script_rel);
    let mut child = std::process::Command::new("node")
        .arg(&script)
        .stdin(std::process::Stdio::piped())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped())
        .spawn()
        .map_err(|err| format!("起不来 node（{err}）—— 本候选的渲染层需要 node"))?;
    {
        let mut stdin = child.stdin.take().ok_or("拿不到 stdin")?;
        stdin
            .write_all(payload.as_bytes())
            .map_err(|err| err.to_string())?;
    }
    let output = child.wait_with_output().map_err(|err| err.to_string())?;
    if !output.status.success() {
        return Err(format!(
            "渲染层退出码 {:?}：{}",
            output.status.code(),
            String::from_utf8_lossy(&output.stderr)
        ));
    }
    Ok(String::from_utf8_lossy(&output.stdout).to_string())
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    // ⚠️ **未知参数必须响亮地失败**（不能落进 GUI 模式挂死）
    const KNOWN: [&str; 15] = [
        "--dump",
        "--preview-open",
        "--dump-json",
        "--canonical",
        "--tokens",
        "--gui",
        "--bench",
        "--help",
        "--theme",
        "--font-scale",
        "--reduce-motion",
        "--locked",
        "--corpus",
        "--window-limit",
        "--window-offset",
        // ⚠️ **第三十八轮（F-4）**：`--render-frame` **从白名单里移除**
        //   ⇒ 之前它在白名单里 ⇒ 传了会被接受，但 Tauri **没有实现**离屏渲染
        //     ⇒ **静默空操作**（exit 0、文件不生成、无警告）⇒ 与 M-1 同族
        //   ⇒ Tauri 的视觉基线来自**浏览器探针**，不需要离屏帧
        //   ⇒ 现在传它会**响亮失败**（未知参数 ⇒ exit 2）
    ];
    let mut index = 0usize;
    while index < args.len() {
        let arg = &args[index];
        if !KNOWN.contains(&arg.as_str()) {
            eprintln!("未知参数 {arg}；用法：clipmem-tauri [--dump-json | --canonical | --tokens | --bench | --gui]");
            std::process::exit(2);
        }
        if matches!(
            arg.as_str(),
            "--theme"
                | "--font-scale"
                | "--corpus"
                | "--window-limit"
                | "--window-offset"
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
        println!("用法：clipmem-tauri [--dump-json | --canonical | --tokens | --bench | --gui] [--preview-open] [--theme light|dark] [--font-scale N] [--reduce-motion] [--locked] [--corpus N] [--window-limit N] [--window-offset N]");
        return;
    }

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

    let tokens = load_tokens();

    if args.iter().any(|a| a == "--tokens") {
        for name in tokens.names() {
            let value = tokens.get(theme, name).unwrap_or_default();
            println!("{name}={value}");
        }
        return;
    }

    // —— 基准（硬门 2 的候选侧数字；渲染层耗时在 node 里量）——
    if args.iter().any(|a| a == "--bench") {
        let size = corpus.unwrap_or(10_000);
        let session = build_corpus_session(size);
        let report = bench::run(size, 200, window_limit);
        let view = session.view_windowed(session.window_offset(), window_limit);
        // ⚠️ **整份 JSON 由 node 出**（它同时知道渲染层耗时）
        //   ⇒ 「bridge 数字」与「渲染层数字」**不可能重复键**（第一版拼串拼出过重复键）。
        let payload = format!(
            "{{\"view\":{},\"iterations\":{},\"bridge\":{{\"corpus_size\":{},\"window_limit\":{},\"iterations\":{},\"search_p95_ms\":{:.4},\"selection_p95_ms\":{:.4},\"view_build_p95_ms\":{:.4},\"total_visible\":{}}}}}",
            view.to_json(),
            report.iterations,
            report.corpus_size,
            report.window_limit,
            report.iterations,
            report.search_p95_ms,
            report.selection_p95_ms,
            report.view_build_p95_ms,
            view.total_visible.unwrap_or(0)
        );
        match run_node("ui/bench.mjs", &payload) {
            Ok(out) => print!("{out}"),
            Err(err) => {
                eprintln!("[tauri] 渲染层基准失败：{err}");
                std::process::exit(2);
            }
        }
        return;
    }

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

    // ⚠️ `--dump` 与 `--canonical` **同义**（两个候选认**同一组**模式名 ⇒ 形状一致）
    if args.iter().any(|a| a == "--canonical" || a == "--dump") {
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
        let json = session.view_windowed(window_offset, window_limit).to_json();
        match canonical_via_node(&json) {
            Ok(text) => print!("{text}"),
            Err(err) => {
                eprintln!("[tauri] {err}");
                std::process::exit(2);
            }
        }
        return;
    }

    if !args.iter().any(|a| a == "--gui") {
        eprintln!("未指定模式：加 --gui 起窗口 / --canonical 输出规范化文本 / --tokens 输出令牌 / --bench 输出基准");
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
    // ⚠️ **第三十八轮（A 项 + M-1 修复）**：GUI 路径也要认 --preview-open
    //   ⇒ 否则该旗标在 Tauri 侧是**静默空操作**（在白名单里、也写进了 --help，
    //     但什么都不做）⇒ 与 Slint 候选**行为不一致**
    if preview_open {
        open_preview(&mut session);
    }

    let tokens_css_text = tokens.to_css_variables(theme);
    tauri::Builder::default()
        .manage(AppState {
            session: Mutex::new(session),
            tokens_css: tokens_css_text,
            theme: theme.as_str().to_string(),
            font_scale,
            reduce_motion,
            window_limit,
        })
        .invoke_handler(tauri::generate_handler![
            get_view,
            apply_event,
            set_query,
            set_window_offset,
            tokens_css,
            render_meta
        ])
        .run(tauri::generate_context!())
        .expect("Tauri 应用启动失败");
}
