# 阶段 1 B 线第 2 步 · CLI 版剪贴板管理器（`clipmem`）

> 决策来源：用户 2026-11-20 拍板「**接真实剪贴板，做成能用的 CLI 版**」
> 状态：**已落地并端到端实测通过**（原型级）
> 代码：[`apps/clipmemory-cli/`](../../apps/clipmemory-cli/)（Rust crate，bin 名 `clipmem`）

## 0. 为什么先做它

阶段 1 B 线第 1 步（core 最小可运行链路）已经跑通，但它吃的是**语料文件**——
离「用户能用的东西」还差一步。**真实剪贴板 → 加密落盘 → 检索 → 取回**这条链路
才是剪贴板管理器本身。所以第 2 步先补这一段，UI 外壳（第 3 步）接在它上面。

## 1. 能力边界（**原型级，别当成 2.x 的替代品**）

| 有 | 没有 |
|---|---|
| 真实系统剪贴板捕获（四种原生表示分列） | 变更监听（`arboard` **没有**该 API ⇒ 用**轮询 + 内容比对**） |
| AES-256-GCM 加密后落盘（载荷全密文） | Keychain / DPAPI / Secret Service（密钥暂落**文件** `0o600`） |
| 检索（子串语义，与 2.x 的 token-AND 一致） | schema 版本 / 迁移 / 备份 / 单写者队列 |
| 取回并写回剪贴板（**仅文本表示**） | 图片 / 文件列表的写回；分页；限量 |

## 2. 关键设计决定

### 2.1 「取内容」必须与「取元数据」分开（core 的隐私硬约束）

`ClipboardPort::capture()` **刻意只返回元数据**（长度 / 计数）——
一次 `{:?}` 就能把用户剪贴板内容写进日志 ⇒ 这是隐私硬约束，**不能因为「要存历史」就放松**。

⇒ 故新增**显式**方法 `capture_content() -> Result<Representations, PortError>`：
调用方必须**单独地**、明确地为「我要内容」而调用它。

⚠️ **`capture_content()` 返回四种表示分列**（总纲 §4.2 规则 5）——
**不复用**平台层 `pick_primary` 的结果：那会把「文本 + HTML」压成**只有 HTML**。

### 2.2 CLI 不直接依赖 arboard

`clipmem` 依赖 `platform-common`（三平台 arboard 封装）⇒ 平台差异仍然只有一处实现；
app 层不自己碰 arboard。

### 2.3 去重靠**内容比对**，不靠变更事件

`arboard` 3.7 的公开 API 只有 `get_*` / `set_*` / `clear` ⇒ **没有**变更计数或监听。
⇒ `watch` 每 `--interval-ms`（默认 **1000**）轮询一次，与上一轮内容比对。

⚠️ **已知失明**：复制**完全相同**的内容 ⇒ 内容没变 ⇒ 不会被收进来。

## 3. 用法

```bash
CARGO_TARGET_DIR=/tmp/cm3-main-target cargo build -p clipmemory-cli
./target/debug/clipmem watch --interval-ms 1000   # 监听 → 加密入库
./target/debug/clipmem list --limit 20                    # 列出最近条目
./target/debug/clipmem search <关键词>                    # 检索
./target/debug/clipmem show <id>                          # 打印完整内容
./target/debug/clipmem copy <id>                          # 取回写回剪贴板
```

数据目录（macOS）：`~/Library/Application Support/ClipMemory3/`
· `key.bin` —— 加密密钥（`0o600`）
· `history.bin` —— 条目库（追加式；**载荷全是密文**）

## 4. 实测（2026-11-20，本机 macOS / aarch64）

真实系统剪贴板 → 加密 → 入库 → 检索 → 取回写回，**全链路实测通过**：

```text
① watch --once   → ✅ #1 已入库 · 文本 · 文本 47 字节
② list           → 1  1795140197  CLIPMEM_E2E_9f3a 端到端测试 ClipMemory 3.0
③ search 9f3a    → 1  1795140197  Text
④ show 1         → 打印完整文本 ✓
⑤ copy 1         → ✅ 已写回剪贴板（47 字节文本）；pbpaste 读回**逐字一致** ✓
⑥ 明文泄漏检查    → ✅ history.bin 里**搜不到**明文（载荷已加密）
⑦ 密钥权限        → -rw------- key.bin（600）✓；数据目录 drwx------（700）✓
⑧ S2 修法后      → 30 次**真实复制** ⇒ 入库 30 条、**空条目 0**
```

⚠️ 证据落盘：[`stage1-cli-evidence/2026-11-20-e2e.json`](stage1-cli-evidence/2026-11-20-e2e.json)
（`history.bin` 的 sha256 / 条目数 / 权限快照 / **实测**明文探针结果）

⚠️ 测试期间**动过真实剪贴板** ⇒ 已备份原内容并在测后恢复（原为空）。

## 5. 未验证 / 明确登记

- **HTML / 图片 / 文件列表的捕获路径未实测**（本轮只测了纯文本）；
  `capture_content()` 的四表示分列是**按设计**写的，但**没有跨表示的实测证据**。
- **`copy` 只写回文本**；图片 / 文件列表写回未实现。
- **跨平台未实测**（本轮只在 macOS 跑）；Windows / Linux 的剪贴板语义差异未验。
- 「复制完全相同的内容」不会被收进来（轮询 + 内容比对的固有失明）。
- **`copy` 写回的内容若不在库里，会被 `watch` 当成新条目再收一次**（已知行为，未去重）。

### 5.1 本轮自测**主动发现**的三条边界（**未修，如实登记**）

1. **一次 `capture_content()` 是四次独立读** ⇒ 拿到的**可能不是同一时刻的快照**。
   `arboard` 的 `Get` 是构建器，`text()` / `html()` / `image()` / `file_list()` 各自独立读一次
   ⇒ 四次读之间剪贴板若变了 ⇒ 入库条目会是**混合快照**。
   ⚠️ 平台层的 `capture()`（探针用）**本来就是这么读的** ⇒ 这是**既有形状**，不是本轮引入的；
   但对「历史条目」来说它比探针更敏感（探针不关心一致性）。
2. **去重只看「上一轮」** ⇒ 复制 A → B → A ⇒ 第三个 A 与上一轮 B 不同 ⇒ **A 会被再收一次**
   ⇒ 库里可能出现**内容重复**的条目。
3. **`list` / `search` / `show` 每次都把整库解密一遍** ⇒ 库变大后这三个命令会**线性变慢**。
   （原型级可接受；阶段 2 的生产存储会带索引。）

### 5.2 第三十四轮独立核验发现的缺陷与处理（**结论 FAIL：1 High + 1 Medium + 1 Low + 3 Info**）

核验报告：`/Users/iryke/.minimax/cm3-work/t34-verify/report.md`

| 级别 | 问题 | 处理 |
|---|---|---|
| **High** | G0-6 口径**全仓不一致**：我方只改了 8 处，全仓仍残留 **13 处**旧口径，**两处就在被点名的三个文件内部**（自相矛盾） | ✅ **13 处已全部清零**（含 `README.md` / `AGENTS.md` 门表行 / `stage1-entry-plan.md` / `Scripts/stage0-bench.py` 的**生成文案**） |
| **Medium** | `watch` 把**空快照**当条目入库（150 次**真实复制**里 **59 次**为空） | ✅ **已修**：插入前判空（四种表示全 `None` ⇒ 跳过）。**实测**：30 次真实复制 ⇒ 空条目 **0** |
| **Low** | `key.bin` 在 `fs::write` 与 chmod 之间有 **0644 世界可读窗口** | ✅ **已修**：改用 `OpenOptions::mode(0o600)` **一次以 0600 建文件**；数据目录改 **0700**。**实测**：`drwx------` + `-rw-------` |
| **Info** | 实测在真实 `HOME` 没留下**可复核产物** | ✅ 已落 [`stage1-cli-evidence/2026-11-20-e2e.json`](stage1-cli-evidence/2026-11-20-e2e.json)（`history.bin` sha256 + 条目数 + 权限 + **实测**明文探针结果） |
| **Info** | CLI 在 app 层自己长出了平台差异逻辑（`platform_id()` / `data_dir()`） | ⏭ **不修，如实登记**：当前 3.0 仓**没有**平台无关的目录/路径模块可复用 ⇒ 这不是重复实现；但 UI 外壳（阶段 1 第 3 步）落地时会有**第二份** ⇒ **分叉风险已登记** |

### 5.3 ⏭ 残余失明区（如实登记，**不得**写成「已堵」）

- **G0-6 口径措辞**目前**没有任何机器守卫**覆盖 ⇒ 核验员指出的根因是：
  `Scripts/check-stage0-doc-contracts.py` 的契约表只登记 `depchain` / `tests` /
  `scanner_markers` / `harness_markers` / `self_counts` 五类 ⇒ **本类措辞残留对门禁完全失明**。
  ⇒ 本轮**只清了残留、没加守卫** ⇒ **同类问题下一轮仍可能复发** ⇒ **待加一条禁用词契约**。
- 历史证据文件 `docs/design/stage0-perf/2026-11-16/macos-release.json` 的 `authoritative_now` 字段
  **自称指向「当前口径」**却仍写「待用户拍板」⇒ 属**活指针**；按「原始证据不可变」惯例**未改**。
- **端到端实测证据**取自 macOS 单一平台 ⇒ **跨平台未验证**。

### 5.4 修法带来的 3 条**行为变化**（第三十四轮独立核验新发现，已登记）

1. **`watch --once` 遇**空剪贴板** ⇒ **静默无操作**（只有横幅行、无「✅ 已入库」、rc=0、库为空）。
   ⇒ 上一版会入库一条**空条目**并打印「✅ #1 已入库 · 空 · 文本 0 字节」。
   ⇒ **自测脚本若断言「`--once` ⇒ 1 条」，在空剪贴板下会静默拿到 0 条且无任何提示**。
2. **`create_new(true)` ⇒ 并发第二个实例从「静默覆盖 `key.bin`」变为「**响亮报错**」**（正向改进）。
   旧行为会让先跑实例的 `history.bin` **永久不可解**；30 进程并发实测 **0 次碰撞**。
3. **`set_mode(&dir, 0o700)` 在每次 `History::open()` 都执行** ⇒ 预存在的目录被**静默收紧** 0755 → 0700；
   且 `fs::set_permissions` **跟随符号链接** ⇒ 若该目录是软链，被 chmod 的是**链接目标**。
   ⇒ 极低概率，但属**修法引入的新副作用**。

## 6. 相关文件

- `apps/clipmemory-cli/src/main.rs` —— CLI 本体
- `core/src/lib.rs` —— `ClipboardPort::capture_content()` 契约
- `platform/common/src/lib.rs` —— arboard 适配（`capture_content()` 实现）
- [`stage1-core-minimal-chain.md`](stage1-core-minimal-chain.md) —— 第 1 步（core 最小链路）
- [`stage1-entry-plan.md`](stage1-entry-plan.md) —— 阶段 1 入口方案（B 线）
