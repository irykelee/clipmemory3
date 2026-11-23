# ClipMemory 3.0 · 阶段 1 B 线第 3 步 —— 两个 UI 候选的「同链路外壳」

> **这一步是什么**：总纲 §7 阶段 1 的 **G1-2 / G1-3** 需要「两个 UI 候选均完成硬门评估」，
> 而评估的前置是「**可比**」⇒ 本步先把「可比」这件事**做出来**：
> 两个候选（Tauri 2 / Slint）各起一个**空壳**，共用**同一份 core、同一套令牌、同一份键盘契约**。
>
> ⚠️ **本步不做选型**（总纲 §5.3：硬门通过后才产出选型 ADR）⇒
>   文档里**不给「哪个更好」的结论** ⇒ 那会变成一次**没有硬门数据的偏好投票**。
>
> ⚠️ **本步不做生产 UI**（阶段 1 的「不做」清单：全量页面 / 全量交互）。

---

## 1. 选型实测（**版本与 MSRV 都是实测的，不是查来的**）

| 候选 | 选用版本 | 声明 MSRV | 实测结论 |
|---|---|---|---|
| **Tauri** | `tauri 2.12.7` + `tauri-build 2.7.6` | 1.90 | 依赖树 **466 个外部包**，其中 **30 个声明 rust-version > 1.85**（`tauri` / `tauri-build` / `tauri-codegen` / `tauri-macros` / `tauri-runtime` / `tauri-runtime-wry` / `tauri-utils` / `muda` / `tray-icon`→1.90、`uuid`→1.89、`darling` / `time` / `sha2` / `serde_with` / `plist` / `icu_*`→1.88、`wasip2`→1.87、`idna_adapter` / `quick-xml`→1.86） |
| **Slint** | `slint 1.12.1` + `slint-build 1.12.1` | 1.82 | 依赖树 **592 个外部包**，其中 **24 个声明 rust-version > 1.85**（`typed-index-collections`→1.90、`smol_str` / `uuid`→1.89、`image` / `icu_*`→1.88、`zbus` / `zbus_macros` / `zvariant` / `zbus_names` / `zbus_xml` / `zcheapstr` / `zvariant_utils` / `wasip2` / `built`→1.87、`calloop` / `idna_adapter` / `wayland-protocols`→1.86） |

候选依赖树：Tauri 外部包 **466** 个、声明 MSRV > 1.85 的 **30** 个；Slint 外部包 **592** 个、声明 MSRV > 1.85 的 **24** 个

**口径（可重算）**：在 `apps/ui-candidates/` 下 `cargo metadata --format-version 1 --locked`
⇒ 从**候选根**沿依赖图遍历，统计 ① `source` 非空（外部 crates.io 包）的**唯一包 id** 数
⇒ ② 其中 `rust_version > 1.85` 的个数。

⚠️ **这四个数现在由机器校验**（`Scripts/check-stage0-doc-contracts.py` 的 `cand_deps` 契约族）
⇒ 改依赖 ⇒ 文档没改 ⇒ 守卫当场报红（不是「靠人记得同步」）。
⚠️ **第三十五轮独立核验 M-1 实测**：原文档写的是 **834 / 40** 与 **588 / 24**
⇒ **复算不出来**（834 ≈ 整候选 workspace 的 833 ⇒ **两棵合并树被当成一棵**）
⇒ 已改正。教训：**不能重算的数字只是文字**，不是契约。
⚠️ **收尾时再次订正（2026-11-20）**：独立核验给出的 MSRV 计数（**37 / 34**）
  ⇒ **它本身也是错的** —— 它的版本比较是**不补零**的 Python 元组比较
  ⇒ `(1, 85, 0) > (1, 85)` 为 **True** ⇒ 声明 `rust-version = "1.85.0"`
  （**恰好等于** 1.85，**并不超**）的包被**误计**成「超 MSRV」
  （实测 Tauri 多算 **7** 个、Slint 多算 **10** 个）
  ⇒ **真值是 466 / 30 与 592 / 24**（本表 + 另外 4 份副本已同步，且由守卫逐份重算校验）。
⇒ 两次订正的方向**相反**（先信人、再信机器）⇒ 教训升级为：
  **「独立复现」本身也要有口径** —— 两个人用同一段错代码复现，结果会「一致」。
⇒ 现在这个口径由**变异 M11 钉死**（把比较改成不补零 ⇒ 守卫**必须报红**）
  ⇒ 口径错 ⇒ 立刻报红，不再靠人判断哪个数字对。

### 1.1 为什么不是「最新版本」

`cargo info` 显示的最新版是 `tauri 3.0.0-alpha.6` 与 `slint 1.19.0`：
**Tauri 3 是 alpha**（不进候选），**Slint 1.19 的 MSRV 是 1.95**。
⇒ 往回找的实测记录：

| 版本 | 声明 MSRV | 可用？ |
|---|---|---|
| `tauri 2.12.7` | 1.90 | ✅（配 `tauri-build 2.7.6`） |
| `tauri 2.11.6` | 1.77.2 | ❌ **编译失败**：`tauri-macros 2.7.6` 需要 `muda::error::Error::UnexpectedMenuKind`，而 `tauri 2.11.6` 钉的是 `muda 0.17` ⇒ **版本错配**（19 个编译错误） |
| `tauri 2.0`–`2.8` | 1.77.2 | ✅（但 `tauri-build` 的 2.x 线止于 2.7.6 ⇒ 没有 2.8.0） |
| `slint 1.12.1` | 1.82 | ✅ |
| `slint 1.14.1` | 1.88 | ❌ 超 MSRV |

⇒ **结论**：`tauri 2.12.7 + tauri-build 2.7.6` 与 `slint 1.12.1` 是**实测能编译**的组合。
（与仓内既有先例同风格：`arboard 3.7` / `aes-gcm 0.11.1` 也是按 MSRV 选的，不是按「最新」。）

### 1.2 由此得出的架构决策（**实测逼出来的，不是偏好**）

> **两个候选放在独立 workspace**（`apps/ui-candidates/`），**不进主 workspace**。

两条理由：

1. **MSRV**：两个候选的依赖树都有 **> 1.85 的包** ⇒ 进主 workspace 会让 CI 的 `msrv` job
   （`cargo +1.85 build --workspace`）**必红** ⇒ 主仓的核心契约被候选拖累。
2. **语义**：候选是**可被淘汰的**（G1-2 硬门评分，两个都可能出局）
   ⇒ 候选的依赖树**不该**绑在核心仓的 MSRV / 依赖链契约上。

⚠️ **代价（如实登记）**：候选**不在主仓 `cargo test --workspace` 的覆盖范围内**
⇒ 候选走**自己的 CI job**（`ui-candidates`）。
✅ **第四十轮已加那个 CI job** ⇒ **候选进 CI 已闭合**（机器校验见 §8 第 1 条）。

---

## 2. bridge 契约层（`apps/clipmemory-ui-bridge/，**进主 workspace**）

这一层是「**两个候选共用的那部分**」⇒ 它必须住在**独立 crate** 里，
否则两个候选各写一份 ⇒「同一条链路」就退化成「两份看起来差不多的实现」。

| 模块 | 职责 | 对应总纲 §4.2 |
|---|---|---|
| `token.rs` | 从 `design/tokens.css` **现解析**令牌（含 CSS 变量的继承语义） | G1-7 令牌唯一来源 |
| `snapshot.rs` | 不可变快照（`ItemSnapshot` / `ListSnapshot` / `ItemDetailSnapshot`） | 规则 2（UI 只拿快照，不持锁） |
| `command.rs` | `Query`（读）/ `Command`（写）契约 + `BridgeError` | 规则 2 |
| `store.rs` | `Store` trait + `InMemoryStore`（两候选共用的同一份语料） | 规则 2 |
| `writer.rs` | `SerialWriter`：**唯一持有存储的写者线程** | 规则 3（单写者串行命令流） |
| `quickbar.rs` | QuickBar 状态机（**纯函数**，键盘契约的可测绑定） | 规则 4（回调只产生事件）+ `interaction.md` §3.1 |
| `session.rs` | 会话 + 视图 + **规范化文本**（对比契约的参考实现） | — |
| `trace.rs` | **共享输入序列**（两候选跑同一条） | `interaction.md` §3.4 |

### 2.1 依赖：只有 `core`

刻意**不引任何 UI 框架** ⇒ 这一层与「谁来画」完全无关
⇒ 契约不会被某个候选的实现细节污染。
（`core` 本身零依赖 ⇒ bridge 也是零外部依赖。）

### 2.2 键盘契约从散文变成代码

`design/interaction.md` §3.1 要求「候选实现**必须**在代码里把本契约的每一条写成**可测的绑定**」。

⇒ `apps/clipmemory-ui-bridge/tests/interaction_contract.rs` **16 个测试**逐条断言：

| 契约条款 | 测试 |
|---|---|
| §2.1 QuickBar 的 ↑↓ 与 ←→ **等效** | `arrow_up_down_are_equivalent_to_left_right` |
| §2.1 方向键**回绕** | `arrow_movement_wraps_around` |
| §2.2 `Enter` 是**唯一主动作**（回贴） | `enter_is_the_only_primary_action_and_emits_copy` |
| §2.2 `Space` 开/关预览 | `space_toggles_preview` |
| §2.2 `⌘K` 开/关动作面板 | `cmd_k_toggles_action_panel` |
| §2.3 `Esc` **第 1 级**：关动作面板 | `esc_closes_action_panel_first` |
| §2.3 `Esc` **第 2 级**：关预览 | `esc_closes_preview_second` |
| §2.3 `Esc` **第 3+4 级**：清搜索词 **且** 重置选中项 | `esc_clears_query_and_resets_selection_in_one_press` |
| §2.3 `Esc` **第 5 级**：取消选中 | `esc_cancels_selection_then_dismisses` |
| §2.3 `Esc` **第 6 级**（本轮新增）：关闭面板 | 同上 |

⚠️ **两处口径是本轮定的，已登记**：

1. **`Esc` 第 3 级与第 4 级在**同一次按下**里完成**。
   契约原文第 3 级「清空搜索词（若搜索框非空）」、第 4 级「若搜索词非空 ⇒ 恢复列表并把选中项重置为首个可见项」
   ⇒ 若严格逐级判定，第 3 级已把搜索词清空 ⇒ **第 4 级永远不会触发（死条款）**
   ⇒ 本实现把两者合并为一次按下。
2. **`Esc` 第 6 级是本轮新增**（契约只列 5 级）⇒ 显式标注，**不伪装成契约原文**
   （与契约第 5 级「本轮新增」的标注方式一致）。

---

## 3. 两个候选

| | Tauri 候选 | Slint 候选 |
|---|---|---|
| 目录 | `apps/ui-candidates/clipmemory-ui-tauri/` | `apps/ui-candidates/clipmemory-ui-slint/` |
| 二进制 | `clipmem-tauri` | `clipmem-slint` |
| 渲染层 | **Web 前端**（静态 HTML/CSS/JS，**零 npm / 零打包器**） | **原生 Slint**（`.slint`） |
| 令牌注入 | Rust 侧解析 ⇒ **CSS 变量**注入 `<style>` | Rust 侧解析 ⇒ **Slint 属性** |
| 依赖 node | 是（`--canonical` 模式用它跑渲染层） | 否 |

### 3.1 两个候选跑的是**同一条链路**

```text
命令（Command::Ingest） → 单写者线程 → 不可变快照（QueryResult::List）
   → QuickBarSession → QuickBarView → **各自的渲染结构** → 规范化文本
```

两边的 `build_chain()` **逐字相同**（只有 crate 名不同）⇒ 「同一条链路」不是口号。

### 3.2 五个运行模式（**两个候选的参数名完全一致**）

| 模式 | 作用 | 需显示器？ |
|---|---|---|
| `--dump` / `--canonical` | 输出**规范化文本**（对比用）⇒ 两个候选**都认这两个名字**（同义） | ❌ |
| `--dump-json` | 输出**视图 JSON**（bridge 的 `to_json`，字段序固定）⇒ 比**状态层**用 | ❌ |
| `--tokens` | 输出令牌清单（`name=value` 每行） | ❌ |
| `--gui` | 起真实窗口 | ✅ |

⚠️ **这一节是修过的**：原文档写「三个模式 / 两个候选形状一致」，而实现里
Tauri 叫 `--canonical`、Slint 叫 `--dump` ⇒ **文档的主张 ≠ 实现**。
⇒ 现在两个候选**认同一组五个名字**，且对比脚本**用同一个参数名**（`--dump`）驱动两边
⇒ 「形状一致」这句话**被脚本实际执行**，而不是只写在文档里。

⚠️ **未知参数必须响亮地失败**（退出码 2 + usage）。
   第一版没有这条 ⇒ 对比脚本传了候选不认识的参数时**进程落进 GUI 模式永远不退出**
   ⇒ 对比脚本整个挂住（CI 上就是一轮红）⇒ 已修，且对比脚本**自带 60 秒超时**。

---

## 4. 对比口径（**比什么 / 不比什么**）

> ⚠️ 这一节必须说清，否则「两个候选输出一样」会被误读成「两个 UI 看起来一样」。

**比的**（**分两层**）：

- **状态层**：两个候选各自产出的**视图 JSON** 逐字节比对
  ⇒ 抓「两个候选到达的**状态**不同」。
  ⚠️ **为什么必须有这一层**（实测抓到的真 bug，见 §6 第 8 条）：
  规范化文本只覆盖**渲染层** ⇒ 两个候选**渲染前**的状态若分家，它**抓不到**。
- **渲染层**：两个候选把**同一个 `QuickBarView`** 映射成**各自的渲染结构**，
  再各自把渲染结构导出成**同一份规范化文本** ⇒ 逐字节比对。

⇒ **能抓**：状态分家 / 漏字段 / 选中态算错 / 行顺序不同 / 标题截断不同 / 转义不一致。

**不比的**：
- **视觉差异**（HTML/CSS vs Slint 布局）⇒ 那是 G1-2 的**人工并排样稿**环节。
- **性能 / 内存 / 启动时间**⇒ 那是 G1-3 的**应用级基线**（口径见
  [`stage0-perf-2x-baseline-plan.md`](stage0-perf-2x-baseline-plan.md)）。

⚠️ **规范化文本的转义函数**：Slint 侧用 bridge 的 `escape`（**对比契约的一部分**，共用），
Tauri 侧**自己实现一份**（JS）⇒ 转义若不一致，**比对会当场报红**。

### 4.1 反向对照（**证明这个比对有牙齿**）

对比脚本在真实比对之后，**故意**把一边的输出改坏（改的是**内容**，不保证只改一个字节：
实际有三种改法，分别插入 2 个字符 / 插入 1 个字符 / 追加 1 个字符并多出一行）
⇒ 然后**真的再跑一遍比对逻辑** ⇒ 必须**报出差异**
⇒ 否则「永远相等」只能说明脚本没在比。

⚠️ **这一节是修过的**（原版是**自证**，见 §6 第 9 条）：
原版只「确认字符串变了」就宣布「反向对照有效」
⇒ **比对逻辑本身从未被执行** ⇒ 它证明不了任何东西。
⇒ 现在真实比对与反向对照**走同一个函数** `compare_text`，
且实测：把 `compare_text` 改成「永远一致」⇒ 脚本 **rc=1** 并报「反向对照无效」（两层各一条）。

⚠️ **「没跑成」≠「跑成了」**（第三十五轮收尾独立核验 Low-1 实测并已修）：
候选二进制缺失时，对比脚本**默认失败**（退出码 **3**）⇒ 不是「打印 SKIP 却 rc=0」。
⇒ 唯一例外是**显式**设 `CM3_ALLOW_SKIP=1`（必须写在 CI job 配置里 ⇒ 看得见 ⇒ 不会悄悄放行）。

---

## 5. 令牌唯一性守卫（`Scripts/check-ui-token-uniqueness.py`）

G1-7 定稿「令牌是 3.0 唯一的令牌来源，两个 UI 候选与主窗口样稿都必须引用它，
**不得各自内联变量**」。

⇒ 一旦某个候选内联了颜色，**视觉差异就会假装成实现差异**（而 G1-2 要比的正是实现差异）
⇒ 这条守卫把「令牌漂移」从**看不出来**变成**报红**。

- **禁止**：十六进制颜色（`#rgb` / `#rgba` / `#rrggbb` / `#rrggbbaa`）、`rgb()`/`hsl()` 字面量。
- **允许**：`transparent`（CSS 关键字，**不是主题色**）、`var(--…)`、URL 片段里的 `#`、
  Rust 属性 `#[…]`、非十六进制的 id 选择器。
- **自带正向对照**（8 个合成样本：该报红的必须报红，不该报的必须放过）。

---

## 6. 本轮实测抓到的真 bug（如实登记）

| # | 位置 | 现象 | 根因 | 处理 |
|---|---|---|---|---|
| 1 | `token.rs` 令牌集合校验 | 对真实 `design/tokens.css` **解析失败** | 我发明的「两套角色集合必须完全相同」不变量**与真实文件矛盾**：深色块**故意不重复定义**字体/间距/圆角（CSS 变量**继承**） | 改为**只要求颜色角色两套齐全**（与既有守卫 `measure-token-contrast.py` §「角色集合一致性」同口径）+ `get()` 带继承回退 |
| 2 | `token.rs` CSS 解析 | 角色数 **32 vs 58** | **逐行**解析 ⇒ `tokens.css` 里 `--space-1: 4px; --space-2: 8px; …` **一行多声明** ⇒ 第 2 个及以后被整条吞掉 | 改为**全文扫声明对**（与既有守卫的正则口径同思路） |
| 3 | 对比脚本的 CSS 解析 | 26 个颜色角色值不符 | 花括号深度扫描**初始值写成 0**（应从 1 起）⇒ 一路扫到文件末尾 ⇒ **深色块的值盖掉浅色块的值** | 改为从 1 起 |
| 4 | 对比脚本的 CSS 解析 | 令牌集合为空 | 正则**锚定行首**（声明是缩进的）且逐行匹配 | 改为剥注释 + 全文扫声明对 |
| 5 | Slint 候选 | 编译失败 | `VerticalBox`/`HorizontalBox` 是 **Slint 0.21 的旧语法**，1.x 已移除；`Text` 没有 `vertical-align` | 改用 `VerticalLayout`/`HorizontalLayout` |
| 6 | Slint 候选 | 编译失败 | Slint 生成模块名取自**二进制 target 名**（`clipmem-slint` → `clipmem_slint`），不是包名 | 修正引用路径 |
| 7 | 两个候选 | 对比脚本**挂死** | 候选对**未知参数**落进 GUI 模式 ⇒ 永不退出 | 候选加显式模式 + 未知参数退出码 2；对比脚本加 60 秒超时 |
| 8 | Tauri 候选 `--gui` | **两个候选的窗口状态不同**（Tauri 停在**初始态**、Slint 停在**轨迹终态** ⇒ 选中项落在不同行） | `--gui` 自己建了一个**没跑 `standard_trace()`** 的会话 | **三条路径共用一个 `terminal_session`**（结构性修复，**不是**补测试）⇒ GUI 与 dump **不可能再分家** |
| 9 | 对比脚本的反向对照 | 「反向对照有效」是**自证** | 原版只「确认字符串变了」就宣布有效 ⇒ **比对逻辑从未被执行** | 改成**真的再跑一遍比对逻辑**并要求它报出差异（实测：弄坏比对逻辑 ⇒ 脚本 rc=1） |

⇒ **这九条里没有一条是「文档说的」** ⇒ 全部是**跑出来 / 编译出来 / 截图看出来**才发现的
⇒ 与仓内既有结论一致：**规范文档的主张 ≠ 原型的实现**。

### 6.1 门禁自检抓到的四处不合格（**本轮补修**）

跑全量门禁（Rust 五道 + Python 系 + actionlint + ruff + 候选仓 fmt/clippy/build + 对比脚本）时，
门禁**自己**又抓出四处不合格 ⇒ 与上面一样，**没有一条是提前想到的**：

| 位置 | 现象 | 根因 | 处理 |
|---|---|---|---|
| `apps/clipmemory-ui-bridge/tests/interaction_contract.rs` | `cargo fmt --check` 报红 | 一条 `assert!` 被拆成多行，rustfmt 要求收成一行 | 按 rustfmt 收成一行 |
| `apps/clipmemory-ui-bridge/tests/bridge_contract.rs` | `cargo clippy` 报红（`len_zero`） | 写了 `tokens.len() > 0` | 改成 `!tokens.is_empty()` |
| `apps/ui-candidates/clipmemory-ui-slint/src/main.rs` | `cargo clippy` 报红（`dead_code`） | 候选自己的 `SlintRow` 复制了 `RowView.preview`，但**渲染时没用它** | 见下面的「行预览」决议 |
| `apps/ui-candidates/clipmemory-ui-tauri/gen/schemas/*.json` | 300 KB 的**构建产物**出现在 `git status` 里 | `tauri-build` 在构建时写这个目录 | 进 `.gitignore`（实测可再生，见 §7） |

⚠️ **两条设计决议（不是 bug，但必须写下来）**：

1. **每行的内容预览（`RowView.preview`）两个候选都没展示**
   ⇒ bridge 提供了它（截断后的单行预览），但两侧的行渲染都只画 kind / source / title
   ⇒ 只在**一侧**补会造成「**候选信息不对称**」⇒ **两个候选都不展示**
   ⇒ 登记为待办（§8 第 9 条），留给 G1-2 的并排样稿决定。
2. **`gen/schemas` 不入库**
   ⇒ 实测依据：`tauri-build 2.7.6` 源码 `lib.rs:17` 明写「writes the capability JSON schemas to `gen/schemas`」
   ⇒ 且本候选**没有 capability**（生成的 `capabilities.json` = `{}`）⇒ 也没有「编辑期自动补全」的价值
   ⇒ 每次换 Tauri 版本都会整份变 ⇒ 是**构建产物**，不是源码。

---

## 7. 实测数据（本机 macOS / aarch64 / rustc 1.100.0）

| 项 | 结果 |
|---|---|
| 两候选编译 | ✅ `RC=0`（Slint 1.12.1、Tauri 2.12.7 各一个二进制） |
| 两候选 GUI 实测 | ✅ **真开窗并存活 5 秒未崩溃**（Slint 侧打印 `[slint] 回贴 1` ⇒ 契约里的 `Enter` 回贴真的触发了） |
| 两候选 GUI **真的渲染出内容**（不只是窗口活着） | ✅ **截图实测**：Tauri 侧 3 个记忆瓦片 + 选中态橙框 + 状态「3 条」；Slint 侧 3 行 + ▸ 选中标记 + 状态「3 条」⇒ **IPC / JS 模块加载 / 令牌注入 / Slint 布局**全部真的跑通（两张 PNG 见 §10）<br>⚠️ **第三十六轮 UI 已改**（窗口化行 + 锁定态 + IME 接线）⇒ 这两张 PNG **不再代表当前渲染**；且本机**未授予「屏幕录制」权限** ⇒ **重拍这条路走不通** ⇒ 见 §8 |
| 两候选 GUI **停在同一个状态** | ✅ 视图 JSON 逐字节一致 ⇒ 选中项同为 `sentinel-alpha`（修复前 Tauri 停在初始态，选中的是第 1 项）。⚠️ **该判据只覆盖 dump 路径**：GUI 的一致性由「三条路径共用 `terminal_session`」保证（§8 的「**GUI 路径的一致性没有自动化判据**」一条已登记） |
| 状态层对比（新增） | ✅ 两候选 `--dump-json` 逐字节一致（**553 字节 / 551 字符** ⇒ 差 2 字节是一个非 ASCII 字符） |
| `gen/schemas` 可再生 | ✅ 实测：整个目录移走 → `cargo build` **RC=0** → 目录**原样再生**（字节数一致）⇒ 确认它是构建产物，不入库**不丢东西** |
| 对比脚本的反向对照**有牙齿** | ✅ 实测：把 `compare_text` 改成「永远一致」⇒ 脚本 **rc=1** 并报「反向对照无效」（状态层 / 渲染层各一条） |
| 规范化文本对比 | ✅ **13 行逐字节一致** |
| 反向对照 | ✅ 有效（改坏一边 ⇒ 立刻报不一致） |
| 令牌一致性 | ✅ 两个候选 vs `tokens.css` **41 个角色逐项一致** |
| bridge 契约测试 | ✅ **40 个全绿**（键盘契约 16 + 硬门前置 14 + 令牌/写者 10） |
| 令牌唯一性守卫 | ✅ 候选源码 **0 个颜色字面量**；正向对照 8/8 |
| 两候选 GUI 本轮**实跑**（第三十六轮） | ✅ 进程存活、交互链路跑通（两侧都打印「回贴 1」）⇒ **GUI 路径的键盘链路是通的**；⚠️ 窗口内的像素内容**无法观测**（见 §8） |
| 「仓内无编译产物」判据 | ✅ 新增 `Scripts/check-repo-artifacts.py`（**文件系统口径**）⇒ rc=0。⚠️ **git 口径恒为真**（`target/` 已 gitignore ⇒ git 看不见）⇒ 已弃用 ⇒ 见 §8 第 20 条 |

---

## 8. 残余失明区（如实登记，**不写成「已堵」**）

1. **候选的 CI job** ⇒ **候选进 CI 已闭合**（第四十轮）
   ⇒ `.github/workflows/stage0.yml` 的 `ui-candidates` job：构建两个候选 ＋ 跑同链路对比
     ＋ 跑 `Scripts/check-slint-motion-reachability.py`（⇒ 真编译 `.slint`）
   ⇒ ⇒ 机器校验：`Scripts/check-ui-hard-gates-doc.py` 拿仓里的 workflow 与这句话对账。
2. **候选的 MSRV 高于主仓**（1.90 vs 1.85）⇒ 候选**没有**在 1.85 上验证过（也**不该**验证）。
3. ~~**Slint 候选的骨架用「Rust 侧预渲染行文本」而不是 repeater 模型**~~ ⇒ **第三十六轮已关闭**
   ⇒ 现在用 `VecModel<SharedString>` + `for row[idx]` 的**窗口化 repeater**（模型里只装窗口内的行）
   ⇒ 10K 语料下的物化行数与检索延迟已实测（见 `docs/design/stage1-ui-hard-gates.md`）
   ⇒ ⚠️ **残余**：模型**只装窗口内的行** ⇒ 「repeater 装满 10K 再靠虚拟化裁剪」这条路线**未被评估**
4. ~~**Slint 候选没有键位接线**~~ ⇒ **第三十六轮已关闭**
   ⇒ Slint 侧现在有「`key-pressed` → 平台无关事件名 → bridge」的完整接线
   ⇒ 且 `--auto-keys` 会**真的派发** `WindowEvent::KeyPressed`（实测方向键真的改变选中行）
   ⇒ ⇒ **两候选的交互层现已对等**
   ⇒ ⚠️ **残余**：Slint 侧的真机 IME 仍未测（无头 / 离屏路径**模拟不了输入法**）
5. **两个候选都没有真实剪贴板回贴**（`Effect::CopyToClipboard` 只打印，不写系统剪贴板）
   ⇒ 回贴链路**未端到端验证**。
6. **规范化文本只覆盖「可见结构」**（行 / 选中 / 预览 / 状态）⇒
   **不覆盖**像素级排版、字体度量、动画。
7. **`interaction.md` §2.5 的两个键位仍未定**
   （「检查器开合」「焦点移到搜索框」）⇒ 本步只落了 QuickBar（**没有检查器**，搜索框恒聚焦）
   ⇒ **不擅自发明键位** ⇒ 待主窗口候选落地时按平台惯例定并写回契约。
8. ~~**两个候选都只在 macOS 上跑过**~~ ⇒ **第四十轮已部分关闭**
   ⇒ 候选已在 **Linux（ubuntu runner）** 上**构建成功并做过同链路对比**
     （CI job `ui-candidates` 的首次运行**全绿**）
   ⇒ ⚠️ **残余**：CI 跑的是**无头 / dump 路径** ⇒ Linux 上的**真实窗口**仍**未实测**
     （辅助功能 / IME / 像素仍需真实桌面 ⇒ 见 §8 第 22/23 条）
   ⇒ ⚠️ **跨平台的字节级一致性没有独立的机器口径**（CI 与本机各跑一遍，
     但**两者之间没有互相比对**）⇒ 归入 §8 第 18 条那一族
9. **每行的内容预览（`RowView.preview`）两个候选都没展示**
   ⇒ bridge 提供了它，但两侧行渲染都只画 kind / source / title
   ⇒ 这是**已知的信息缺口**（刻意不只在一边补 ⇒ 见 §6.1）⇒ 待 G1-2 并排样稿决定。
10. ~~**GUI 的渲染结果没有自动化回归**~~ ⇒ **第三十六轮已关闭（渲染层）**
    ⇒ 已有**视觉回归基线**：Slint 侧离屏渲染 → PNG，Tauri 侧 Chromium → PNG
    ⇒ 判据是**逐像素相同**（阈值见证据 JSON 的 `budgets`）⇒ 更新基线必须是**显式**动作
    ⇒ ⚠️ **残余**：基线覆盖的是**离屏 / 无头**路径，**不是**真实窗口 ⇒ 真实窗口**仍无**回归保护
11. **候选的构建产物（`gen/schemas`）不入库**
    ⇒ 已实测可再生（§7）⇒ 新 clone 必须先 `cargo build` 才有它
    ⇒ CI 的候选 job 需覆盖这一点（该 job **第四十轮已加**，见第 1 条）。

12. **GUI 路径的一致性没有自动化判据**（第三十五轮独立核验 L-3 实测）
    ⇒ 状态层判据比的是 `--dump-json`（**dump 路径**）⇒ **GUI 路径分家它抓不到**
    ⇒ 实测：把 Tauri 的 `--gui` 改回不跑 `standard_trace()` ⇒ 对比脚本**仍然 PASS**
      （`--dump-json` 仍逐字节相同）⇒ 而两个窗口**已经分家**（选中项落在不同行）
    ⇒ 真正防住它的是**结构性修复**（三条路径共用 `terminal_session`）
    ⇒ 但**这个修复本身没有自动化判据保护** ⇒ 若有人把 `terminal_session` 拆回三条路径
      ⇒ **全部守卫仍然全绿** ⇒ 待补一条「GUI 与 dump 同源」的机器判据。
13. **陈旧二进制可静默 PASS**（第三十五轮独立核验 I-1 实测）
    ⇒ `find_binary()` 只按路径找 `apps/ui-candidates/target/{debug,release}/<name>`
      （或 `CM3_*_BIN` 覆盖）⇒ **不校验二进制与源码是否同步**
    ⇒ 核验员自己踩到：改了副本里的 `ui/render.js`，跑的却是原仓**已编译**的二进制
      （Tauri 侧用 `env!("CARGO_MANIFEST_DIR")` 指向**编译期路径**）⇒ 「变异没生效」的假阴性
    ⇒ ⚠️ **第四十轮已缓解**：候选 CI job 里**强制「先 build 再比」**
      （`cargo build --locked` ⇒ 对比用的二进制必然是当次源码编出来的）
    ⇒ ⇒ **残留失明区**：本机手工跑对比脚本时**仍**可能用旧二进制 ⇒ 那条路径不受这条保证覆盖
    ⇒ ⇒ 待补：对比脚本比对前先校验二进制新鲜度（让本机路径也拿到同一条保证）。
14. **令牌守卫的误报面未写明**（第三十五轮独立核验 I-2 实测）
    ⇒ `check-ui-token-uniqueness.py` 只跳过**整行以 `//` 开头**的行
      ⇒ `/* … */` 块注释里的颜色会被**误报**
    ⇒ `#face`（合法的 CSS id 选择器，恰好全是 hex 字符）会被判为颜色字面量
      ⇒ §5 的「非十六进制的 id 选择器被放过」口径正确，但**边界未声明**
    ⇒ 当前两个候选源码里没有这类写法 ⇒ **现在无误报**；守卫一旦被用到别的目录会炸。
15. **单写者不变量主要由类型系统保证，而不是测出来的**（第三十五轮独立核验 I-3 实测）
    ⇒ 把 `SerialWriter` 改成「存储直接暴露给多线程」（`Arc<UnsafeCell<S>>` + `unsafe impl Sync`）
      ⇒ `writer_serializes_concurrent_commands` **进程 SIGABRT**（并发写先崩，断言没来得及跑）
      ⇒ 判据**红**（合格），但失败消息不是「最大并发必须恒为 1」那句
    ⇒ 结构性观察：**任何 safe Rust 的共享 `&mut` 存储都必须加锁 ⇒ 天然串行**
      ⇒ 该不变量在当前类型系统下**几乎不可能被安全地破坏**
    ⇒ 所以这个测试的价值主要在**防未来回归**（有人引入 `unsafe` 或改锁语义），而不是证明现状。
16. **Slint 候选的窗口背景透明**（第三十五轮独立核验 I-4 实测）
    ⇒ `app.slint` 里 `background: root.surface-base;` 由 Rust 侧注入，
      但窗口**标题栏区域与留白**仍透出桌面
    ⇒ 属**视觉**范畴（G1-2 的人工并排样稿）⇒ 本步不判对错 ⇒ 仅登记。
17. **Tauri 候选的 `--canonical` 运行期依赖 node**（第三十五轮独立核验 I-5 实测）
    ⇒ §3 的表已如实登记「依赖 node：是」⇒ 不算失真
    ⇒ 补充：因此「**零 npm 静态前端**」≠「**零外部运行时**」（比对路径仍需 node）。
18. **§7 与 `parity.json` 里另有几个实测证据数字没有任何守卫**（第三十五轮收尾独立核验 Medium-1 实测）
    ⇒ ⚠️ **本条只登记「哪些数还没有守卫」，不复述数值**
      （数值是**实测**，只写在 §7 与 `parity.json` 里 ⇒ **同一事实只留一处**）
    ⇒ 实测（把 §7 里的数改掉，别处不动）：
      `check-stage0-doc-contracts.py`、`check-count-contracts.py`、
      `check-ui-token-uniqueness.py` **三个守卫全部 rc=0** ⇒ **一个都没察觉**
    ⇒ 风险是**未来的静默腐烂**（这一族**已经腐烂过两次**：
      第三十五轮第一轮的 L-2 是 `view_json_bytes` 的口径错；
      **第三十六轮**又发生一次 —— bridge 侧测试数变更之后，本条仍写着旧数
      ⇒ 被独立核验判为 Medium ⇒ 本轮已改成「不复述数值」）
    ⇒ **第三十六轮的部分修法**：
      ① **bridge 侧**的测试数（按测试二进制拆分）⇒ 现在写在
        `docs/design/stage1-core-minimal-chain.md` 的分解里，
        **由 `check-stage0-doc-contracts.py` 机器校验** ⇒ 这条**已闭合**
      ② **候选侧**的数（视图 JSON 尺寸 / 规范化文本行数 / 令牌角色数）
        ⇒ 由 `check-ui-candidates-parity.py` 现算，而那个脚本**要候选二进制**
        ⇒ 主仓的文档契约守卫**不该**依赖候选（候选超 MSRV ⇒ 主仓 CI 的 MSRV job 会红）
        ⇒ **正确的归属是候选自己的 CI job**（§8 第 1 条，**第四十轮已加**）
        ⇒ ⚠️ **但候选侧那几个数仍没在 CI 里校验** ⇒ **仍开放**
      ⇒ ⇒ **关闭条件**：在候选 CI job 里加一条「校验候选侧那几个数」的步骤
19. **候选依赖树那四个数，在同一批文件里另有几处「复述」（表格单元格 / 注释）⇒ 那些复述不单独守卫**
    （第三十五轮收尾独立核验第四轮发现；**本轮实测确认**）
    ⇒ 例：`stage1-ui-shells.md` §1 的选型实测表、`apps/ui-candidates/Cargo.toml` 顶部的注释行
    ⇒ **契约句**（`候选依赖树：Tauri 外部包 **466** 个、…`）是**唯一**被机器校验的写法
    ⇒ 实测：把 §1 表格单元格里的 **30** 改成 **31** ⇒
      `check-stage0-doc-contracts.py` / `check-count-contracts.py` /
      `check-ui-token-uniqueness.py` **三个守卫全部 rc=0** ⇒ **抓不到**
    ⇒ 缓解：契约句与复述处**在同一文件、同一节** ⇒ 契约句报红时一定会看到旁边 ⇒ 靠人工同步
    ⇒ 彻底修法：给这些措辞**各加一条正则**登记进 `cand_deps` 族 ⇒ **本轮未做**（登记为待办）
20. **「仓内零产物」此前**没有机器判据**（第三十五轮第六轮独立核验 F-2 实测 + 我方复核实测）
    ⇒ `target/` 早已在 `.gitignore` ⇒ **git status 永远看不见它**
      ⇒ 「跑完门禁后仓内是干净的」用 git 判定**恒为真**（哪怕仓内躺着 3 GB 产物）
    ⇒ ⇒ 本轮**改机制**：新增 `Scripts/check-repo-artifacts.py`（**文件系统口径**）
      —— `target/` = 违规；`gen/schemas/` 与 `__pycache__/` = 允许，但**必须确实被 gitignore**
      （用 `git check-ignore` **实测**，不是复述 .gitignore 文本）
    ⇒ **残余**：① 它判的是「**有没有产物目录**」与「**有没有被 ignore**」，
      **不判体积**；② 允许项**确实存在**（本机就有）⇒ 「零产物」字面上不成立（见第 21 条）
      ⇒ 口径已统一改成「**无编译产物**」。
    ⇒ ⚠️ **第八轮核验员实测抓到的漏网**（已修）：`stage0-bench.py measure` **自己调 `cargo run`**
      却**没钉** `CARGO_TARGET_DIR` ⇒ 跑完仓内出现 `target/` ⇒ **门禁清单自相矛盾**
      （守卫当场报红）⇒ 已改：脚本内**默认**把产物钉到仓库外（调用方已设则尊重）
      ⇒ ⇒ 现在 §4 的两条路径（**直接 cargo 命令** / **间接调 cargo 的守卫**）**都**不留产物。
    ⇒ ⚠️ **第八轮核验实测出的「四家行为不一致」**（已登记，非缺陷）：
      间接调 cargo 的四个守卫里，**文档契约 / 性能采集**（stage0-bench）**尊重**调用方已设的
      `CARGO_TARGET_DIR`（`setdefault`），而**扫描门 / 架构变异**是**强制覆盖**成各自的
      仓库外临时目录 ⇒ 四家**实质结论一致**（产物都在仓库外）⇒ 差别只在「尊重还是覆盖」这一位
      ⇒ 已把 `AGENTS.md` §4 的措辞改精确（不再笼统写「都尊重」）。
    ⇒ **适用范围（刻意写死，避免「声明过度」）**：**门禁 / 验收 / 复现**类 cargo 命令
      一律钉 `CARGO_TARGET_DIR`（AGENTS §4、README 的本地门禁、`stage1-core-minimal-chain.md` §6 验收表）
      ⇒ **交互式探针**命令**不钉**（`README.md` 与 `stage0-support-matrix.md` 的
      `cargo run --bin stage0-probe`、`tools/stage0-wayland-probe/README.md` 的 wayland 探针）
      ⇒ 那些是**用户在自己 checkout 里跑一次** ⇒ `target/` 落在仓内是**普通 Rust 行为**，不是仓库污染
      ⇒ 例外名单**登记在这里 + AGENTS.md §4** ⇒ 不会被误当成「漏钉」。
21. **`gen/schemas/` 确实落在仓内**（我方复核实测补记 ⇒ §9 原先「复现**不会污染**被审仓库」**字面不成立**）
    ⇒ `tauri-build` 按 **crate 相对路径**写它 ⇒ 与 `CARGO_TARGET_DIR` **无关**
    ⇒ 它是**构建期生成**（§7 已实测可再生、已 gitignore）⇒ **不是编译产物**
    ⇒ 但「仓内零产物」这句话**当时是错的** ⇒ 已改口径（§9 现写「无编译产物」）
      ⇒ 并由 `check-repo-artifacts.py` 把这类目录**显式列为「允许但必须被 ignore」**。

22. **真实窗口的像素内容无法观测**（第三十六轮实测）
    ⇒ 本机**未授予「屏幕录制」权限** ⇒ `Scripts/stage0/window/winshot.swift` 连窗口清单都拿不到（返回空列表）
    ⇒ ⇒ 真实窗口**只能**验「进程存活 + 交互链路跑通」，**验不了**「画面对不对」
    ⇒ ⇒ 视觉回归只能走**离屏 / 无头**路径（两候选各有一条）
23. **真实窗口的 AX 树没有列表 / 行 / 搜索框这类内容节点**（第三十六轮实测，**带对照**）
    ⇒ 用 `Scripts/stage0/ax/axdump.swift` 转储两个候选的真实窗口 ⇒ **有**窗口容器 / 按钮 / 静态文本，**没有**列表 / 行 / 搜索框
    ⇒ **阳性对照**：同一探针对 Finder / TextEdit 能走到深层节点 ⇒ **探针本身没问题**
    ⇒ **反向对照**：一个**最小** Slint 程序（单个带 `accessible-role` 的 `Text`）**同样**没有任何 AX 子节点
      ⇒ ⇒ 归因到**平台 / 后端**层面（`accesskit_macos` 已在依赖树里、节点仍不铺）
      ⇒ ⇒ **不是**本仓结构或标记写法的问题
    ⇒ ⇒ **后果**：**不能**把「AX 树非空」当硬门 ③ 的关闭条件 ⇒ 只能用**真实 AT**（VoiceOver）
24. ~~**本轮新增的两个守卫尚未接线进 CI**~~ ⇒ **第四十轮已关闭**
    ⇒ `Scripts/collect-ui-hard-gates.py` 与 `Scripts/check-ui-hard-gates-doc.py`
      **现在在 CI 里跑**（job `ui-hard-gates` ⇒ 守卫本身 ＋ 采集器自测 ＋ 令牌唯一性守卫）
    ⇒ ⇒ CI 绿灯**覆盖**硬门证据了
25. ~~**候选的 CI job 仍缺**~~（第 1 条的延续）⇒ **第四十轮已关闭**
    ⇒ 10K 语料、窗口化视图、索引级状态机**现在在 CI 里跑**（候选 CI job 的构建 ＋ 同链路对比）
    ⇒ ⚠️ **视觉回归基线仍只在本机跑**（跨平台像素不可比 ⇒ 不进 CI）⇒ 见 `stage1-release-adr.md` §9
26. **「状态副本 ↔ 机器现状」这条新守卫的失明面**（第四十轮新增，**如实登记**，不写成「已堵」）
    ⇒ 守卫：`Scripts/check-ui-hard-gates-doc.py` 的 `scan_ci_status_claims()`
    ⇒ 它只咬「**主语是候选 / 守卫本身**」的否定断言 ⇒ 以下**抓不到**：
      · 「候选**的**某个子项不在 CI」（如「候选的 fmt / clippy 不在 CI」）⇒ **刻意放过**
        （子项的 CI 覆盖 ≠ 候选 job 的存在 ⇒ 那是**另一件事**）
      · 主语是**别的**东西的否定断言（如「Swift 部分暂未进 CI」）⇒ 刻意放过
      · 划掉的历史记录（`~~…~~`）⇒ 刻意放过
      · 「…」引文里的措辞 ⇒ 刻意放过（那是**引用**，不是现况断言）
      · **执行状态**的说法（「从未跑过」「还没执行过」）⇒ 刻意放过
        （那说的是「job 存在但**没跑过**」，不是「job 不存在」⇒ 另一件事）
        ⇒ 形状路径与固定词表路径**都**放过
        ⇒ ⚠️ **摘除的硬边界字符集**（实测，逐个列全）：
          `。` `；` 换行 `，` `、` `（` `）` `而` `但` `却` `且` `则` `也` `都`
          `：` `—` `…` `/`
          ⇒ 被它们隔开的两件不同的事**不会**被合并 ⇒ 存在性断言**照样被抓**
        ⇒ ⚠️ **残留漏报（如实登记）**：存在性断言与执行状态之间
          **一个上面的字符都没有**、且间隔在十六字以内时 ⇒ 仍会被一起摘掉 ⇒ **抓不到**
          （第三轮独立核验 P-1 实测 ⇒ 窄，但真实存在；第四轮 P-1' 把边界补齐后更窄）
      · ⚠️ **否定词与 CI 语境词都在词表里** ⇒ **词表外的说法抓不到**
        （例如「都还没上线」「CI 那边还没排上」这类措辞 ⇒ 不报红）
        ⇒ 词表是**形状匹配的两端**（否定词 ＋ CI 语境词）⇒ 覆盖面受词表限制
      · 「候选**的**某个子项」是**刻意放过**的 ⇒ 但「候选**的** CI job 还没加」
        **会被抓**（`CI job` 本身就是主语词）⇒ **别把它当成已知漏报**
    ⇒ **断言形状是邻近匹配**（否定词与 CI 短语之间不超过二十个字符）
      ⇒ 隔得太远的**两件事**不判红
    ⇒ **扫描域只有 `.md` 与 `.toml`** ⇒ `.yml` / `.json` / `.txt` 不在域内
      （⇒ workflow 注释里的历史引文不会被误报）
    ⇒ **「机器算出现状」的口径是 job 级**：job id 为 `ui-candidates`，且它的
      **`run:` 命令行**里同时出现「构建候选」与「跑同链路对比」
      ⇒ 删掉 / 改名 / 删掉其中任一步 / **把步骤注释掉** ⇒ 都判为「没有」
      ⇒ ⚠️ **它只认「命令文本」，不认「命令实际做了什么」**
        ⇒ 把那行换成别的命令（但仍写着同样的字样）它看不出来
    ⇒ ⚠️ **残余**：这套判据只覆盖**这一件事**（候选 CI 的有无）；
      别的「流程闸」（例如证据新鲜度）**仍然无人看守** ⇒ 见 `stage1-release-adr.md` §9
27. **仓根的散落文件没有守卫拦得住**（第四十轮独立核验 M-3 实测）
    ⇒ 例：仓根那个无扩展名残留文件（本轮探针的残留）
      ⇒ **大小不在这里复述**（实测值会腐烂 ⇒ 同 §8 第 18/19 条的范式）
      ⇒ 机器快照（文件名）在硬门证据 JSON 的 `provenance.git.status_porcelain` 里
    ⇒ `Scripts/check-repo-artifacts.py` 只按**路径模式**判
      （`target/` / `gen/schemas/` / `__pycache__`）⇒ 这种散落文件**拦不住**
    ⇒ 本轮靠「提交时**显式按路径暂存**」规避 ⇒ 那是**流程性规避，没有机器支撑**
      ⇒ 换机器 / 换人 / 忘了按路径暂存 ⇒ 它就可能被提交进去
    ⇒ 待办：给「仓根只允许白名单文件」补一条**文件系统口径**的守卫

---

## 9. 复现方式

```bash
# 1) 建契约层（主 workspace；**产物指到仓库外**）
cd /Users/iryke/Projects/ClipMemory3
CARGO_TARGET_DIR=/tmp/cm3-bridge-target cargo test -p clipmemory-ui-bridge   # 40 个契约测试

# 2) 建两个候选（独立 workspace；**产物指到仓库外**）
cd apps/ui-candidates && CARGO_TARGET_DIR=/tmp/cm3-candidates-target cargo build   # 两个二进制

# 3) 同链路对比（状态层 + 渲染层）+ 令牌比对 + 反向对照
cd /Users/iryke/Projects/ClipMemory3
CM3_SLINT_BIN=/tmp/cm3-candidates-target/debug/clipmem-slint \
CM3_TAURI_BIN=/tmp/cm3-candidates-target/debug/clipmem-tauri \
python3 Scripts/check-ui-candidates-parity.py

# 3b) 单独看某一层（人工排查用）
B=/tmp/cm3-candidates-target/debug
$B/clipmem-slint --dump-json | head -c 200   # 视图 JSON（状态层）
$B/clipmem-tauri  --dump       | head -3      # 规范化文本（渲染层）

# 4) 令牌唯一性守卫（含正向对照）
python3 Scripts/check-ui-token-uniqueness.py --self-test
python3 Scripts/check-ui-token-uniqueness.py

# 5) **硬门证据采集**（要 playwright + chromium + pillow）
~/.venv/bin/python Scripts/collect-ui-hard-gates.py \
  --slint-bin /tmp/cm3-candidates-target/debug/clipmem-slint \
  --tauri-bin /tmp/cm3-candidates-target/debug/clipmem-tauri \
  --out docs/design/stage1-ui-hard-gates-evidence/<日期>-hard-gates.json

# 6) 判定表 ↔ 证据同步守卫（含自测）
python3 Scripts/check-ui-hard-gates-doc.py
python3 Scripts/check-ui-hard-gates-doc.py --self-test
```

⚠️ **第 6 步现在在 CI 里跑**（job `ui-hard-gates` ⇒ 见 §8 第 24 条）；
⚠️ **第 5 步（重采证据）仍只在本机跑**（要浏览器 ＋ 真实窗口 ⇒ 进不了 CI）⇒ 见 `stage1-release-adr.md` §9。

⚠️ **本块与 `stage1-ui-shells-evidence/2026-11-20-parity.json` 的 `reproduce` 块口径一致**
⇒ **cargo 编译产物一律在仓库外**（`/tmp/cm3-*`）⇒ 复现**不会在仓内留下编译产物**。

⚠️ **但「仓内零产物」这句话必须精确**（第三十五轮第六轮独立核验 F-2 + 我方复核实测）：

- **`CARGO_TARGET_DIR` 管不到 `gen/schemas/`** —— `tauri-build` 按 **crate 相对路径**写它
  ⇒ 跑完第 2 步，仓内**确实**会出现 `apps/ui-candidates/clipmemory-ui-tauri/gen/schemas/`
  ⇒ 它是**构建期生成**（可再生、已 gitignore）⇒ **不是编译产物**，但**确实落在仓内**
  ⇒ ⇒ 原先那句「复现**不会污染**被审仓库」**字面不成立** ⇒ 已改口径（见 §8 第 21 条）。
- **「仓内干净」不能只看 `git status`** —— `target/` 早已在 `.gitignore` 里
  ⇒ git **永远看不见**它 ⇒ 用 git 判「仓内干净」**恒为真**（哪怕仓内躺着 3 GB 产物）。

⇒ ⇒ 本轮起：「**无编译产物**」一律由 `Scripts/check-repo-artifacts.py`（**文件系统口径**）判定。

---

## 10. 相关文件

| 文件 | 作用 |
|---|---|
| `apps/clipmemory-ui-bridge/` | 契约层（令牌 / 快照 / 命令 / 单写者 / 键盘状态机 / 共享序列） |
| `apps/ui-candidates/clipmemory-ui-tauri/` | Tauri 候选（Tauri 2.12.7 + 零 npm 静态前端） |
| `apps/ui-candidates/clipmemory-ui-slint/` | Slint 候选（Slint 1.12.1） |
| `Scripts/check-ui-candidates-parity.py` | 同链路对比（**状态层 + 渲染层**）+ 令牌比对 + 反向对照 |
| `docs/design/stage1-ui-shells-evidence/2026-11-20-gui-tauri.png` | Tauri 候选 GUI 的**实际渲染截图**（3 个瓦片 + 选中态 + 状态行） |
| `docs/design/stage1-ui-shells-evidence/2026-11-20-gui-slint.png` | Slint 候选 GUI 的**实际渲染截图**（3 行 + ▸ 选中标记 + 状态行） |
| `Scripts/check-ui-token-uniqueness.py` | 令牌唯一性守卫 |
| `Scripts/collect-ui-hard-gates.py` | **硬门证据采集**（六条硬门的判据都在代码里） |
| `Scripts/check-ui-hard-gates-doc.py` | 判定表 ↔ 证据 JSON 的同步守卫 |
| `docs/design/stage1-ui-hard-gates.md` | **硬门逐项判定 + 证据定位表**（第三十六轮） |
| `docs/design/stage1-ui-hard-gates-evidence/` | 硬门证据 JSON + 视觉回归基线 |
| `Scripts/check-repo-artifacts.py` | 仓内**编译产物**守卫（**文件系统口径** ⇒ 不受 `.gitignore` 失明影响） |
| [`stage1-entry-plan.md`](stage1-entry-plan.md) §3 第 3 步 | 本步的方案来源（**只写方案，不写实现**） |
| [`stage0-support-matrix.md`](stage0-support-matrix.md) | 门状态（**G23**） |
| [`../../design/interaction.md`](../../design/interaction.md) | 键盘契约（本步把它变成了代码断言） |
| [`../../design/tokens.css`](../../design/tokens.css) | 令牌唯一来源 |


---

## 11. 第三十八轮：A / B / C 三条待决项的结项（2026-11-23）

> ⚠️ **本节只登记「已落地且已验证」的部分** ⇒ 每条都指到机器可复现的载体。
> ⇒ **证据**：`docs/design/stage1-ui-hard-gates-evidence/2026-11-23-hard-gates.json`
> ⇒ **视觉基线**：`docs/design/stage1-ui-hard-gates-evidence/baseline/slint-offscreen.png`（本轮已重生成）
> ⇒ ⚠️ **旧的证据 JSON（2026-11-21 那份）仍在仓内**：本会话的文件系统**拒绝删除**（unlink 被拒）
> ⇒ 它与本轮源码已不同步 ⇒ **以 2026-11-23 那份为准**（守卫按文件名取最新）。

### 11.1 三条待决项

| 项 | 用户拍板 | 落到哪 | 怎么验的 |
|---|---|---|---|
| **A** | 选中项**就地预览面板**（显示选中项的内容预览） | 契约层：`apps/clipmemory-ui-bridge/src/session.rs`（新增 `preview_preview=` 契约行 + 视图 JSON 的 `previewItem.preview`）；两个候选各加一块预览内容 | `Scripts/check-ui-candidates-parity.py` 新增**「预览打开态」**比对层；**判据自带自检**（若 `preview_preview=-` 仍出现 ⇒ 报「这一层没比到内容（判据没牙齿）」）；状态层 / 渲染层 / 预览打开态**三层反向对照**全部有效 |
| **B** | **不透明**（保持现状） | **不改代码** ⇒ 只做文档结项；令牌保持全不透明 | 两候选令牌与 `design/tokens.css` **逐项一致**（角色数见证据 JSON）；令牌唯一性守卫通过（两候选源码里**除 `transparent` 关键字外**没有任何主题色字面量；守卫按此豁免 `transparent`） |
| **C** | **横向卡片 strip** | Slint 候选：从纵向列表改成**横向卡片**（**卡宽与间距**由 Rust 侧注入，**步距在 `.slint` 里按「卡宽 + 间距」现算** ⇒ 改间距不会与步距脱节）；**Tauri 候选本来就是横向 flex strip ⇒ 形态未改**（用户原话「Tauri 现状不动」）；但本轮**修掉了它一处 CSS 盒模型缺陷**（卡宽与步距与设定不符 ⇒ 见 §11.2 第 6 条） | **两个候选各自实测**：Slint 侧离屏**像素量测**（卡宽 200、步距 208 且均匀、起点与容器起点对齐）；Tauri 侧在 headless Chromium 里量 `getBoundingClientRect()`（**每张卡宽恰好 200、步距恰好 208**）⇒ 两边同口径；parity 三层全绿 |

### 11.2 本轮实测抓到的真 bug（如实登记）

1. **Slint 横向 strip 整体左移** ⇒ 根因是 **Slint 1.12.1 的 `Flickable`**：
   compiler 的 Flickable pass 把子元素塞进一个**隐藏 viewport 元素**，运行时按 `viewport-x` 平移整个 viewport；
   而 `viewport-width` 的语义是「**可滚动内容**的宽」而不是「视口宽」⇒ 设成视口宽 ⇒ 滚动范围恒为零、strip 起点漂移。
   ⇒ **修法**：不再用 `Flickable` 摆内容，改成**内容层自己平移**（`x = -scroll-x`）+ 外层 `clip: true` 裁剪
   ⇒ 滚动语义与 Tauri 候选**同款**（scroll = 窗口起点 × 步距）。
2. **`--preview-open` 在 GUI 路径与离屏路径都没生效** ⇒ 预览面板永远不显示（用户启动窗口也看不到）⇒ 两处都补上。
3. **卡片高度写死得过高**（内容只有两行，其余是空白）⇒ Slint 侧收到 **56px**（`card-height: 56px`，**写死值**）；⚠️ Tauri 侧卡片**没有** `height`、是**内容自适应** ⇒ 两侧**不是同一口径**（实测随字体族 53~56px 浮动 ⇒ 见 §11.3 第 12 条）。
4. **临时诊断代码残留**（内容容器红底、卡片框被临时改成透明、`[slint][diag]` 打印）⇒ 红底与诊断打印**已清除**；卡片底色**恢复为设计值**（未选中透明、选中用 `surface-overlay`）⇒ 提交前逐项搜过。
5. **Flickable 移除后 `scroll-changed` 回调无人触发** ⇒ 删掉这条死代码（保留会让人误以为「鼠标滚轮能滚」）。
6. **第二轮独立核验抓到的两个真缺陷（本轮已修）**：
   - **Tauri 的卡宽与步距与设定不符**：`.memory-tile` 是 `<button>`，作为 flex item 的 `min-width` 默认是 `auto`
     ⇒ used width 被 **min-content 宽度**顶起 ⇒ `flex: 0 0 200px` **从未生效**
     ⇒ 实测卡宽 284.67px、每张卡各不相同、步距不均匀 ⇒ 滚动↔窗口起点的换算**跟着一起错**
     ⇒ **修法**：`.memory-tile { min-width: 0 }` ⇒ 修后实测每张卡宽恰好 200、步距恰好 208
     ⇒ ⚠️ **这个缺陷 HEAD 就有**（本轮之前的常量是 200，同样错）⇒ 本轮修的是**它**，
       同时把我方**新写错的断言**（注释与结项文档里「步距已与 Slint 对齐」）一并纠正。
   - **Tauri 接受 `--render-frame` 却静默忽略**：它在白名单里 ⇒ 传了被接受，但 Tauri **没有实现**离屏渲染
     ⇒ exit 0、文件不生成、无警告（与上一条的 `--preview-open` 同族）
     ⇒ **修法**：从白名单**移除** ⇒ 现在传它会**响亮失败**（未知参数 ⇒ exit 2）。

### 11.3 既有缺陷登记（**如实登记，不写成「已修」**）

| # | 缺陷 | 影响 | 本轮处置 |
|---|---|---|---|
| 1 | **窗口大小与卡片数错配** | 窗口模型按「行」定的（一屏几十行），横向卡片后**一屏只放得下几张卡** ⇒ 绝大部分卡片不可见 | 登记，**未修**（需要重新定义窗口大小口径） |
| 2 | **Slint 侧没有鼠标滚轮 / 拖拽滚动** | 本轮把横向 strip 改成手动平移 ⇒ 滚轮事件源一并没了 ⇒ 只能靠键盘移动选中项带动窗口起点 | 登记，**未修**（要么把滚轮事件接回桥接层，要么接受键盘唯一） |
| 3 | **Tauri 侧滚动是「窗口相对内容」语义**（`scrollLeft = 窗口起点 × 步距`） | 窗口起点较靠后时，与浏览器原生滚动叠加 ⇒ 位置错位 | 登记，**未修**（本轮只把常量从「卡宽」改成「步距」，**语义未动**；顺带修掉了让它对不上的 CSS 盒模型缺陷 ⇒ 见 §11.2 第 6 条 ⇒ 换算现在与实测步距一致） |
| 4 | **strip 位于中部，不是设计候选 §3.1 写的「底部停靠」** | 与设计候选不一致 | 登记，**未修** |
| 5 | **窗口偏高**（内容只占上半部分，下方留白） | 观感 | 登记，**未修** |
| 6 | **视觉基线覆盖不到预览打开态** | 采集器渲染基线时**不带** `--preview-open` ⇒ A 项的视觉回归抓不到 | 登记，**未修**（采集器要加一个带预览的基线档） |
| 7 | **离屏渲染器默认不带系统字体** | 基线不含中日韩字形 ⇒ CJK 回归抓不到 | 已在硬门文档登记为未测项（本轮沿用，未变） |
| 8 | **旧证据 JSON 删不掉**（本会话文件系统拒绝 unlink） | 仓内同时存在两份证据，旧的已与源码不同步 | 登记 ⇒ **以文件名最新那份为准**（守卫也是这么取的） |
| 9 | **哨兵语料下标题与内容预览同值** | ⇒ parity 的「预览打开态」层能发现「预览没打开」，但**发现不了**「bridge 把内容预览错接成标题」——两个候选会一起错、比对照样通过 | 登记，**未修**（语料族的标题与预览是**不同值** ⇒ 改判据用语料可解，但会动契约层语料口径 ⇒ 单独一轮做） |
| 10 | **chromium 渲染器那份基线已陈旧** | `baseline/tauri-chromium.png` 是上一轮用 **Chrome for Testing** 渲染器采集的；本轮采集器**优先用 headless shell**（那个 app bundle 在本沙箱**起不来** ⇒ Mach 注册限制）⇒ 本轮**无法更新**它 ⇒ 该文件与当前代码不同步 | 登记，**未修**（删掉它需要文件删除权限；本会话文件系统拒绝 unlink ⇒ 留档并在此标注） |
| 11 | **Tauri 侧没有自己的离屏帧路径** | ⇒ Tauri 的视觉基线只能来自**浏览器探针**；离屏帧只对 Slint 侧存在 | 登记（本轮已把 Tauri 的幽灵 `--render-frame` 旗标从白名单移除 ⇒ 它现在响亮失败） |
| 12 | **两侧卡片高度不是同一口径**（Slint 写死 `card-height: 56px`；Tauri 侧 `.memory-tile` **没有** `height` ⇒ 内容自适应） | 同一台机器、同一探针下 Tauri 卡片高**随字体族浮动 53~56px**（Times 56 / Helvetica 54 / Arial 53）⇒ Slint 的 56 只是一个具体取值，两边**不保证**一致 | 登记，**未修**（根因之一：Tauri 候选 `app.css` 用了 `var(--font-sans)` / `var(--font-mono)`，但这两个变量只在 `design/tokens.css` 里定义、候选自身既没定义也没链接 ⇒ 字体族解析到浏览器默认 serif ⇒ 高度随环境浮动） |

### 11.4 本轮的复现方式

```bash
# 1) 构建两个候选（**产物在仓库外**）
cd apps/ui-candidates && CARGO_TARGET_DIR=/tmp/cm3-t38 cargo build --offline

# 2) 同链路比对（状态层 + 渲染层 + **预览打开态**）+ 三层反向对照 + 令牌比对
cd /Users/iryke/Projects/ClipMemory3
CM3_SLINT_BIN=/tmp/cm3-t38/debug/clipmem-slint \
CM3_TAURI_BIN=/tmp/cm3-t38/debug/clipmem-tauri \
python3 Scripts/check-ui-candidates-parity.py

# 3) 离屏渲染一帧（**横向 strip + 预览打开态**）
#    ⚠️ 注入系统字体才有中日韩字形（离屏渲染器默认只有内嵌位图字体）
SLINT_DEFAULT_FONT="/System/Library/Fonts/Supplemental/Arial Unicode.ttf" \
  /tmp/cm3-t38/debug/clipmem-slint --render-frame /tmp/frame.ppm --theme light --corpus 60 --preview-open

# 4) 硬门证据采集（**先更新基线，再跑一次做比对判定**）
~/.venv/bin/python Scripts/collect-ui-hard-gates.py \
  --slint-bin /tmp/cm3-t38/debug/clipmem-slint \
  --tauri-bin /tmp/cm3-t38/debug/clipmem-tauri \
  --out docs/design/stage1-ui-hard-gates-evidence/2026-11-23-hard-gates.json --update-baseline
~/.venv/bin/python Scripts/collect-ui-hard-gates.py \
  --slint-bin /tmp/cm3-t38/debug/clipmem-slint \
  --tauri-bin /tmp/cm3-t38/debug/clipmem-tauri \
  --out docs/design/stage1-ui-hard-gates-evidence/2026-11-23-hard-gates.json

# 5) 判定表 ↔ 证据同步守卫
python3 Scripts/check-ui-hard-gates-doc.py
```

⚠️ **第 4 步要跑两次**：带 `--update-baseline` 的那次**不做视觉判定**（证据里是「未测」）
⇒ 只跑一次 ⇒ 判定表与证据不一致 ⇒ 守卫会报红。
