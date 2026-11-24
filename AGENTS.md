# ClipMemory 3.0 — 工作规约（AGENTS.md）

> 本文件是 **3.0 仓库**的工作规约，**每次会话注入**。
>
> ⚠️ **2026-11-16 建立。此前本仓没有 `AGENTS.md` / `CLAUDE.md`** ⇒ 会话注入的是 **2.x 的**
> `/Users/iryke/Projects/ClipMemory/CLAUDE.md`（Swift / SwiftUI、CryptoService、Sparkle 发版、
> Cask 打包、7 语种 README……）⇒ **极易误判「正在改 2.x」**。
> ⇒ **动手前先确认仓库归属**：`pwd` + `git remote -v`。

---

## 0. 仓库身份与边界（先读这条）

| | **3.0（本仓）** | 2.x（另一个仓） |
|---|---|---|
| 路径 | `/Users/iryke/Projects/ClipMemory3` | `/Users/iryke/Projects/ClipMemory` |
| 远端 | `irykelee/clipmemory3`（私有） | `irykelee/clipmemory` |
| 技术栈 | Rust workspace（`core` + `platform/*` + `tools/*`） | Swift / SwiftUI / XcodeGen / SwiftLint |
| 阶段 | 重置中，**阶段 0** | 2.10.0 生产版 |

- **2.x 是只读的**：可以读、可以从源码构建来取证，但**不改它**。
  G0-1 冒烟就是把 2.x 构建成 2.10.0 当**被测对象**，证据落在**本仓**
  `docs/design/stage0-smoke/2026-11-16/`。
- 本仓与 2.x **无共享代码、无子模块、无交叉构建**。3.0 是 **v3 独立建库**（总纲 §6.2）。

## 1. 唯一决策来源

`docs/design/v3.0-reset-plan.md` 是 3.0 的**总纲**：
§1 决策摘要 · §4 核心规则 · §5 UI 选型 · §6 存储与迁移 · §7 阶段与门表 ·
§8 UI 与设计语言约束 · §12 风险登记 · §13 未决事项 · §14 命令与证据要求。
**冲突时以总纲为准**；本仓其它文档是总纲的展开，**不是平级来源**。

设计侧的三个单一来源（**不得另起第二份**）：

| 内容 | 唯一来源 |
|---|---|
| 令牌**值** | `design/tokens.css` |
| 键盘 / 交互契约 | `design/interaction.md` |
| 角色定义 + 取值出处 + 定稿结论 + 遗留项 | `design/design-tokens.md` |

**视觉语言 = A · Local Slot；信息架构 = B · Continuum**（用户 2026-11-15 拍板的混合方向）
⇒ 不得混用两套；**材质层（玻璃 / 投影）整层删除**；状态色由**平台原生语义色**承担。
构成表、淘汰理由、不再维护声明、遗留项 LEG-1…7 ⇒ `design/design-tokens.md` §7。

## 2. 阶段与门（总纲 §7）

阶段 0 → 1 → 2 → 3 → 4 → 5。**每阶段必须独立可演示、可回滚。**

当前状态（2026-11-16）：

| 门 | 状态 |
|---|---|
| G0-1 | ⚠️ **未满足** —— 2 PASS / 5 部分 / 1 N/A（2 焦点恢复）/ 2 SKIPPED（8 锁屏、9 多显示器）。**过门口径（2026-11-16 用户拍板）**：「PASS **或** 已登记迁移约束」⇒ 可结案，**SKIPPED 不再一票否决** ⇒ 第 **9** 项（多显示器，本机单屏 ⇒ 硬件不具备）**已登记为迁移约束**（🟡 低；兜底 = 阶段 3 的 **G3-2** 重验），第 **8** 项**待补做** ⇒ **口径已定 ≠ 已过门**，状态仍是「未满足」 |
| G0-2 | ◐ 部分完成（**2026-11-16 续：两个代码缺口已闭合** —— ✅ 图片写回路径已补齐（`Payload` 四变体 + `write_back` 四分支 + 探针图片哨兵往返 `image_roundtrip_ok`，CI 硬断言）；✅ 「原始表示差异清单」已产出（[`stage0-raw-representation-matrix.md`](docs/design/stage0-raw-representation-matrix.md)），探针连做四次 `get()` 枚举四种原生表示。⏳ 仍缺**用户真实内容**的三平台样本 ⇒ 状态仍「部分完成」） |
| G0-3 | ⛔ 未完成 |
| G0-4 | ⛔ 未完成 |
| G0-5 | ⚠️ 未满足（Wayland 需真实桌面实测；⚠️ 探针的 `display_server` 是**环境变量推断** ≠ arboard 实际后端 ⇒ 报 "wayland" 不算证据） |
| G0-6 | ◐ 部分完成（**10K 语料契约已落**（固定种子确定性生成、`corpus_sha256` 机器可校验）+ **一次性能基线已采** + **参考硬件信息 / 2.x 安装包体积已采**（2026-11-17，只读采集，证据 `docs/design/stage0-perf/2026-11-17/`）；仍缺**应用级**基线 —— 冷启动/常驻内存/空闲 CPU/列表滚动帧时间/3.0 安装包体积；**2026-11-17 更新**：core 最小可运行链路已落地 ⇒ **3.0 侧已有链路级实测数**（10K 插入 / 保存 P95 / 搜索 P95，见 `docs/design/stage1-core-minimal-chain.md`）⇒ 但**链路级 ≠ 应用级**，**不得**填进 §11 的 3.0 目标栏（那属 G2-4/G2-5）；**2.x 侧**那 5 项按用户 2026-11-20 拍板**降级为「参考基线」⇒ 不再采集**） |
| G1-2 | ⛔ **未满足**（2026-11-23 评估已完成，判定未满足）—— 硬门的**评估部分已完成**（两个候选的逐项判定 + 机器可复现证据，见 [`docs/design/stage1-ui-hard-gates.md`](docs/design/stage1-ui-hard-gates.md)）⇒ **两个候选都还有未测项**（三平台 / 真机 IME / 真实 AT / 7 语种 / Slint 基线 CJK）⇒ **不满足**「全项通过」⇒ **不出选型 ADR** ⇒ **阶段 1 不放行**；放行判定、阻塞项清单与关闭条件见 [**放行判定 ADR（ID-V3-0012）**](docs/design/stage1-release-adr.md)；并排样稿只作「实现差异展示」，**不作**选型依据 |
| G1-6 | ◐ 部分完成（深浅色重拍未做） |
| **G1-7** | 🟢 **已定稿**（2026-11-16，令牌值已落盘） |
| **G1-8** | 🟢 **已定稿**（主窗口形态：双形态 + 手动切换 + 零预留） |

⇒ **G1-7 / G1-8 未定稿不得进入阶段 3 的生产垂直切片**（现已满足）。

## 3. 核心规则（总纲 §4.2，不可协商）

1. `core` 不 import 任何 UI 工具包，也不直接调用 Keychain / DPAPI / Secret Service / 系统剪贴板。
2. UI 只通过 command/query 获取不可变快照，不直接执行 SQL，不持有数据库锁。
3. 所有写操作进入**单写者串行命令流**；读取使用一致快照；锁定、退出、窗口关闭必须取消或排空相应任务。
4. 剪贴板回调只产生事件，**不在 OS 回调线程中**解密、搜索或写库。
5. 剪贴板条目保留原始表示与元数据；跨平台内部模型不得把富文本、HTML、图片或文件静默压成纯文本。
6. `unsafe` 目标为 0；确需使用时必须有隔离契约、审计记录和针对性测试。
7. 异步运行时、SQLite 绑定和具体 crate 在原型阶段确定并**锁定版本**，不以「最新」替代适配性验证。

**机器强制**（两台，缺一不可）：
· `Scripts/lint-core-dependencies.py` —— **core 无任何依赖** ＋ **每个 platform crate
  都声明了 core 依赖**
  （用标准库 `tomllib` 这个**真正的 TOML 解析器** ⇒ 根级点号键 / 根级内联表 /
  BOM 这些「手写行扫描的真绕过口」在结构上不存在；脚本**自带自测**，
  检测逻辑失灵时它拒绝给出结论）⇒ 违反即该脚本退出非 0（CI 的 `lint` job 会红）。
· `core/tests/architecture.rs` —— 平台层不重定义 core 类型 / 平台层的源码**真的用了**
  core 的类型
  ⇒ 违反即 `cargo test` 变红。core 的**受保护类型名集合是从 `core/src` 推导**的
  （不是手抄清单 ⇒ core 新增类型自动受保护），并用「**平台层 import 的名字
  必须在推导集合里**」做交叉验证 ⇒ 扫描器失灵会当场暴露。
· ⚠️ **两台守卫都有「牙齿」是**机器可复核**的**：
  `python3 Scripts/architecture-mutation-suite.py`（**架构守卫变异套件：**14 条变异**）<!--cm3-count:arch-mutations=14-->
  ⇒ 注入违规必须报红 / 注入了不该算违规的东西必须保持绿 / 改坏守卫自己必须抓不到已知违规。
  ⇒ 「守卫恒绿」这种失效形态**当场**暴露 ⇒ 结论不靠「相信我」。
· **条数契约**（`Scripts/check-count-contracts.py`）：文档里每一处「条数声明」
  都必须与**代码里的真值**一致 ⇒ 副本由**扫描发现**（不是逐个登记）、
  真值由 owner 脚本读出 ⇒ **新增副本不再失明**（忘了绑定 ⇒ 残留扫描当场报红）。
  ⇒ **三条硬规矩**（第十九～二十三轮核验实测出来的，破了就是假绿）：
  · **一行里的同一单位数字必须全部一致** —— 多个同单位数字**且值相同** ⇒ 允许
    （允许重复陈述）；**值不同** ⇒ 判红
    （无法判定哪一处是声明时，不许假装通过）⇒ 文档措辞必须收敛；
  · **代码里不许有手写的条数常量** —— 承诺**只存在于文档**，
    真值一律**现算**（`len(...)` / `sum(...)` / 用例登记表的条数）
    ⇒ **「这个比较会不会执行」这个问题从机制上消失**
    （第二十～二十三轮：静态活性分析连续三轮各被找出 4/4/6/2 个绕过口
    ⇒ 「证明某个比较会执行」在 Python 里**不可判定** ⇒ 继续补洞是必输的游戏）；
    ⇒ 判定是**纯语法**事实，不需要任何控制流推理：
      `NAME = <整数字面量>`（**任何进制**写法都算：`14` / `0x0E` / `1_4`）
      赋给计数样名字（`COUNT` / `TOTAL` / `NUM` / `ITEMS` / `ASSERTIONS` / `CASE`）
      ⇒ 报红；**某个套件的真值属性**不是「由数据推导」的 ⇒ 报红
      （「由数据推导」＝ `len`/`sum` 调用，或字面量列表/元组，
      或指向另一个「由数据推导」的名字 ⇒ **传递**解析）；
  · **每个套件的条数真值都必须是「现算」的** —— 版式套件的条数来自它的
    **用例登记表**（模块体**只登记、不执行** ⇒ 导入即数得出）
    ⇒ 加一个用例 ⇒ 文档当场过期 ⇒ 报红。
  · **登记 ≠ 执行，必须逐条对得上**（第二十四轮 F-1 的修法）——
    **版式套件**跑完时核对「**登记在册的用例集合 ≡ 实际执行的用例集合**」
    （条数相等 **且** 名字/kind 集合恒等）
    ⇒ **「登记了却没执行」**与**「绕过登记直接执行」**两条都当场报红；
    守卫侧另有「**owner 导入期纯度**」检查（导入后执行记录必须为空）
    ⇒ 导入期就跑过用例 ⇒ 当场报红。
    ⇒ ✅ **现在还有真正的外部见证**（第二十七轮，取代上一版的语法代理 ⓪b）：
      独立的 **`Scripts/check-layout-suite-execution.py`**（**另一个文件** ⇒ 套件改不动
      它的判定逻辑）**亲自执行**版式套件，用**见证方自己装的观察器**记录
      「哪些已登记用例的 runner 真的被调用了」与
      「**被测守卫真的被执行**了几次（按被 spawn 脚本的 **sha256 逐位校验**
      ⇒ **诱饵进程不算数**）」⇒ **自己算差值**（登记 − 实际调用）
      ⇒ **不依赖套件的任何自报数字** ⇒ 套件把执行截断成子集、或把 runner 换成
      空操作并伪造记录 ⇒ **当场报红**
      ⇒ ⚠️ **单一执行路径**（守卫**检查 ⓪d**）—— ⚠️ **准确表述**（第二十八轮核验修正）：
      ⇒ ⓪d 核对两件事：① 工作流里**不得**出现版式套件的引用（子串扫描）；
        ② 工作流里**必须**存在**恰好**一条 `run: python3 Scripts/check-layout-suite-execution.py`
        （**正向要求** ⇒ 把见证步骤换成包装脚本 ⇒ 立刻报红 ⇒ 核验实测的 Critical-1 已堵）。
      ⇒ ⚠️ **不要**再写「全仓库只有一条执行路径」—— ② 只保证**工作流内容**长这样，
        **不是**可达性分析（扫描面限制见支持矩阵 G17 的残余登记）。
      ⇒ ⚠️ **第二十九轮加：见证还要报告仓库守卫的「前/后 sha256」**
      ⇒ 套件在运行期间改掉仓库里那份守卫 ⇒ 前后不同 ⇒ 当场报红
      ⇒ （背景：第二十八轮核验实测套件可把被测对象换成「幽灵」并永久弱化仓库里那份）
      ⇒ ⚠️ **第二十八轮加：守卫不只看见证脚本的退出码，还要核对它的「报告」**
      ⇒ 见证必须打印契约行 `CM3-WITNESS total=… non_selftest=… executed=… suite_rc=… status=…`
      ⇒ 守卫拿**自己独立算出**的期望值**逐字段核对**
      ⇒ 见证被改成**空操作**（`sys.exit(0)`）或**谎报数字** ⇒ 当场报红
      ⇒ 背景：第二十八轮我方自测实测过「空操作见证 + E1 链 ⇒ 守卫与 CI 全绿、
        套件只跑 20 项」的完整逃逸 ⇒ 见证能力**可被静默撤销** ⇒ 已修
      ⇒ ⚠️ 代价：见证要真跑一遍套件 ⇒ 守卫默认模式约 11～14 秒、变异套件约 6～13 分钟
        （**区间**，口径与支持矩阵 **G21** 一致：清单里 5 条是**嵌套**变异
        （内层再跑一整轮套件）⇒ **实际执行量远大于清单条数**
        ⇒ ⇒ **不能**按「条数 × 单条耗时」推 ⇒ ⇒ 只能给**区间**；
        **实测散布很大**（历轮 5m39s / 5m50s / 6m10s；本轮 11m18s ⇒ 同量级差近 2 倍）
        ⇒ ⇒ 下限取历史最低、上限留足余量 ⇒ 本轮**实测见提交说明**）
        ⇒ ⚠️ **第三十三轮独立核验 L-2【Info】订正**：该区间**只覆盖独占执行**
        （核验员独占复测 7m05s ⇒ 落在区间内；守卫独占复测 12.60 / 12.69 / 12.80 s）；
        与其它重负载任务并发时实测约 **21 分钟**（争用值 20m57s / 21m09s）
        ⇒ **引用该区间时请注明是否独占**。
      ⇒ ⚠️ **第三十轮加：见证的哈希覆盖扩到冻结清单**
        ⇒ 清单也是版式守卫的**输入** ⇒ 它在见证期间被改掉 ⇒ 同样报红。
    ⇒ ⚠️ 上一版这里写的是「绕过登记直接执行的代码**不在**守卫管辖范围」
    —— **实测那是覆盖回退**（后果可以是「套件总数从 129 变成 4 而 rc 仍为 0」，
    而且那条链用的是**已登记**的代码 ⇒ 旧措辞压根管不到）。
    ⇒ ⚠️ **覆盖域限制（如实登记）**：这层核对**只覆盖版式套件**
      （其它套件**没有**「登记 ⇔ 执行」核对 ⇒ 它们若分家，本守卫**看不见**）；
      「导入期纯度」**只看** owner 模块的 `results` 属性（其它形式的导入期执行痕迹
      **不在**管辖范围）；**执行记录本身可被伪造**（runner 直接 append 一条「OK」）
      ⇒ 覆盖被悄悄丢掉而条数契约**仍成立** ⇒ 属**代码审查**事项；
    ⇒ ⚠️ **第二十七轮补记**：外部见证**只覆盖版式套件**；见证跑的是
      「**见证脚本进程内**」的那一份 ⇒ 套件**能察觉**被见证并分叉 ⇒
      **分叉即自证**（少跑 ⇒ 报红）；「直接跑套件」那条路由**检查 ⓪d**堵死。
      ⇒ 残余：见证的**计数器**住在见证方进程里 ⇒ 刻意去找它的对手**理论上能篡改**
      ⇒ 如实登记（属**代码审查**事项）。
      ⇒ ⚠️ **第二十九轮**：守卫的**三个入口已拆成三个文件**
      ⇒ （`check-count-contracts.py` / `-self-test.py` / `-mutation-runner.py`）
      ⇒ 守卫本体被替换成空操作 ⇒ 两个独立入口**响亮失败**（第二十八轮核验的 High-3 已堵）。
      ⇒ **第二十八轮再登记**：见证脚本**与被见证者同仓** ⇒ **同改两处**的对手
      ⇒ 若把见证**谎报成正确的数字**而实际没跑 ⇒ 守卫**看不出来**
      ⇒ 如实登记 ⇒ 堵死它需要**外部锚点**（CI required check / 独立评审）⇒ 当前不可用。
  · ⚠️ **第三十轮：判定逻辑必须住在「被审对象」之外**（第二十九轮核验 High-1 的修法）
    ⇒ **只改守卫本体一个文件** ⇒ 把守卫换成**良构假实现**（假的清单 + 两个产出契约
      齐全的假函数）⇒ **三个 CI 步骤全绿** ⇒ 文档承诺的条数变成谎言。
    ⇒ 现在：
      · **变异套件的实现**搬进 **`Scripts/count-contracts-mutations.py`**
        （**自包含 ⇒ 不 import 守卫本体**）⇒ 守卫**单向 import** 它读 `len(MUTATIONS)` 真值；
      · 变异入口**直接 import 实现文件**跑套件 ⇒ **不采信守卫本体的任何自报**；
      · 自测入口**自己执行**守卫的断言清单 ⇒ **不再调用 `guard.self_test()`**；
      ⇒ 守卫被换成假实现 ⇒ **每条变异都看不到守卫报红** ⇒ 套件 rc=1 ⇒ **CI 红**
        （变异 M44 就是这条的牙齿证明）。
    ⇒ ⚠️ **第三十轮如实登记的 R-1**：**自测步**可被「**连断言清单都伪造好**」的假守卫骗过
      ⇒ 断言清单住在守卫本体 ⇒ 假守卫自带一份「全 True」的清单 ⇒ 自测步**会绿**
      ⇒ ⇒ **抓它的是变异步**（实现已搬出守卫本体）⇒ **如实登记**。
    ⇒ ⚠️ **第三十轮：见证报告的 artifact 锚定**（第二十九轮核验 Critical-1 的修法）
      ⇒ 见证步骤可以被换成**永不执行的诱饵** ⇒ 「工作流里有这一步」只是**一行文字**
      ⇒ 现在见证**成功后**把报告写到文件里 ⇒ 工作流**必须消费它**（`test -s`）
      ⇒ 诱饵没跑 ⇒ 报告不存在 ⇒ CI 红；⓪d′ 要求见证调用**恰好一条** + 消费**恰好一条**。
    ⇒ ⚠️ **第三十轮如实登记（第二十九轮核验 Medium-1）**：**再换一个文件**
      （把自测入口或变异入口换成 `sys.exit(0)`）⇒ **该 CI 步骤会静默变绿**
      （旧文档写「会报红」是**说反了**，已订正）⇒ 唯一有效的堵法是**仓库外的锚点**
      （CI required check）⇒ 私有仓 + 套餐限制**当前不可用**（403）⇒ 如实登记。
  · ⚠️ **第三十一轮：「N 条真跑了」不再由被审实现自报**（第三十轮核验 F-1 的修法）
    ⇒ 第三十轮核验**实测**：把 `Scripts/count-contracts-mutations.py` 改成
      「**不真跑变异**、只产出契约齐全的成功行」（手术式**只改 2 行**）
      ⇒ **三个 CI 步骤全 rc=0** ⇒ 而**一条都没真跑过**。
    ⇒ **根因**：该实现文件同时握着**真值 + 执行器 + 「N 条真跑了」的唯一证据**
      ⇒ 证据住在**被审文件内部** ⇒ 仍是**自证**（版式套件有外部见证，条数契约的
      变异套件**没有** ⇒ **结构性不对称**）。
    ⇒ 现在：**变异套件入口**（`check-count-contracts-mutation-runner.py`）
      **自己装子进程观察器** ⇒ 只记**事实**（`argv` / `cwd` / 被 spawn 脚本**在那一刻**的
      内容 `sha256` / 退出码 / 输出）⇒ 入口**自己算**「观测到的执行总数」与
      「每条变异各自的证据（rc≠0 + 该条变异自己的预期文案）」
      ⇒ 实现自报「N/N」**不再**被采信为「N 条真跑了」。
    ⇒ 只改**实现文件**一个 ⇒ 观察器只看到 **1 次**真实执行（baseline 那次绿跑）
      而**应有 37 次** ⇒ 入口 rc=1 ⇒ **CI 红**
      （变异 **M47**＝伪造实现、**M49**＝诱饵 spawn ⇒ 入口必须报红 ⇒ 牙齿证明）。
    ⇒ ⚠️ **第三十一轮：报告消费的检测改整行精确匹配**（第三十轮核验 F-2 的修法）
      ⇒ ⓪d′ 原先用 **token 子串匹配**判消费步骤 ⇒ 与见证调用的**整行精确匹配**不对称
      ⇒ `echo "（诱饵）test -s $CM3_WITNESS_REPORT …"` 能骗过静态检查
      ⇒ 而见证步同时是诱饵时 ⇒ 报告从未生成 ⇒ **整个 job 全绿**（实测）。
      ⇒ 现在两侧**对称**（逐字相同才算）⇒ 诱饵不算数 ⇒ 报红（变异 **M48**）。
    ⇒ ⚠️ **覆盖面要说准**（第三十轮核验的批评，本轮照办）：
      本机制**只覆盖**「只改**守卫本体**」与「只改**实现文件**」两种单点失守；
      ⚠️ **替换入口文件**（变异入口 / 自测入口）⇒ **该 CI 步骤静默变绿**
      ⇒ 其余步骤**不依赖它** ⇒ 三个步骤会**一起变绿**
      ⇒ 需**仓库外锚点**（CI required check）⇒ 当前不可用（403）⇒ **如实登记**。
    ⇒ ⚠️ **第三十一轮如实登记**：观察器住在见证方进程里（同版式见证）⇒ 刻意找它的
      对手**理论上能篡改**；观察器只认「被 spawn 的脚本内容」⇒ 「跑了守卫却没做断言」
      这类**语义造假**看不出来（属**代码审查**事项）；观察器与实现**同仓** ⇒ **同改两处**
      的对手仍能骗过对账 ⇒ 需**外部锚点**（不可用）。
  · ⚠️ **第三十二轮：「跑的是什么 / 该跑出什么 / 怎么做」都必须住在被审对象之外**
    （第三十一轮独立核验 F-1 的修法）
    ⇒ 第三十一轮核验**实测**：v6 把「**执行次数**」搬出了被审对象，但
      「**每条变异该跑出什么**」（编号 / 目标脚本 / 期望文案）仍取自**被审文件自己的**
      `mut.expect` ⇒ 攻击者把清单换成「**同一条场景的多份拷贝**」
      （拷贝份数 = 清单条数 ⇒ **条数不变** ⇒ 抓它的只有锚点这一关）
      ⇒ 套件照样「N/N 全绿」+ 观察器照样看到 N 次真实执行 + 一对一匹配也过得去
      ⇒ **三个 CI 步骤全绿**，而其余场景**从未被执行**
      ⇒ 逐文件 sha256 核对：**只有 1 个文件与原仓不同** ⇒ 确属单点失守。
    ⇒ ⚠️ **我方自查发现的「同一个族的另一个口」**：只钉「清单三列」**还不够**
      —— **apply 函数体**与**它调用的辅助函数**都不在锚点里
      ⇒ 攻击者把整个实现文件重写成「伪造的 apply」（让守卫报出**同一句**期望文案）
      ⇒ 锚点照样相符 ⇒ 套件照样全绿 ⇒ **「只改实现文件一个」仍能骗过**。
    ⇒ 现在：变异套件**入口**用**内容锚点**钉住「**整个实现文件的 token 流**」
      ⇒ 清单 / apply 体 / 辅助函数 / 期望文案 **任何一处**被改（哪怕条数不变）
      ⇒ 锚点不符 ⇒ 入口报红 ⇒ **CI 红**
      （变异 **M50**＝清单换成同一条场景的多份拷贝 ⇒ 牙齿证明）。
    ⇒ ⚠️ **为什么用 token 流**（不是文件字节、也不是字节码）：
      · 文件字节 ⇒ checkout 的换行归一化（CRLF）会让**同一份代码**在两台机器上哈希不同
        ⇒ **CI 恒红**；
      · 字节码 ⇒ **跨 Python 版本不同**（3.12 vs 3.14）⇒ 同一份源码两版哈希不同
        ⇒ **CI 恒红**；
      · token 流 ⇒ 对换行 / 缩进 / 注释免疫，且**跨版本稳定**
        （**实测**：3.14.10 与 3.12.16 下 token 流**逐条相同** —— **0 行差异**；
        而 token **编号**两版**不同** ⇒ 摘要必须用 token **名字**而不是编号。
        ⇒ ⚠️ **不写死 token 条数**（它随实现文件改动而变 ⇒ 必然腐烂；本处曾写
        「4430 个 token」⇒ 实现文件加一轮改动后即陈旧）；
        **复算方法**：两版各跑 `python3 Scripts/check-count-contracts-mutation-runner.py --print-anchor`
        ⇒ 两行输出**逐位相同**即证明跨版本稳定（token 条数请自行现算，**不要写死在文档里**））。
    ⇒ ⚠️ **维护代价（如实登记）**：改动实现文件（新增/改写任何一条变异、辅助函数……）
      ⇒ 锚点必然不符 ⇒ 入口**响亮报红**
      ⇒ 跑 `python3 Scripts/check-count-contracts-mutation-runner.py --print-anchor`
      回填 ⇒ **改一处必然要改两处**（这是「锚点」的代价，也是它的价值）。
    ⇒ ⚠️ **第三十二轮：观察器每一关都加了专属标签** ⇒ 期望串可**精确命中是哪一关**
      （`[锚点]` / `[归因]` / `[不在基准]` / `[内容变了]` / `[绿跑次数]` / `[逐条]` / `[总次数]`）
      ⇒ **七个标签在守卫与自测的绿色输出里 0 命中**（**实测**）
      ⇒ 断言不会退化成「变红即可」。
      ⇒ 三条「入口靶」变异各钉一关：M47 → `[绿跑次数]`、M49 → `[不在基准]`、M50 → `[锚点]`
      ⇒ **实测三者各自的标签都命中 ⇒ 判别力成立**（旁因顶不到包）。
    ⇒ ⚠️ **第三十二轮口径订正**（第三十一轮核验 F-2 / F-3 的实测）：
      · 「只改实现文件 ⇒ 观察器看到 **0 次**真实执行」⇒ 实测是 **1 次**（baseline 那次绿跑）
        ⇒ 正确说法：「只看到 1 次而**应有 37 次**」；
      · 代价区间「6～8 分钟」**不自洽**（实测 5m39s / 5m50s 都低于下限）
        ⇒ 改成「**约 5～8 分钟**」（推导 36 条 × 每条约 9～14 s ⇒ 5.4～8.4 min；
        本轮**实测 6m10s**（本机 3.14，36/36 全绿）⇒ 落在区间内）。
        ⚠️ **该区间已被 G21 取代**（第三十三轮：变异 36 → **37** 条）。
    ⇒ ⚠️ **第三十二轮：M36 / M39 的期望串改用「只在红时才出现」的片段**
      （第三十一轮核验 F-4 的实测）：M36 的「导入期」、M39 的「不许直接跑」
      在守卫**绿色输出**的检查横幅里就已存在 ⇒ 子串匹配会命中 ⇒ 断言退化为「变红即可」
      ⇒ 现在分别取「在\*\*导入期\*\*就执行了」「工作流\*\*直接跑\*\*了」⇒ 判别力恢复。
    ⇒ ⚠️ **第三十二轮如实登记（R-9）**：把 `stage0.yml` 里那**三行 CI 步骤删掉**
      ⇒ **没有任何门禁发现**（实测）⇒ 且 R-3 的堵法「CI required check」对这一形态**无效**
      （job 还在、步骤没了 ⇒ required check 依然绿）⇒ 需**仓库外的锚点**（不可用，403）。
    ⇒ ⚠️ **第三十二轮如实登记（R-10）**：锚点与实现**同仓** ⇒ **同改两处**仍能骗过；
      锚点只证明「代码没变过」，**不能**证明「代码测的东西是对的」
      ⇒ 「apply 体被改成语义等价但测不到东西」的**语义造假**仍属**代码审查**事项。

  · ⚠️ **第三十三轮：锚点必须在「导入被审对象之前」计算**（第三十二轮核验 F-1【High】 的修法）
    ⇒ 第三十二轮核验**实测**：入口原先的顺序是「**先 import 被审文件**、后算锚点」
      ⇒ 被审文件只要在**导入期**改写 `hashlib.sha256`（或 `__main__.canonical_source_digest`）
      ⇒ 锚点就**算出钉死值** ⇒ **单文件攻击 ⇒ 三个 CI 步骤全 rc=0**（核验员实测）
      ⇒ ⇒ 「只改实现文件一个 ⇒ CI 红」这条**主口径被单文件证伪**。
    ⇒ 现在锚点改在 **`main()` 的最开头**算 ⇒ 导入期副作用**来不及生效**。
    ⇒ ⚠️ **配套：runner bootstrap 摘掉 `sys.path[0]`**（防「标准库影子」）：
      本文件以 `python3 Scripts/xxx.py` 运行 ⇒ **脚本所在目录会进 `sys.path[0]`**
      ⇒ 仓库里放一个 `Scripts/hashlib.py` 就能**劫持**标准库模块
      ⇒ 攻击者**单加一个文件**就能让锚点计算失真
      ⇒ ⇒ 文件最前只 `import sys`（**内建**模块 ⇒ 仓库文件影子不了它）
      ⇒ 然后 `del sys.path[0]` ⇒ 之后所有 import 拿到的都是**真标准库**。
    ⇒ ⚠️ **配套：自报与证据分通道**（第三十二轮核验 F-3【Info】 的延伸，我方自查发现）：
      **分流点落在套件内部**（**不是**「整套件输出改投 stderr」）：
      · 套件的**判据产出**留在 **stdout**（绿 ⇒ 总结行；红 ⇒ 失败的一行式判定「❌ Mxx 不符合预期」）；
      · 套件的**过程细节**走 **stderr**（进度行、**逐条 ✅ 回显**、**失败明细**、**证据转储**）。
      ⇒ 观察器逐条匹配**只认 stdout** ⇒ 套件那几行**回显期望串**的自报**不在 stdout**
      ⇒ **不再能顶包** ⇒ 标签判别力为真。
    ⇒ ⚠️ **第三十三轮我方自测实测的回归（已修）**：第一版修法是「**整套件输出改投 stderr**」
      ⇒ 那会把**失败的一行式判定**也搬走 ⇒ 变异 **M44** 的证据链断裂
      ⇒ 套件自身全绿、而外层观察器「逐条」关报红
      ⇒ ⇒ **分流点必须落在套件内部**（教训：**Info 级不等于必须动代码；加码前必须先证明
      不破坏既有判据** —— F-3 原文写明「**不构成缺陷**」⇒ 本轮按 Info 自行加码才踩了这个坑）。
    ⇒ ⚠️ **配套：锚点诊断先于「套件 rc」早退**（第三十二轮核验 F-2【Info】）：
      套件不绿时**也**报锚点不符 ⇒ 不再丢诊断线索。
    ⇒ ⇒ 变异 **M51**＝清单克隆 **＋** 导入期精准反制锚点计算 ⇒ 入口必须报红
      ⇒ **去掉修法 ⇒ M51 变绿 ⇒ 这条变异本身就是该修法的牙齿证明**（实测成立）。
    ⇒ ⚠️ **第三十三轮我方自测的三条牙齿实测（全部实测）**：
      · **M44**（把分流点搬回入口 = 本轮第一版修法）⇒ 观察器报「**[逐条] M44**」⇒ 牙齿成立
        ⇒ 且此时**套件自己仍自报全绿** ⇒ ⇒ **M44 天然只能被「外部观察器」抓住**
        （套件自身的逐条判定用 **stdout+stderr 合并** ⇒ 它**看不见**证据通道被改投 stderr
        ⇒ ⇒ 必须有一道**在套件之外**的观察器）；
      · **M50**（入口删掉锚点这一关）⇒ 套件判定「M50 不符合预期」⇒ 牙齿成立；
      · **M51**（锚点计算挪回「导入之后」）⇒ 套件判定「M51 不符合预期」⇒ 牙齿成立
        （且 M50 / M44 照常通过 ⇒ 旁因未污染判据）。
    ⇒ ⚠️ **M51 的三个实现坑（如实登记）**：① 伪造必须**只针对锚点前缀**
      （全量伪造 ⇒ 守卫自己的哈希也变 ⇒ baseline 红 ⇒ 期望串是**侥幸** ⇒ 判别力是假的）；
      ② 伪造 sha256 **必须把构造参数喂给真 sha256**（否则退化成空串摘要 ⇒ 守卫红）；
      ③ 前缀常量名必须写成 `_cm3_PREFIX`（抄成 `SOURCE_DIGEST_PREFIX`
      ⇒ 旧顺序下是**崩溃**不是绕过 ⇒ 牙齿无效）。
    ⇒ ⚠️ **第三十三轮如实登记（R-11）**：锚点与实现**同仓** ⇒ **同改两处**仍能骗过
      （沿用 R-10）；且**锚点只钉「代码没变过」**，**不**证明「代码测的东西是对的」
      ⇒ 「导入期反制」以外的**语义造假**仍属**代码审查**事项。

  ⇒ ⚠️ **第三十五轮（2026-11-20）：阶段 1 B 线第 3 步 —— 两个 UI 候选的「同链路外壳」**
    ⇒ 用户拍板「做 UI 外壳」⇒ **Tauri 2.12.7 / Slint 1.12.1** 两个候选各起一个空壳
      ⇒ 共用**同一份 core、同一套令牌、同一份键盘契约** ⇒ 让 G1-2 / G1-3 的对比**有可比性**
    ⇒ 新 crate `apps/clipmemory-ui-bridge`（**契约层**，进主 workspace，**只依赖 core**）：
      令牌现解析（`design/tokens.css` **不抄副本**）/ 不可变快照 / command-query 契约 /
      **单写者串行命令流**（`SerialWriter`：存储**只被写者线程持有**⇒ 写操作天然串行）/
      QuickBar 状态机（**纯函数**）/ **共享输入序列**（`trace.rs`）
    ⇒ ⚠️ **键盘契约从散文变成代码**：`tests/interaction_contract.rs` **16 个断言**
      （`design/interaction.md` §3.1 的「可测的绑定」+ §3.4 的「两候选跑同一份按键行为测试」）
    ⇒ ⚠️ **两个候选在独立 workspace**（`apps/ui-candidates/`，**不进主 workspace**）：
      **实测**两候选依赖树都**有声明 MSRV > 1.85 的包**（个数见下一行的机器校验）⇒ 进主 workspace 会打爆 msrv job
      ⇒ 候选依赖树：Tauri 外部包 **466** 个、声明 MSRV > 1.85 的 **30** 个；Slint 外部包 **592** 个、声明 MSRV > 1.85 的 **24** 个（**机器校验**：`check-stage0-doc-contracts.py` 的 `cand_deps` 契约族）
      ⇒ 代价：候选**不在主仓 `cargo test --workspace` 覆盖范围内**（⇒ 走自己的 CI job：`ui-candidates`）
    ⇒ 对比守卫：`Scripts/check-ui-candidates-parity.py`（**状态层**（视图 JSON）+ **渲染层**（规范化文本）
      两层逐字节比对 + **反向对照**（**真的再跑一遍比对逻辑**）+ 令牌 41 角色逐项比对）、
      `Scripts/check-ui-token-uniqueness.py`（候选源码零颜色字面量）
    ⇒ ⚠️ **本步不做选型**（总纲 §5.3：硬门通过后才出 ADR）⇒ 不给「哪个更好」的结论
    ⇒ ⚠️ **截图抓到两个真 bug（靠「跑出来 / 看出来」，不是靠文档）**：
      ① **Tauri 的 `--gui` 没跑 `standard_trace()`** ⇒ 两个候选的窗口**状态不同**
        （选中项落在不同行）⇒ 而规范化文本比对**抓不到**（它比的是 dump 路径，不是 GUI 路径）
        ⇒ 修法是**改机制**：三条路径共用一个 `terminal_session` ⇒ GUI 与 dump **不可能再分家**；
      ② **对比脚本的「反向对照」是自证**（只确认「字符串变了」，**比对逻辑从未被执行**）
        ⇒ 改成**真的再跑一遍比对逻辑**（实测：弄坏比对逻辑 ⇒ 脚本 rc=1）
    ⇒ ⚠️ **两候选的参数名现已完全一致**
      （`--dump` / `--canonical` / `--dump-json` / `--tokens` / `--gui`）
      ⇒ 原文档写「三个模式、形状一致」而实现里名字不同 ⇒ **文档 ≠ 实现**，已修
    ⇒ ⚠️ **`gen/schemas` 不入库**（Tauri 构建产物）⇒ 实测「移走 ⇒ 构建 RC=0 ⇒ 原样再生」
    ⇒ 设计文档：[`docs/design/stage1-ui-shells.md`](docs/design/stage1-ui-shells.md)
      （含**本轮实测抓到的 9 个真 bug**、门禁抓到的**四处不合格**、**残余失明区**，
        以及两张**实际渲染截图** `docs/design/stage1-ui-shells-evidence/2026-11-20-gui-{tauri,slint}.png`）

  ⇒ ⚠️ **第三十四轮（2026-11-20）：阶段 1 B 线第 2 步 —— CLI 版剪贴板管理器**
    ⇒ 用户拍板「**接真实剪贴板，做成能用的 CLI 版**」⇒ 新 crate `apps/clipmemory-cli`
      （bin 名 `clipmem`）⇒ 真实剪贴板 → 加密落盘 → 检索 → 取回写回，**端到端实测通过**
    ⇒ 设计文档：[`docs/design/stage1-cli-app.md`](docs/design/stage1-cli-app.md)；
      支持矩阵 **G22**
    ⇒ ⚠️ **core 的 `ClipboardPort` 新增 `capture_content()`**：
      `capture()` **刻意只给元数据**（隐私硬约束）⇒ 内容必须**显式**另取
      ⇒ 且必须**四种表示分列**（**不得**复用平台层的 `pick_primary`
      ⇒ 那会把「文本 + HTML」压成**只有 HTML**）
    ⇒ ⚠️ **原型级边界（如实登记）**：`arboard` **没有**变更监听 API
      ⇒ `watch` 是**轮询 + 内容比对** ⇒ 漏「复制完全相同的内容」；
      密钥落**文件**（不是 Keychain）；`copy` 只写回**文本**；
      HTML / 图片 / 文件列表的捕获路径**未实测**；跨平台**未实测**

## 4. 构建与检查

```bash
CARGO_TARGET_DIR=/tmp/cm3-main-target cargo fmt --all --check
# ⚠️ **cargo 产物一律出仓库**（本仓约定）⇒ CARGO_TARGET_DIR 指到仓库外
#   ⇒ 否则仓内会留下 target/，而它**已被 .gitignore** ⇒ **git status 看不见它**
#   ⇒ 「仓内干净」用 git 判定**恒为真**（第三十五轮第六轮独立核验 F-2 实测）
CARGO_TARGET_DIR=/tmp/cm3-main-target cargo clippy --workspace --all-targets -- -D warnings
CARGO_TARGET_DIR=/tmp/cm3-main-target cargo test --workspace --locked
CARGO_TARGET_DIR=/tmp/cm3-main-target cargo +1.85 build --workspace --locked   # MSRV（edition 2024 的最低要求）

# ⚠️ **本节（§4）跑完仓内不留 target/** ⇒ **两条路径**都要管住：
#   ① **直接的** cargo 命令 ⇒ 全部**显式钉了** CARGO_TARGET_DIR；
#   ② **间接调 cargo 的** Python 守卫（文档契约 / 扫描门 / 架构变异 / 性能采集）
#      ⇒ **各自在脚本内**把产物钉到仓库外
#      ⇒ ⚠️ 四家对「调用方**已设** CARGO_TARGET_DIR」的处理**不一样**（第八轮核验实测）：
#        · 文档契约 / 性能采集（stage0-bench）⇒ **尊重**调用方已设值（setdefault）
#        · 扫描门 / 架构变异 ⇒ **强制覆盖**成各自的仓库外临时目录（更保守 ⇒ 绝不落仓内）
#        ⇒ **实质结论一致**（产物都在仓库外）⇒ **差别已登记**，不是遗漏
#   ⚠️ **例外是刻意的、且只限「交互式探针」**（不是门禁 ⇒ 产物落在用户的 checkout
#     是普通 Rust 行为，不是仓库污染）：
#     · `README.md` 的两条 `cargo run --bin stage0-probe`
#     · `tools/stage0-wayland-probe/README.md` 的两条 wayland 探针
#     · `docs/design/stage0-support-matrix.md` 的两条 `cargo run --bin stage0-probe`
#   ⇒ **门禁 / 验收 / 复现**类命令一律钉（AGENTS §4、README 的本地门禁、
#     `stage1-core-minimal-chain.md` §6 验收表）⇒ 判据：**会不会被无人值守地反复跑**。

# 仓内**编译产物**守卫（**文件系统口径** ⇒ 不受 .gitignore 失明影响）
python3 Scripts/check-repo-artifacts.py            # 仓内无 target/；允许项必须**确实**被 gitignore
python3 Scripts/check-repo-artifacts.py --self-test # 该守卫的自测（分类 / 扫描 / ignore 判定有牙齿）

# 设计侧守卫
python3 Scripts/lint-main-window-layout.py                 # 版式守卫（G1-8，**已冻结**）
python3 Scripts/check-layout-suite-execution.py            # 版式套件的**运行时见证**（**CI 走这条**）⇒ 132 项变异验证（断言命中预期规则号）  # cm3-count:layout-mutation-items=132
python3 Scripts/measure-token-contrast.py                  # 令牌 WCAG 2.2 实测 + 文档 ↔ tokens.css 同步
actionlint .github/workflows/design-guard.yml .github/workflows/stage0.yml

# 架构守卫（core 无依赖；真正的 TOML 解析器 + 自带自测）
python3 Scripts/lint-core-dependencies.py
python3 Scripts/architecture-mutation-suite.py     # 架构守卫变异套件：**14 条变异**（CI 也跑）  # cm3-count:arch-mutations=14

# G0-6 证据 ↔ 文档数字同步（文档里的数必须能从证据 JSON 反查回来）
python3 Scripts/check-stage0-perf-evidence.py            # 同步契约（条数以脚本输出为准）
python3 Scripts/check-stage0-perf-evidence.py --self-test     # 守卫自带自测（用例数以脚本输出为准）
python3 Scripts/check-stage0-perf-evidence.py --mutation-suite # 性能证据守卫变异套件：**9 条变异**  # cm3-count:perf-evidence-mutations=9

# 文档里的**可重算数字** ↔ 实测值（依赖链包数 / 测试条数 / 明文标记数）
python3 Scripts/check-stage0-doc-contracts.py            # 同步契约（CI 的 doc-contracts job 跑）
python3 Scripts/check-stage0-doc-contracts.py --self-test     # 守卫自带自测
python3 Scripts/check-stage0-doc-contracts.py --mutation-suite # 文档契约守卫变异套件：**12 条变异**（CI 也跑）  # cm3-count:doc-contracts-mutations=12

# 文档里的**条数** ↔ 代码真值（**发现式**：全仓扫标记 ⇒ 新增副本不再失明）
python3 Scripts/check-count-contracts.py            # 条数契约（CI 的 doc-contracts job 跑）
python3 Scripts/check-count-contracts-self-test.py        # 守卫自带自测（独立文件）
python3 Scripts/check-count-contracts-mutation-runner.py  # 守卫的变异套件（独立文件，证明它有牙齿）

# 阶段 1 G1-2：**硬门证据采集** ＋ **判定表 ↔ 证据同步守卫**
#   ⚠️ **重采证据这一步仍只在本机跑**（要浏览器 ＋ 真实窗口 ⇒ 进不了 CI）；
#   ⇒ 判定表 ↔ 证据的对账（check-ui-hard-gates-doc.py）**已在 CI 里跑**
~/.venv/bin/python Scripts/collect-ui-hard-gates.py \
  --slint-bin <候选产物>/debug/clipmem-slint \
  --tauri-bin <候选产物>/debug/clipmem-tauri \
  --out docs/design/stage1-ui-hard-gates-evidence/<日期>-hard-gates.json
python3 Scripts/check-ui-hard-gates-doc.py             # 判定表 ↔ 证据 JSON 同步契约（**外加散文口径 pin**：判据实测能力 ↔ 文档措辞双向对账）
python3 Scripts/check-ui-hard-gates-doc.py --self-test # 守卫自带自测（改坏判定 / 塞实测数字 / 假 check id / 删口径句 / 过度声明 / **模拟判据回归** ⇒ 都必须被抓）
python3 Scripts/collect-ui-hard-gates.py --self-test    # 采集器自带自测（源码级判据有没有牙齿 ⇒ 注释骗不过它）
python3 Scripts/check-slint-motion-reachability.py   # 残余失明区可达性实测（真编译 Slint 编译器 ⇒ **重**；**已在 CI 里跑**）

# 明文扫描的两条判据（**不同源**：harness 自带的是 Rust 实现，这条是 Python 独立实现）
python3 Scripts/check-stage0-plaintext-scan.py --self-test   # 独立扫描器自测（CI 的 stage1-harness-budget job 跑）
python3 Scripts/check-harness-scan-gate.py     # 扫描门守卫变异套件：**3 条变异**（CI 也跑）  # cm3-count:scan-gate-mutations=3

# 阶段 0 helper 的「退出码不许说谎」自测（全部走 stub，绝不动用户剪贴板）
python3 Scripts/stage0/test-exit-codes.py --shell-only   # CI 跑这个（不依赖 Xcode）
python3 Scripts/stage0/test-exit-codes.py                # 本机全量（需要 swiftc）
python3 Scripts/stage0/mutation-suite.py --shell-only     # 变异验证（退出码自测变异套件：**10 条故障注入 + 1 条独立性断言**）  # cm3-count:exit-code-fault-injections=10  # cm3-count:exit-code-independence-assertions=1

# 性能语料契约（G0-6）：确定性重建 + 与入库 hash 逐文件比对
python3 Scripts/stage0-corpus.py verify \
  --manifest fixtures/perf-10k/manifest.json \
  --files fixtures/perf-10k/files.sha256
# 重新采集性能基线（会改写剪贴板？不会 —— 只跑探针的只读模式）
python3 Scripts/stage0-bench.py measure --out docs/design/stage0-perf/<日期>/<平台>-<profile>.json

# 阶段 0 人工测试 helper（Swift 源码，必须先编译；**二进制不入库**）
bash Scripts/stage0/build.sh            # → ${TMPDIR:-/tmp}/clipmemory3-helpers
# ⚠️ helper 的副作用分级见 Scripts/stage0/README.md —— 🔴 档会改剪贴板 / 发合成按键

# Wayland **独立**探针（独立于 arboard；只报「data-control 可用」，
# ⚠️ 永远不能证明「arboard 走了 Wayland」）
CARGO_TARGET_DIR=/tmp/cm3-main-target cargo run --features platform-common/wayland-data-control --bin stage0-wayland-probe
```

CI：`.github/workflows/stage0.yml`（阶段 0 能力验证）＋ `.github/workflows/design-guard.yml`（版式/令牌守卫）。
**job 清单以 workflow 文件本身为准**；下面这份副本由 `Scripts/check-ci-corpus-gate.py`
**逐项对账**（少一个 / 多一个 / 块过期 ⇒ 当场报红 ⇒ 副本烂不掉）：

<!-- cm3-ci-jobs:stage0.yml:begin -->
`lint` / `msrv` / `corpus-verify` / `perf-evidence` / `doc-contracts` / `ui-hard-gates` / `ui-candidates` / `stage1-harness-budget` / `wayland-feature-check` / `probe` / `ci-gate`
<!-- cm3-ci-jobs:stage0.yml:end -->

<!-- cm3-ci-jobs:design-guard.yml:begin -->
`main-window-layout` / `token-contrast` / `ci-gate`
<!-- cm3-ci-jobs:design-guard.yml:end -->

> ⚠️ **CI 门禁的平台强制仍不可用**（2026-11-23 实测）：本仓是**私有**仓 ⇒
> GitHub 的 branch protection / rulesets 对私有仓要求 GitHub Pro / Team（或把仓设为 public）
> ⇒ `gh api .../branches/main/protection` 与 `.../rulesets` 均返回
> **403「Upgrade to GitHub Pro」** ⇒ **不是权限问题**（本 token 对该仓
> `permissions.admin = true`）⇒ **本机无法自行设置**。
> ⇒ **替代保障（第四十一轮起）**：
> ① **语料判据挪进每个 job** —— 复合 action `.github/actions/corpus-verify/`
>    （**判据只有一份** ⇒ 换判据只改那一个文件 ⇒ 不会有两个 job 的判据悄悄分叉）；
> ② 每个 workflow 末尾一个**聚合门禁** job（`if: always()` ＋ `needs:` 列全上游）
>    ⇒ 「任一 job 失败」收敛成**一个**红灯 ⇒ 合并前只看它。
> ⇒ ⚠️ **残余缺口（如实登记）**：平台强制仍然不可用 ⇒ **那盏红灯仍靠人看**
> ⇒ 门禁强度取决于流程，不取决于平台。
> ⇒ 机器对账（每个 job 是否都带判据 / 聚合门禁是否覆盖全部上游 /
>    文档清单 ↔ workflow 实际 job 集合 / 判据与门禁**不许被降级** /
>    换行保护**问 git**）：`Scripts/check-ci-corpus-gate.py`
>    （在 stage0.yml 的 `doc-contracts` 里跑；守卫自测：`✅ 本守卫自测通过（156 组断言全部按预期）`）  <!-- cm3-count:ci-corpus-gate-self-tests=156 -->
>
> ⚠️ **七轮独立核验后的守卫加固**（核验员在**仓库外副本**上实测过的绕过 ⇒ 逐条钉死）：
>   ① **判据命令必须逐字等于那一条允许的命令**（`python3 Scripts/stage0-corpus.py verify --manifest … --files …`）——
>      ⇒ **不再用黑名单**（黑名单只覆盖子类：`set +e` / `if … then … fi` / `echo` 诱饵**不含任何运算符**照样逃逸）⇒ 改为**允许清单**；
>   ② **门禁断言命令必须逐字等于** `python3 Scripts/check-ci-corpus-gate.py --gate` ⇒ 同上（`--self-test` 与 echo 诱饵都不算数）；
>   ③ **复合 action 的判据命令必须逐字等于**那一条 ⇒ 且**`runs.steps` 内每个步骤**的 `if:` / `continue-on-error:` 一律报红（步级解析；`runs.steps` **之外**的命令不认 ⇒ 见 ⑬）；
>   ④ `continue-on-error` 非显式假值（`true` / `yes` / `on` / 表达式）（判据步骤 / 门禁断言 / 门禁 job 级 / action 步骤级 / 非门禁 job 级）⇒ 一律报红；
>   ⑤ 非门禁 job 的 **job 级** `if:` / `continue-on-error:` ⇒ 报红（整个 job 可能被跳过 ⇒ 它的判据永不执行）；
>   ⑥ 门禁 job 的 `if:` 必须**恰好**是 `always()`（多一个条件也报红）；
>   ⑦ 根 `.gitattributes` 里的 `!text`（会把 `-text` 取反）⇒ 报红；
>   ⑧ 受保护目录下出现**第二个** `.gitattributes` ⇒ 报红；
>   ⑨ 换行保护**问 git**（`git check-attr text` 必须是 `unset`）⇒ 权威判据；
>   ⑩ CI 上只剩 `--self-test` 调用（静态验收从未在 CI 执行）⇒ 报红；
>   ⑪ 步骤解析**块标量感知**（`run: |` 的正文也要收进来）⇒ 写成块标量藏 `if:` / `continue-on-error:` 也会被抓。
>   ⑫ **门禁环境变量的取值必须逐字相等**（`CM3_NEEDS_JSON` = `${{ toJSON(needs) }}`、
>      `CM3_WORKFLOW_FILE` = 本 workflow 路径）⇒ **只查 key 名是不够的**（四轮核验 F-1）：
>      门禁输入可以被换成**伪造字面量** ⇒ 门禁永远绿 ⇒ 本轮标题属性被一行改动废掉；
>   ⑬ **判据命令的收集范围 = `runs.steps`**（四轮核验 F-2）⇒ 命令收集与步级检查**必须同范围**
>      ⇒ 挪到 `runs.pre` 块里（composite action 根本没有 pre）⇒ 报红；
>   ⑭ **`runs.using` 逐行取值**（四轮核验 F-3）⇒ 注释里写一行 `using: composite` 骗不过去；
>   ⑮ **文件级突变装置已入库**（四轮核验要求）⇒ 「仓库外副本 + 全部绕过形态」
>      从**一次性外部运行**变成守卫自测的一部分 ⇒ **CI 每次推送都在跑** ⇒ 审阅者可复现。
>   ⑯ **仓库根只从脚本自身位置推导**（五轮核验 F-1）⇒ **删掉 CM3_ROOT 入口**
>      ⇒ workflow 没法把守卫指向**另一棵合规树**；workflow 里给 CM3_ROOT 赋值 ⇒ 报红；
>      ⇒ 装置里另有一条**替身树**用例（CM3_ROOT 指向一棵完全合规的副本 ⇒ 守卫仍须报红）钉住这条；
>   ⑰ **触发器名字里必须有代码变更类**（五轮核验 F-2 / 六轮核验 N-4 订正措辞）
>      ⇒ `on:` 里必须有 push / pull_request / merge_group / pull_request_target
>      ⇒ ⚠️ **只保证「名字」**（六轮 N-1 ⇒ 名字对了但带了过滤器仍会漏 ⇒ 由 ⑳ 兜）；
>   ⑱ **job 里不许写 GITHUB_ENV / GITHUB_PATH**（五轮核验 F-4 ⇒ 七轮核验 F-7 扩到**每个** job）
>      ⇒ 堵掉「运行时偷换门禁 / 判据环境变量」的原语
>      ⇒ ⚠️ 扫**整个 job 块**（不只 `run:` 正文）⇒ `uses:` 动作的 `with:` 也算数；
>   ⑲ **文件级装置的「执行」与「判定」解耦**（五轮核验 F-6）⇒ 篡改执行器不会让自测变绿。
>   ⑳ **触发器不许带过滤器**（六轮核验 N-1 ⇒ 七轮核验 F-1 补 `types`）
>      ⇒ paths / paths-ignore / branches-ignore / tags / tags-ignore / types
>      ⇒ 它们能让「代码变更时 CI 根本不跑」成立（与撤掉 push 等价）⇒ 一律报红；
>      ⇒ ⚠️ `branches` **刻意不禁**（`branches: [main]` 是合法且必要的写法 ⇒ 禁它会误伤）；
>   ㉑ **命令的执行上下文也要钉死**（六轮核验 N-2 ⇒ 七轮核验 F-2/F-3/F-4/F-5/F-6 扩展）
>      ⇒ 跑守卫 / 判据的步骤带了 working-directory、或在 env 里覆盖解释器 / 加载路径
>      ⇒ 命令**逐字相同**也可能执行**别的东西** ⇒ 报红；
>   ㉒ **守卫脚本自己是符号链接 ⇒ 报红**（六轮核验 N-3）⇒ 根用 absolute() 推导（不跟随软链）；
>   ㉓ **判据步骤的识别按「脚本路径」而不是「命令逐字相等」**（七轮核验 F-2 实测）
>      ⇒ 凡 `run` 里出现守卫 / 语料判据脚本路径的步骤，一律查它的执行上下文
>      ⇒ `--self-test` 这种调用形式**不再在管控之外**（此前它完全不在检查范围内）；
>   ㉔ **job 级 / workflow 级 env 覆盖解释器或加载路径 ⇒ 报红**（七轮核验 F-3/F-6 实测）
>      ⇒ 危险的键是一组（PATH / PYTHONPATH / PYTHONHOME / LD_* / DYLD_* / BASH_ENV …）
>      ⇒ ⚠️ 刻意**不含** PYTHONIOENCODING（只影响编码；复合 action 正用它防 Windows 假红）；
>      ⇒ ⚠️ **行内映射写法与带引号的键名同样判红**（第四十一轮收尾之九自查实测）：
>        YAML 里「env: {PATH: …}」与「"PATH": …」都与块写法**完全等价**
>        ⇒ 只认块写法 ⇒ 那就是一条**未被检查**的逃逸通道；
>   ㉕ **`defaults.run` 改写工作目录或解释器 ⇒ 报红**（七轮核验 F-4 实测）
>      ⇒ job 级与 workflow 级都算；
>   ㉖ **复合 action 内部的执行上下文也要钉死**（七轮核验 F-5 实测）
>      ⇒ 判据步骤带 working-directory / 覆盖 PATH / 换 shell ⇒ 报红；
>   ㉗ **判据步骤换解释器 ⇒ 报红**（七轮核验 F-9 实测）⇒ 只允许 bash；
>   ㉘ **「自测入口被中和」必须报红**（七轮核验 F-8 实测）⇒ 门禁路径**顺带行为级核对**：
>      真跑一次子进程自测，要求 rc=0 **且**打印出断言条数
>      ⇒ `run_self_test` 被改成永远绿 ⇒ CI 上那一步**无声地绿** ⇒ 现在报红；
>   ㉙ **「还有几个脚本用 CM3_ROOT 覆盖根」由机器现算并对账**（七轮核验 F-10 实测）
>      ⇒ 数量以守卫常量 `CM3_ROOT_OVERRIDE_SCRIPTS` 为准 ⇒ 文档**不复述这个数字**。
>   ㉚ **job 级 env 写在 `steps:` 之后也要判红**（第四十一轮收尾之十洞 1 实测）
>      ⇒ YAML **不要求** job 级键写在 `steps:` 之前 ⇒ 把 `env:` 放到后面完全合法且生效
>      ⇒ 而此前「遇到第一个步骤项就 break」⇒ 那种写法**完全不被检查** ⇒ 覆盖 PATH 即可换掉解释器
>      ⇒ 而守卫 rc=0 ⇒ 现在改成「跳过 steps 块、继续扫 job 剩余部分」；
>   ㉛ **复合 action 的步骤数与第一步必须钉死**（第四十一轮收尾之十洞 2 实测）
>      ⇒ **恰好两步**：第一步是 `actions/setup-python@v5`、判据步在**最后**
>      ⇒ 多加的步骤可以在判据步**之前**把守卫 / 判据脚本换成空壳 ⇒ 门禁恒绿而机制被摘除；
>   ㉜ **门禁 job 里除断言步外不许有引用守卫 / 判据脚本的步骤**（第四十一轮收尾之十洞 2 实测）
>      ⇒ 「在断言之前把守卫换成空壳」这条路被封死；
>   ㉝ **`defaults.run` 的作用域与行内映射**（第四十一轮收尾之十洞 3 实测）
>      ⇒ `defaults:` 与 `run:` 两层都可能是**行内映射**（`{…}`）⇒ 与块写法**完全等价**
>      ⇒ 此前那种写法**完全看不见**；workflow 级扫描**只认顶层**的 `defaults:`
>      ⇒ 不再把 job 级的误标成 workflow 级、也不再同一个缺陷报两次；
>      ⇒ ⚠️ **`shell: bash` 是合法且无害的写法** ⇒ 现在复用允许清单（此前一律报红是**误报**）；
>   ㉞ **workflow 级 env 里的 GITHUB_ENV / GITHUB_PATH 也要判红**（第四十一轮收尾之十洞 4 实测）
>      ⇒ 此前只扫 job 块 ⇒ 顶层 env 覆盖 runner 给的那两个路径 ⇒ 运行时写入被偷换；
>   ㉟ **「认 CM3_ROOT 覆盖根」的源码形态改为一族**（第四十一轮收尾之十洞 5 实测）
>      ⇒ 单引号写法与 `os.getenv` 变体也算 ⇒ 数量以守卫常量为准（文档**不复述那个数字**）。
> ⇒ ⚠️ **残余缺口（如实登记）**：
>   · **非 git 工作树**的纯文件副本里，⑨ 跑不了 ⇒ 退化为文本判据（⑦⑧ 仍在）
>     ⇒ **具体逃逸形态**：`**/*.sha256 text` 这类**后行覆盖**写法在纯文件副本里不被发现
>       （只有 git 权威核对看得见它）⇒ 权威核对只在 CI（永远是 git 检出）里发生；
>   · **允许清单偏严（误报不是漏报）**：像 `2>&1` / `&>/dev/null` 这类**保留退出码**的写法也会被报红
>     ⇒ 代价：改判据时得写成逐字那一条；收益：不留逃逸面；
>   · **静态层看不见 GitHub runner 的真实语义**（四轮核验如实登记）：例如步骤级 `if:` 为**空值**时
>     runner 到底是执行还是跳过，守卫按「无条件」处理 ⇒ 若是跳过，这是一条**未证实的漏报方向**；
>   · **`runs.pre` 这类 schema 外字段在 composite action 里的真实运行时形态未实证**
>     ⇒ 但守卫的**静态层已堵**（判据命令不在 `runs.steps` ⇒ 直接报红）；
>   · **job 集合「变小」不被任何机制钉住**（五轮核验 F-3）：文档对账块只保证「文档 ↔ workflow 一致」
>     ⇒ 把某个 job 从 workflow、门禁 needs、对账块**三处一起删掉** ⇒ 机器不吭声 ⇒ 靠 diff 可见性；
>   · **门禁 job 允许额外步骤**（五轮核验 F-4 的剩余面）：除写 GITHUB_ENV / GITHUB_PATH、以及**引用守卫 / 判据脚本**之外仍不报错；
>   · **文件级装置的断言仍与被测逻辑同源**（五轮核验 F-6 的剩余面）：仓内其它套件有**独立变异跑者**见证，
>     本装置没有 ⇒ 已把「判定」从「执行」里拆出来，但**仍在同一文件**；
>   · **允许清单偏严的具体形态**（五轮核验 F-5 补例）：YAML 锚点 / 折叠块标量 / workflow 级 env /
>     `if: ${{ always() }}` / 带引号的 uses ⇒ 都会被判红（**误报不是漏报**）。
>   · **条数契约只绑「条数」，不绑「内容」**（六轮核验 N-6 实测）：把文件级装置的某条用例
>     整体换成**空用例**（条数不变）⇒ 自测与条数契约**双双全绿** ⇒ 装置的「内容」目前无人看守；
>   · **仓内仍有脚本以 CM3_ROOT 为根覆盖入口**（六轮核验 N-7）：本守卫删掉了该入口，
>     但那些脚本仍认 ⇒ 它们的「根被改写」靠**本守卫报红**兜底 ⇒ 本守卫若被架空则同时失效。
>     ⚠️ **具体数量以守卫常量 `CM3_ROOT_OVERRIDE_SCRIPTS` 为准**（七轮核验 F-10 实测：
>     文档里手写的那个数字实测就写错了 ⇒ 现在由守卫**现算并对账** ⇒ **文档不复述这个数字**）。
>   · **「根不跟随符号链接」这条是**源码级**断言（语法代理）**（六轮核验 N-3）：
>     装置里造不出软链（沙箱禁 unlink）⇒ 行为级只有**运行时**判定（软链 ⇒ 报红）。
>   · **「自测入口存活核对」与被核对者在同一个文件**（七轮核验 F-8 的剩余面）：
>     同时改掉两者仍可骗过 ⇒ 需要独立核验兜底；
>   · **判据步骤的识别靠「脚本路径的子串」**（七轮核验 F-2 的剩余面）：
>     把命令换成变量间接调用（`run: $CMD`）则不在管控内 ⇒ 但「逐字相等」那条允许清单
>     同时也不认它 ⇒ 门禁的静态验收照样报红；
>   · **job 级 / workflow 级 env 只拦「危险的那一组键」**（七轮核验 F-3 的剩余面）：
>     其余环境变量（如 PYTHONWARNINGS）不影响执行语义 ⇒ 不报红（**误报不是漏报**）；
>   · **`shell:` 只在「跑守卫 / 判据的步骤」上检查**（七轮核验 F-9 的剩余面）：
>     别的步骤换解释器不报红（与判据执行无关）；
>   · 文档里复述的**语料实测数字**（`corpus_sha256` 等）与 **README 正文里的 job id**
>     **仍未被机器对账**（前轮遗留；机器绑定的只有上面那两块 `cm3-ci-jobs:*` 清单块）。
>   · **非门禁 job 里允许出现引用语料判据脚本的步骤**（第四十一轮收尾之十如实登记）：
>     真实的 `stage1-harness-budget` job 就有一处**合法**的 `stage0-corpus.py generate` 调用
>     ⇒ 静态层**无法区分**「合法调用」与「改写脚本」⇒ 只在**门禁 job** 里封死了这条 ⇒ **未堵**；
>   · **复合 action 里 setup-python 的 `with:` 取值未钉死**（第四十一轮收尾之十如实登记）：
>     步骤**数量**与**第一步**已钉死，但 `python-version` 改掉仍会让判据在别的 Python 小版本上跑
>     ⇒ 语料生成器的跨版本稳定性目前只有**文档声明**，无机器看守；
>   · **`shell:` 允许清单只含 bash 与空值**（收尾之十）⇒ `shell: bash -e {0}` 这类写法会被报红
>     （偏严 ⇒ 误报不是漏报）。

> ✅ **两个 UI 候选（`apps/ui-candidates/`）进 CI 了**（第四十轮）
> ⇒ 候选的构建 / 同链路对比 / Slint 判据的可达性实测 **在 CI 里跑**（job `ui-candidates`）
> ⇒ ⇒ 硬门判定表 ↔ 证据 JSON 的对账在 job `ui-hard-gates`（纯标准库 ⇒ 不依赖候选构建）
> ⇒ ⇒ 「CI 全绿」**覆盖**候选层（✅ **已在 GitHub 上跑通**：首次运行两个新 job 全绿
>   ⇒ Linux 上的构建成功**已被事实兑现**）⇒ 候选的**源码与二进制漂移**有了发现者
> ⇒ ⇒ **候选进 CI 已闭合**（机器校验：`Scripts/check-ui-hard-gates-doc.py`
>   拿仓里的 workflow 与这句话对账 ⇒ 说反了就报红）
> ⇒ ⚠️ **仍未进 CI**：**视觉回归**（基线按渲染器分文件 ⇒ 跨平台像素不可比）
>   ⇒ 登记为待办，见 `docs/design/stage1-release-adr.md` §9。

> ⚠️ **性能语料是契约，不是临时产物**：入库的只有 `fixtures/perf-10k/manifest.json`
> ＋ `files.sha256`；语料本体由固定种子重建（自带 SplitMix64 + 自写 stored-deflate PNG
> ⇒ **跨平台、跨 zlib 实现字节确定**）。
> ⇒ **改了生成器就必须重新 `generate` 并把 manifest + files.sha256 一起更新**
> —— 只改一份 ⇒ `corpus-verify` 立即报红（这是故意的）。
> ⇒ ⚠️ **`files.sha256` 的字节本身是契约的一部分**（`corpus_sha256` 就是它的字节 hash）
> ⇒ 任何平台的检出都不得改变它 ⇒ 仓根 `.gitattributes` 把它标成 `-text`
> ⇒ 否则 Windows runner（Git for Windows 默认 `core.autocrlf=true`）会把 LF 转成 CRLF
> ⇒ **字节变了 ⇒ 校验假红**（不是语料坏了）⇒ 本地模拟已实测复现并验证修法。

> ⚠️ **版式守卫已冻结**（`docs/design/v3-main-window-form.md` §6）：不再做对抗加固、不扩充变异套件。
> 发现新的绕过口 ⇒ **只记录**到该文件 §3.1c，**不改代码**；
> **不得**再以「守卫有洞」为由推迟产品侧工作。

## 5. 冻结清单（改动即报红）

`Scripts/frozen-design-candidates.json` 用 sha256 锚定三份原型 HTML：

- `docs/design/clipmemory-v3-slot.html`（A · Local Slot）
- `docs/design/clipmemory-v3-native.html`（B · Continuum）
- `docs/design/clipmemory-v3-design.html`（第一代）

它们是**历史候选快照**，内容**不再修改**（**含不改写成引用 `tokens.css`**）。
理由见 `design/design-tokens.md` §7.3 —— 改写会销毁它们作为历史证据的价值，
也会让「G1-8 判定了它们哪些版式」这条结论失去可核对的对象。
⇒ **要改令牌就改 `design/tokens.css`**，不要动原型。

## 6. 证据纪律（总纲 §14）

每份报告必须含：`git commit / dirty 状态`、OS 与硬件、构建 profile 与工具链版本、语料 hash、原始输出与失败日志。

**「退出码 0」不等于通过。** 具体地：

- 「没测到」≠「没有」—— 判据必须**能证伪**：至少两种解释要能被区分开；
- 「CI 绿」≠「能力具备」—— 看中间产物 / 依赖树 / 实际行为，不看退出码；
- 断言要**限定范围**：「我测过了」必须限定到「我测的那条路径」；
- **手写数字当契约必然腐烂** —— 凡是把真值抄进文档当可读副本，必须**同一轮**写出机器同步检查，
  并做**变异验证**（改了它必须报红；没验证过的同步检查等于没有）；
- **规范文档的主张 ≠ 原型 / 代码的实现** —— 引用方向文档前要去实现里反证，
  且不得把「规范性主张」升格成「事实断言」。

## 7. 协作方式

- **任何事做完必须有独立核验**：主 agent 自己做 ⇒ 必须 spawn **独立子 agent** 严格核查；
  核验期间**不提交 / 不推送**，且**核验对象不得中途改动**。
- 核验要**能证伪**：只断言「变红」太弱（别的规则变红也会被算成通过）⇒ 断言**命中预期的规则号**。
- 技术选型**不要问用户**：自己判断并执行，只交付**可度量结果**（准确率 / 速度 / 对比度 / 退出码）。
- 纯审美 / 方向性决策**必须给样稿由用户拍板**。
- 破坏性操作走 `/Users/iryke/.minimax/bin/mavis-trash`（`rm -rf` 被全局 deny）；
  `bash` 里 `awk` / `sed` / `sed -E` 被 deny ⇒ 用 Python。
- 推送：远端是 ghfast.top 镜像 ⇒ 遇 ref 广播陈旧用
  `gh api -X PATCH repos/irykelee/clipmemory3/git/refs/heads/main -f sha=<新sha> -F force=false`；
  `gh` 命令带 `-R irykelee/clipmemory3`。

## 8. 已知坑

1. **规约与工作仓不同源** —— 本文件建立前，会话注入的是 2.x 的 CLAUDE.md ⇒ 会误判在改 2.x。
   **动手前先 `pwd` + `git remote -v`。**
2. **2.x 的发版规约对 3.0 不适用** —— 3.0 没有 `project.yml` / `Casks/` /
   `docs/RELEASE_PUSH_CHECKLIST.md` / `pre_push_verify.sh` ⇒ 2.x 那套 A–E 发版清单在此**查实不适用**，
   写进 commit message 说明理由，**不要静默跳过**。
3. **`arboard` 的 Wayland 后端默认不编译，且初始化失败时静默回退 X11**
   ⇒ 「Linux 探针通过」**不能**读作「Wayland 通过」。CI 的 `wayland-feature-check` job 专门防这个假绿
   （断言依赖树里真的出现 wl-clipboard-rs）。
   ⚠️ **回退有两种情形**：① `wayland-data-control` feature **启用**时，Wayland 初始化失败
   ⇒ arboard 记一条 `log::warn!` 后**静默回退 X11**；② 该 feature **未启用**时
   （arboard 的默认 feature 是 `image-data`，**不含**它）⇒ arboard **连尝试 Wayland 都不尝试、
   直接走 X11，连 warn 都没有**。⇒ 两种情形下探针都可能报 `"wayland"` 而实际用的是 X11。
4. **测 macOS 系统语义色**要避开 `NSApp`（无 GUI 上下文时为 nil ⇒ Swift trap），
   且 `NSColor(named:)` 对系统色返回 nil ⇒ 用**静态属性** + `NSAppearance.performAsCurrentDrawingAppearance`。
5. **探针报的 `display_server` 是「环境变量推断」，不是 arboard 的实际后端** ——
   `detect_display_server()` 只看 `WAYLAND_DISPLAY` 在不在；而 arboard 在 Wayland 初始化失败时
   **静默回退 X11**（**该 `log::warn!` 只在 `wayland-data-control` feature 启用时才有；
   未启用时 arboard 连尝试都不尝试 ⇒ 连 warn 都没有** —— 见第 3 条），
   且它的后端枚举是 `pub(crate)`、**无公开查询 API**
   ⇒ **从外面观测不到实际用了哪个后端**。⇒ 探针报 `"wayland"` **不构成**「已用 Wayland」的证据。
   **真实 Wayland 桌面实测的判据必须能证伪**：在**关闭 XWayland** 的会话上跑 ⇒ `DISPLAY` 不存在
   ⇒ X11 回退**物理上不可能成功** ⇒ 探针成功即证明走了 Wayland；
   开着 XWayland（回退路径必然可达）⇒ 如实记「**无法证明用了 Wayland**」，列为**未验证**。
   ⇒ 这是**观测手段的洞**，**不是**「Wayland 不可用」—— 两者不可混。
   详见 `docs/design/stage0-support-matrix.md` §2.3 ②。

## 9. 相关文件

| 文件 | 作用 |
|---|---|
| `docs/design/v3.0-reset-plan.md` | **总纲**（唯一决策来源） |
| `design/design-tokens.md` | 令牌角色 + 取值出处 + §7 定稿结论 + 遗留项 |
| `design/tokens.css` | 令牌值单一来源 |
| `design/interaction.md` | 键盘 / 交互契约 |
| `docs/design/v3-main-window-form.md` | 主窗口形态定稿（G1-8）+ **守卫冻结条款** §6 |
| `docs/design/stage0-macos-smoke-checklist.md` | G0-1 十项冒烟清单与判定 |
| `docs/design/stage0-support-matrix.md` | 三平台支持矩阵、未验证项与风险 |
| `docs/design/stage0-pre-stage1-cleanup.md` | 阶段 0 收尾清单（含状态对齐与断链检查口径） |
| `docs/design/stage0-smoke/2026-11-16/` | G0-1 原始证据（10 log + 1 txt + 6 PNG） |
| `docs/design/stage0-perf/2026-11-16/` | G0-6 性能基线原始报告（硬件/OS/profile/工具链/语料 hash/原始输出） |
| `docs/design/stage0-perf-2x-baseline-plan.md` | G0-6 的口径与 2.x 基线的**隔离方案**（✅ **已拍板：降级为「参考基线」**） |
| `docs/design/stage0-raw-representation-matrix.md` | **原始表示差异清单**（G0-2）—— 四种表示 × 平台的原生格式/读法/写法/独占语义 |
| `docs/design/stage1-entry-plan.md` | **阶段 1 入口方案**（阶段 0 收尾清单 + 可并行的起步动作） |
| `docs/design/stage1-release-adr.md` | **阶段 1 放行判定 ADR**（ID-V3-0012）：G1-2 硬门评估结论 + 阻塞项清单与关闭条件（**不含选型结论**） |
| `Scripts/stage0/` | G0-1 的人工测试 helper（按 `ax`/`window`/`clipboard`/`ime`/`color` 分目录 + `build.sh` + `README.md`） |
| `tools/stage0-wayland-probe/` | Wayland data-control **独立**探针（`README.md` 写死了「arboard 实际后端 = 不可观测」的判据） |
| `docs/design/ui-lock-contract.md` | 应用锁语义契约（锁定态可见性，与令牌正交） |
| `Scripts/frozen-design-candidates.json` | 冻结候选清单（sha256 锚定） |
| `Scripts/measure-token-contrast.py` | 令牌守卫（WCAG 实测 + 文档同步） |
| `Scripts/lint-main-window-layout.py` | 版式守卫（**已冻结**） |
| `Scripts/stage0-corpus.py` | 性能语料生成器 / 校验器（`verify` = 机器可校验的 hash 契约） |
| `Scripts/stage0-bench.py` | 性能基线采集器（采集口径 + 原始输出 + `not_measured`） |
| `Scripts/stage0/lockscreen-helper.sh` | G0-1 第 8 项人工测试 helper（判据 A，退出码可机读） |
| `fixtures/perf-10k/` | 10K 性能语料的**契约**（`manifest.json` + `files.sha256`；语料本体不入库） |
