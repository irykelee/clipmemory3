//! 单写者串行命令流（总纲 §4.2 规则 3）。
//!
//! ⚠️ **「单写者」不是口号，是一条结构事实**：
//!   存储**只被写者线程持有**（不是「持有锁」而是「根本不在别的线程手里」）
//!   ⇒ 写操作**天然串行**，不存在「两个写同时进临界区」的可能
//!   ⇒ 读请求也走同一条通道 ⇒ 读到的**永远是某个一致的快照**
//!
//! ⚠️ **失败不吞**：写者线程挂了 / 通道断了 ⇒ 调用方拿到 `Err`
//!   （**不返回假的成功**）⇒ 与仓内「报错 → 重试 → 用户可见」三环节口径一致。

use std::marker::PhantomData;
use std::sync::mpsc::{SyncSender, sync_channel};
use std::thread::JoinHandle;

use crate::command::{BridgeError, Command, CommandOutcome, Query, QueryResult};
use crate::snapshot::ListSnapshot;
use crate::store::Store;
use crate::token::{TokenSet, TokenTheme};

enum Request {
    Command(Command),
    Query(Query),
}

enum Reply {
    Outcome(CommandOutcome),
    Result(QueryResult),
    Failed(String),
}

type Envelope = (Request, SyncSender<Reply>);

/// 单写者（**唯一持有存储的那一个**）。
pub struct SerialWriter<S: Store> {
    tx: Option<SyncSender<Envelope>>,
    handle: Option<JoinHandle<()>>,
    tokens: TokenSet,
    _marker: PhantomData<S>,
}

impl<S: Store> SerialWriter<S> {
    /// 启动写者线程。
    pub fn spawn(store: S, tokens: TokenSet) -> Self {
        let (tx, rx) = sync_channel::<Envelope>(64);
        let handle = std::thread::Builder::new()
            .name("cm3-ui-writer".to_string())
            .spawn(move || {
                let mut store = store;
                while let Ok((request, reply_tx)) = rx.recv() {
                    let reply = match request {
                        Request::Command(cmd) => Reply::Outcome(execute_command(&mut store, cmd)),
                        Request::Query(q) => match execute_query(&store, q) {
                            Ok(result) => Reply::Result(result),
                            Err(err) => Reply::Failed(err.message().to_string()),
                        },
                    };
                    let _ = reply_tx.send(reply);
                }
            })
            .expect("写者线程启动失败");
        Self {
            tx: Some(tx),
            handle: Some(handle),
            tokens,
            _marker: PhantomData,
        }
    }

    /// 发一条写命令（**串行** ⇒ 多个调用方并发发也不会交错）。
    pub fn submit(&self, command: Command) -> Result<CommandOutcome, BridgeError> {
        match self.call(Request::Command(command))? {
            Reply::Outcome(outcome) => Ok(outcome),
            Reply::Result(_) => Err(BridgeError::new("写者返回了读结果")),
            Reply::Failed(msg) => Err(BridgeError::new(msg)),
        }
    }

    /// 发一条读请求。
    pub fn query(&self, query: Query) -> Result<QueryResult, BridgeError> {
        match query {
            Query::Tokens { theme } => {
                let _ = theme;
                Ok(QueryResult::Tokens(self.tokens.clone()))
            }
            other => match self.call(Request::Query(other))? {
                Reply::Result(result) => Ok(result),
                Reply::Outcome(_) => Err(BridgeError::new("写者返回了写结果")),
                Reply::Failed(msg) => Err(BridgeError::new(msg)),
            },
        }
    }

    /// 取令牌（**不经过写者线程** ⇒ 令牌是不可变的，快照成本为零）。
    pub fn tokens(&self) -> &TokenSet {
        &self.tokens
    }

    /// 走一趟通道。
    fn call(&self, request: Request) -> Result<Reply, BridgeError> {
        let Some(tx) = self.tx.as_ref() else {
            return Err(BridgeError::new("写者通道已关闭"));
        };
        let (reply_tx, reply_rx) = sync_channel::<Reply>(1);
        tx.send((request, reply_tx))
            .map_err(|_| BridgeError::new("写者线程已退出"))?;
        reply_rx
            .recv()
            .map_err(|_| BridgeError::new("写者线程无响应"))
    }
}

impl<S: Store> Drop for SerialWriter<S> {
    fn drop(&mut self) {
        // 关闭通道 ⇒ 写者线程的 recv 返回 Err ⇒ 线程自行退出（不杀线程）。
        self.tx.take();
        if let Some(handle) = self.handle.take() {
            let _ = handle.join();
        }
    }
}

/// 执行一条写命令。
fn execute_command<S: Store>(store: &mut S, command: Command) -> CommandOutcome {
    match command {
        Command::Ingest { item } => store.ingest(&item),
        Command::Delete { id } => store.delete(&id),
        Command::Restore { id } => store.restore(&id),
        Command::SetPaused { paused } => store.set_paused(paused),
    }
}

/// 执行一条读请求。
fn execute_query<S: Store>(store: &S, query: Query) -> Result<QueryResult, BridgeError> {
    match query {
        Query::List { limit, offset } => Ok(QueryResult::List(store.list(limit, offset))),
        Query::Search { term, limit } => Ok(QueryResult::List(store.search(&term, limit))),
        Query::Detail { id } => Ok(QueryResult::Detail(store.detail(&id))),
        // ⚠️ 令牌是**不可变**的 ⇒ 由 @@BT@@SerialWriter::query@@BT@@ 本地直接回，
        //   **不进通道**（下面这条分支因此不可达 ⇒ 明确报错，而不是回一个假的空令牌）。
        Query::Tokens { .. } => Err(BridgeError::new("令牌请求不经过写者线程")),
    }
}

/// 空的列表快照（给「读失败」的降级用；**真实失败一律走 `Err`**）。
#[allow(dead_code)]
fn empty_list() -> ListSnapshot {
    ListSnapshot::default()
}

/// 主题别名（避免上层到处写 `TokenTheme`）。
#[allow(dead_code)]
pub type Theme = TokenTheme;
