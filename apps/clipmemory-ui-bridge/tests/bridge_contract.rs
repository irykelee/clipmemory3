//! 令牌 / 单写者 / 会话的契约测试。

use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::Duration;

use clipmemory_ui_bridge::{
    Command, CommandOutcome, InMemoryStore, IngestItem, ItemDetailSnapshot, ListSnapshot, Query,
    QueryResult, SerialWriter, Store, TokenSet, TokenTheme,
};

fn tokens_path() -> std::path::PathBuf {
    std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../design/tokens.css")
}

fn mini_tokens() -> TokenSet {
    let css = ":root { --a: #111111; }\n:root[data-theme=\"dark\"] { --a: #222222; }";
    TokenSet::parse(css).expect("迷你令牌应可解析")
}

#[test]
fn tokens_parse_from_the_real_design_file() {
    let path = tokens_path();
    let css = std::fs::read_to_string(&path).expect("读不到 design/tokens.css");
    let tokens = TokenSet::parse(&css).expect("令牌解析失败");
    assert!(!tokens.is_empty(), "令牌不能是空的");
    // ⚠️ **不手写颜色常量当契约**（会腐烂）⇒ 只断言结构性质。
    for name in tokens.names() {
        let light = tokens.get(TokenTheme::Light, name).expect("浅色缺角色");
        let dark = tokens.get(TokenTheme::Dark, name).expect("深色缺角色");
        assert!(
            !light.is_empty() && !dark.is_empty(),
            "角色 {name} 的取值不能为空"
        );
    }
}

#[test]
fn tokens_role_count_matches_the_file() {
    let css = std::fs::read_to_string(tokens_path()).expect("读不到 tokens.css");
    // ⚠️ **按名字去重后再比**（tokens.css 里一行有多个声明 ⇒ 行数 ≠ 角色数）
    let mut declared: std::collections::BTreeSet<&str> = std::collections::BTreeSet::new();
    for line in css.lines() {
        let mut rest = line;
        while let Some(idx) = rest.find("--") {
            let tail = &rest[idx + 2..];
            let end = tail
                .find(|c: char| !(c.is_ascii_alphanumeric() || c == '-' || c == '_'))
                .unwrap_or(tail.len());
            if end == 0 {
                break;
            }
            let name = &tail[..end];
            if tail[end..].contains(':') {
                declared.insert(name);
            }
            rest = &tail[end..];
        }
    }
    let tokens = TokenSet::parse(&css).expect("令牌解析失败");
    assert_eq!(
        tokens.len(),
        declared.len(),
        "解析出的角色数必须等于文件里声明的变量数（声明 {} 个，解析 {} 个）",
        declared.len(),
        tokens.len()
    );
    for name in declared {
        assert!(
            tokens
                .get(TokenTheme::Light, &format!("--{name}"))
                .is_some(),
            "角色 --{name} 没被解析出来"
        );
    }
}

#[test]
fn tokens_light_and_dark_differ_but_share_roles() {
    let css = std::fs::read_to_string(tokens_path()).expect("读不到 tokens.css");
    let tokens = TokenSet::parse(&css).expect("令牌解析失败");
    let mut differing = 0;
    for name in tokens.names() {
        let light = tokens.get(TokenTheme::Light, name).unwrap();
        let dark = tokens.get(TokenTheme::Dark, name).unwrap();
        if light != dark {
            differing += 1;
        }
    }
    assert!(differing > 0, "深浅两套必须真的不同（否则深色没生效）");
}

#[test]
fn tokens_reject_a_role_set_mismatch() {
    let css = ":root { --a: #111111; }\n:root[data-theme=\"dark\"] { --b: #222222; }";
    let err = TokenSet::parse(css).expect_err("角色集合不一致必须报错");
    let msg = err.message();
    assert!(
        msg.contains("--a") && msg.contains("--b"),
        "错误必须指出缺哪个：{msg}"
    );
}

#[test]
fn tokens_css_variables_are_emitted_for_injection() {
    let tokens = mini_tokens();
    let out = tokens.to_css_variables(TokenTheme::Dark);
    assert!(out.contains("--a: #222222;"), "深色变量必须被注入：{out}");
    assert!(out.starts_with(":root {"));
}

/// 一个**探针存储**：记录「同时进入 ingest 的最大并发数」。
struct ProbeStore {
    inner: InMemoryStore,
    inflight: Arc<AtomicUsize>,
    max_inflight: Arc<AtomicUsize>,
}

impl Store for ProbeStore {
    fn all(&self) -> ListSnapshot {
        self.inner.all()
    }
    fn list(&self, limit: usize, offset: usize) -> ListSnapshot {
        self.inner.list(limit, offset)
    }
    fn search(&self, term: &str, limit: usize) -> ListSnapshot {
        self.inner.search(term, limit)
    }
    fn detail(&self, id: &str) -> Option<ItemDetailSnapshot> {
        self.inner.detail(id)
    }
    fn ingest(&mut self, item: &IngestItem) -> CommandOutcome {
        let now = self.inflight.fetch_add(1, Ordering::SeqCst) + 1;
        self.max_inflight.fetch_max(now, Ordering::SeqCst);
        std::thread::sleep(Duration::from_millis(1));
        let outcome = self.inner.ingest(item);
        self.inflight.fetch_sub(1, Ordering::SeqCst);
        outcome
    }
    fn delete(&mut self, id: &str) -> CommandOutcome {
        self.inner.delete(id)
    }
    fn restore(&mut self, id: &str) -> CommandOutcome {
        self.inner.restore(id)
    }
    fn set_paused(&mut self, paused: bool) -> CommandOutcome {
        self.inner.set_paused(paused)
    }
    fn is_paused(&self) -> bool {
        self.inner.is_paused()
    }
}

#[test]
fn writer_serializes_concurrent_commands() {
    // 总纲 §4.2 规则 3：写操作进**单写者串行命令流**
    // ⇒ 并发调用方**不可能**同时进入存储的写路径（max_inflight 必须恒为 1）
    let inflight = Arc::new(AtomicUsize::new(0));
    let max_inflight = Arc::new(AtomicUsize::new(0));
    let store = ProbeStore {
        inner: InMemoryStore::new(),
        inflight: inflight.clone(),
        max_inflight: max_inflight.clone(),
    };
    let writer = Arc::new(SerialWriter::spawn(store, mini_tokens()));

    let mut handles = Vec::new();
    for t in 0..8 {
        let writer = writer.clone();
        handles.push(std::thread::spawn(move || {
            for i in 0..25 {
                let item = IngestItem {
                    id: format!("{t}-{i}"),
                    created_at_unix_ms: 0,
                    source_app: "probe".to_string(),
                    text: Some(format!("probe {t} {i}")),
                    html: None,
                    image: None,
                    file_list: None,
                };
                let outcome = writer
                    .submit(Command::Ingest { item })
                    .expect("写命令不应失败");
                assert!(outcome.applied);
            }
        }));
    }
    for handle in handles {
        handle.join().expect("线程不应 panic");
    }
    assert_eq!(
        max_inflight.load(Ordering::SeqCst),
        1,
        "写路径的最大并发必须恒为 1（单写者的定义）"
    );
    let result = writer
        .query(Query::List {
            limit: 1000,
            offset: 0,
        })
        .unwrap();
    match result {
        QueryResult::List(list) => assert_eq!(list.total, 200, "200 条都必须写进去了"),
        other => panic!("unexpected: {other:?}"),
    }
}

#[test]
fn writer_query_returns_an_immutable_snapshot() {
    let writer = SerialWriter::spawn(InMemoryStore::new(), mini_tokens());
    let outcome = writer
        .submit(Command::SetPaused { paused: true })
        .expect("写命令不应失败");
    assert!(outcome.applied);
    let result = writer
        .query(Query::List {
            limit: 10,
            offset: 0,
        })
        .unwrap();
    match result {
        QueryResult::List(list) => assert_eq!(list.total, 0),
        other => panic!("unexpected: {other:?}"),
    }
}

#[test]
fn writer_serves_tokens_without_the_channel() {
    let writer = SerialWriter::spawn(InMemoryStore::new(), mini_tokens());
    let result = writer
        .query(Query::Tokens {
            theme: TokenTheme::Light,
        })
        .unwrap();
    match result {
        QueryResult::Tokens(set) => assert_eq!(set.len(), 1),
        other => panic!("unexpected: {other:?}"),
    }
}

#[test]
fn ingest_rejects_duplicate_ids() {
    let mut store = InMemoryStore::new();
    let item = IngestItem {
        id: "x".to_string(),
        created_at_unix_ms: 0,
        source_app: "probe".to_string(),
        text: Some("hello".to_string()),
        html: None,
        image: None,
        file_list: None,
    };
    assert!(store.ingest(&item).applied);
    let second = store.ingest(&item);
    assert!(!second.applied, "同 id 不得重复入库");
    assert_eq!(store.all().total, 1);
}

#[test]
fn delete_moves_to_trash_and_restore_brings_back() {
    let mut store = InMemoryStore::new();
    let item = IngestItem {
        id: "y".to_string(),
        created_at_unix_ms: 0,
        source_app: "probe".to_string(),
        text: Some("hello".to_string()),
        html: None,
        image: None,
        file_list: None,
    };
    store.ingest(&item);
    assert!(store.delete("y").applied);
    assert_eq!(store.all().total, 0, "删除后历史里没有它");
    assert!(store.restore("y").applied);
    assert_eq!(store.all().total, 1, "恢复后它回来了");
}
