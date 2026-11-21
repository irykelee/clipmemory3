//! Tauri 候选 —— QuickBar 骨架（阶段 1 B 线第 3 步）。
//!
//! ## 它证明什么
//!
//! 1. **同一条链路**：命令 → **单写者** → 不可变快照 → 会话 → 视图 → 交给 Web 前端。
//!    （与 Slint 候选**逐字相同**的链路，只是最后一跳不同。）
//! 2. **同一套令牌**：颜色**只**来自 `design/tokens.css`（Rust 侧解析后注入 CSS 变量）
//!    ⇒ 前端 CSS **不含任何十六进制颜色**。
//! 3. **零 npm**：前端是静态文件（无打包器、无 node_modules）⇒ 依赖树小、可复现。
//!
//! ## 三种运行模式
//!
//! · `--dump-json`：跑一遍标准序列，输出**视图 JSON**。
//! · `--canonical`：把视图 JSON 交给**本候选自己的渲染层**
//!   （`node ui/canonical.mjs`）⇒ 输出规范化文本（**不需要显示器** ⇒ CI 可跑）。
//! · 无参：起真实窗口。

use std::path::PathBuf;
use std::sync::Mutex;

use clipmemory_ui_bridge::{
    sentinel_ingest_items, standard_trace, Command, Effect, InMemoryStore, Key, Query, QueryResult,
    QuickBarSession, SerialWriter, TokenSet, TokenTheme, UiEvent,
};
use tauri::State;

/// 应用状态（**只放快照与不可变令牌** ⇒ 不持存储锁）。
struct AppState {
    session: Mutex<QuickBarSession>,
    tokens_css: String,
}

// ── Tauri 命令 ─────────────────────────────────────────────────────────────

#[tauri::command]
fn get_view(state: State<AppState>) -> String {
    let session = state.session.lock().expect("会话锁中毒");
    session.view().to_json()
}

#[tauri::command]
fn apply_event(state: State<AppState>, name: String) -> String {
    let mut session = state.session.lock().expect("会话锁中毒");
    for effect in session.handle(&event_from_name(&name)) {
        if let Effect::CopyToClipboard { id } = effect {
            eprintln!("[tauri] 回贴 {id}");
        }
    }
    session.view().to_json()
}

#[tauri::command]
fn tokens_css(state: State<AppState>) -> String {
    state.tokens_css.clone()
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
///   修复前 `--gui` 自己建了一个**没跑 trace** 的会话 ⇒ 窗口停在**初始态**（选中第 1 项），
///   而 Slint 候选的 GUI 跑了整条 trace ⇒ 停在**轨迹终态**
///   ⇒ 两个窗口**状态不同** ⇒ G1-2 的并排样稿会拿两个状态比 ⇒ 「可比」被破坏；
///   ⇒ 而 `--dump` / `--canonical` **两条路径都跑了 trace**
///   ⇒ **规范化文本比对根本抓不到**（它比的是 dump 路径，不是 GUI 路径）。
///   ⇒ 改成三条路径**共用一个函数** ⇒ GUI 与 dump **不可能再分家**（结构性修复，不是补测试）。
fn terminal_session(tokens: TokenSet) -> QuickBarSession {
    let mut session = build_chain(tokens);
    run_trace(&mut session);
    session
}

/// 把视图 JSON 交给**本候选自己的渲染层**（node 跑 `ui/canonical.mjs`）。
fn canonical_via_node(view_json: &str) -> Result<String, String> {
    use std::io::Write;
    let script = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("ui/canonical.mjs");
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
            .write_all(view_json.as_bytes())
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
    const KNOWN: [&str; 6] = [
        "--dump",
        "--dump-json",
        "--canonical",
        "--tokens",
        "--gui",
        "--help",
    ];
    for arg in &args {
        if !KNOWN.contains(&arg.as_str()) {
            eprintln!("未知参数 {arg}；用法：clipmem-tauri [--dump-json | --canonical | --tokens | --gui]");
            std::process::exit(2);
        }
    }
    if args.iter().any(|a| a == "--help") {
        println!("用法：clipmem-tauri [--dump-json | --canonical | --tokens | --gui]");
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

    if args.iter().any(|a| a == "--dump-json") {
        let session = terminal_session(tokens);
        println!("{}", session.view().to_json());
        return;
    }

    // ⚠️ `--dump` 与 `--canonical` **同义**（两个候选认**同一组**模式名 ⇒ 形状一致）
    if args.iter().any(|a| a == "--canonical" || a == "--dump") {
        let session = terminal_session(tokens);
        let json = session.view().to_json();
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
        eprintln!("未指定模式：加 --gui 起窗口 / --canonical 输出规范化文本 / --tokens 输出令牌");
        std::process::exit(2);
    }

    // ⚠️ 局部名**不能**叫 tokens_css（会遮住同名的 #[tauri::command] 函数）
    let tokens_css_text = tokens.to_css_variables(TokenTheme::Light);
    // ⚠️ **必须走 `terminal_session`**（与 `--dump-json` / `--canonical` 同一条路径）
    //   ⇒ 否则窗口会停在**初始态**，与 Slint 候选的 GUI（轨迹终态）**状态不同**
    //   ⇒ 详见 `terminal_session` 的注释。
    let session = terminal_session(tokens);
    tauri::Builder::default()
        .manage(AppState {
            session: Mutex::new(session),
            tokens_css: tokens_css_text,
        })
        .invoke_handler(tauri::generate_handler![get_view, apply_event, tokens_css])
        .run(tauri::generate_context!())
        .expect("Tauri 应用启动失败");
}
