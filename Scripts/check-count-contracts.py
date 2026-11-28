#!/usr/bin/env python3
"""check-count-contracts —— 「文档里的条数声明」必须与「代码里的真值」一致的
**发现式**守卫。

⚠️ **为什么要有这条守卫**（2026-11-18 主 agent 全局扫描 + 第十六～十八轮核验）：

  「N 条变异」「N 个用例」这类**条数**在本仓的文档里散落多处，每处都是**手写副本**
  ⇒ 真值在脚本里，副本在文档里 ⇒ 副本会腐烂（本仓铁律：手写数字当契约必然腐烂）。

⚠️ **旧做法为什么失明**（这一族病已犯三次）：

  旧做法 = 每个守卫各自维护一张**「逐文件逐字」的短语表**
  ⇒ 短语表是**枚举**：它只知道自己登记过的那几个文件
  ⇒ **每新增一处副本就再失明一次**
  ⇒ 实测记录：第十六轮 M-2（CI 步骤名腐烂而守卫全绿）、
    第十七轮 Medium 1、第十七轮 Low 1。

⇒ **本守卫换成「发现」**：

  1. **全局发现**：扫全仓，找到所有 `cm3-count:<套件 id>=<N>` 标记
     ⇒ **副本在哪个文件、有几份，都是扫出来的，不是列出来的**
     ⇒ 新增副本**自动**被覆盖；
  2. **真值来自代码**：每个套件的条数由**导入它的 owner 脚本**读出
     （`len(MUTATIONS)` / `SELF_TEST_COUNT` / …）⇒ **不手写**
     ⇒ 代码加一条变异 ⇒ 所有副本**当场**过期并报红；
  3. **残留扫描（fail-closed）**：凡是「说了条数」却没有标记的行 ⇒ **直接报红**
     ⇒ 新增副本若忘了标记，**不会静默失明**，而是逼着做一次显式决定。

⚠️ **同源自证没有证明力**（仓库 AGENTS.md §6）：

  本守卫的「真值」与「被测对象」**不同源** —— 真值在实现里，副本在 markdown / YAML 里。

## 标记怎么写

两种语法（都要求**与被声明的数字同一行**）：

| 语法 | 用在哪 | 例子 |
|---|---|---|
| HTML 注释 | markdown / 纯文本 | `<!--cm3-count:<套件 id>=<N>-->` |
| `#` 行注释 | YAML workflow / shell | `# cm3-count:<套件 id>=<N>` |

⇒ 选 HTML 注释是因为它在 markdown 的**正文**里渲染不可见；
  在 **YAML / 代码块**里选 `#` 注释（读起来像自然注释）。

## 豁免（`cm3-exempt:`）

文档里**确实不是条数声明**的行（举例、叙述历史缺陷）可以逐行豁免：

- ⚠️ **默认是「报红」**（fail-closed）—— 只有**显式**写豁免才放行；
- ⚠️ 豁免**必须写理由**（`cm3-exempt:<理由>`）⇒ 审阅者看得见它放行了什么；
  ⇒ **理由为空 ⇒ 不放行**（第二十一轮 Low-2 实测：文档承诺「必须写理由」，
  而旧实现只判「行里有没有那个记号」⇒ 空理由照样放行 ⇒ 承诺是假的）；
- ⚠️ **一个豁免记号只放行一处声明**（第二十一轮 Low-2 实测）：
  ⇒ 一行里有 N 处声明就必须写 N 个记号（否则一个记号会把**别的套件**的
  未绑定声明一起放过）；
- ⚠️ **豁免只作用于「残留扫描」** ⇒ 豁免行上的**标记仍会被校验**
  （否则「一行注释就能让错标记变绿」⇒ 第十八轮 M-2 实测的绕过口）；
- ⚠️ **豁免行每次都会被打印出来** ⇒ 豁免数量变化**看得见**，不会被静默吞掉。

## 已知覆盖域限制（**不把它说得比事实更宽**）

- 单位「项」在全仓有**大量**非契约用法 ⇒ 残留扫描对它**窄化**
  （只认「自测通过（N 项」「N 项 =」「N 项变异验证」三种措辞）
  ⇒ 改了这些措辞会让残留扫描对它失明（标记校验仍在）。
- 「项」类的**声明**只靠标记校验 ⇒ 不靠残留扫描兜底。
- 残留扫描覆盖 `.md` / `.yml` / `.yaml` / `.txt` / `.sh` 的**全文**；
  `.py` **只扫注释与文档字符串**（散文）—— 字符串字面量里的夹具原文**不扫**
  （它们是**搜索键**，不是声明）⇒ 「`.py` 代码行里的手写条数」**不在本守卫管辖范围**
  （owner 脚本另有检查 ③ 覆盖）。（第十九轮 L-1 实测后如实登记）
- ⚠️ **后缀之外的文件一律不扫**（第二十一轮 Info-2 实测后如实登记）：
  `.swift` / `.rs` / `.toml` / `.html` / `.json` / `.log` / `.svg` / `.css` /
  **无后缀**的文件**不在残留扫描范围** ⇒ 那里若有未绑定的条数声明，本守卫**看不见**。
- ⚠️ **读不出来的文件**（非法 UTF-8 / 语法错误的 `.py`）⇒ **报红**，不静默跳过
  （第二十一轮 Low-3 实测：原先跳过 ⇒ 该文件对检查 ① / ② **完全隐形**却照样报绿）。
- 行内声明判定要求**该单位的全部出现一致** ⇒ 一行里若写了多个同单位数字
  （例如「N 项 = M 基线 + K 违规注入」这类写法：总数与子项计数混用同一个单位词）⇒ 判红
  ⇒ 这是**有意的 fail-closed**：无法判定哪一处是声明时，不许假装通过。
- **管辖边界（第二十轮 Info-1 实测后如实登记）**：只有**已登记单位**的条数是契约；
  其它措辞（例如「N 个绕过口」「N 项冒烟」「N 个文件」）是**叙述** ⇒ **不在管辖范围**，
  也不假装能管 ⇒ 叙述性数字会腐烂这件事**没有被本守卫解决**。
- ⚠️ **数字写法**（第二十一轮 Low-1 实测后扩到）ASCII / 全角 / 带圈 / 汉字都认；
  但两处**刻意不算声明**：汉字的「一」（不定量词「一条变异」＝ a mutation）
  与「第 N 个」（序数「第二个用例」）⇒ 这两种写法**仍是失明区**，如实登记。
- ⚠️ **「裸整数条数常量」是按**命名形态**识别的**：
  名字里含 `COUNT` / `TOTAL` / `NUM` / `ITEMS` / `ASSERTIONS` / `CASE` 的模块级整数常量
  才算「条数常量」⇒ **名字不含这些词**的常量**不被本守卫管辖**
  （**但每个套件的真值属性名是已登记的** ⇒ 那一条单独兜住）。
- ⚠️ **「裸整数条数常量」现在用 AST 判定**（第三十四轮换机制）：
  任何**进制**的整数字面量都算（`14` / `0x0E` / `1_4`），**类型注解**也算
  ⇒ 第二十二轮 M-G 登记的那个「十六进制 / 下划线分隔」失明区**已消失**。
- ⚠️ **真值属性必须「由数据推导」**：`len`/`sum` 调用、字面量列表/元组，
  或指向另一个「由数据推导」的名字（**传递**解析）⇒ 其它形态（整数、间接整数）
  ⇒ 报红。
- ⚠️ **第三十四轮换机制**（第二十三轮核验 ⇒ 连续三轮被绕过后的决定）：
  旧判据是「这个裸整数条数常量**有没有被与现算值比较过**」⇒ 为回答这个问题，
  本守卫做过**静态活性分析** ⇒ 第二十 / 二十一 / 二十二 / 二十三轮分别被找出
  4 / 4 / 6 / 2 个绕过口 ⇒ 「证明一个比较会执行」在 Python 里**不可判定**
  ⇒ 现在**根本不许手写**：承诺只写在文档里，真值一律现算
  ⇒ **「这个比较会不会执行」这个问题从机制上消失**。
- ⚠️ **用例登记表的口径**：版式套件的条数来自它的**用例登记表**
  （模块体**只登记、不执行**⇒ 导入即数得出）⇒ 用例必须经 `case()` / `selfcheck()`
  **登记**。
  ⇒ ⚠️ **第二十四轮 F-1 的修复**：登记与执行**必须逐条对得上**
  （条数相等 + 名字/kind 集合恒等）⇒ **「登记了却没执行」与「绕过登记直接执行」
  两条都会当场报红**（套件侧 `_registry_gap` + 守卫侧「导入期纯度」两道）。
  ⇒ 上一版这里写的是「绕过登记直接执行的代码**不在**守卫管辖范围」
  —— **实测那是覆盖回退**：后果可以是「套件总数从 129 变成 4 而 rc 仍为 0」，
  而且那条链用的是**已登记**的代码 ⇒ 旧措辞压根管不到。
- ⚠️ **检查 ③ 的作用域**（第二十四轮 F-4 实测后如实登记）：
  只扫 **owner 脚本 + 本守卫自己**，且只看**模块级赋值**
  ⇒ 其它脚本、以及函数体内的手写计数常量**不在**本守卫管辖范围
  （实质无害：真值只从已登记的 owner 读 ⇒ 别处的常量不可能腐烂文档承诺）。
- ⚠️ **「登记 ⇔ 执行」核对的覆盖域**（第二十四轮 F-1 修复后如实登记）：
  这层核对**只覆盖版式套件**（`lint-main-window-layout-mutation-suite.py` 的
  `_registry_gap`）⇒ **其它套件**（架构守卫 / 扫描门守卫 / 退出码自测 /
  性能证据 / 文档契约）**没有**这一层核对 ⇒ 它们若出现「登记与执行分家」，
  本守卫**看不见**。
- ⚠️ **「导入期纯度」只看 `results` 属性** ⇒ 其它形式的导入期执行痕迹
  （例如导入期直接改文件、不留执行记录）**不在**管辖范围。
- ✅ **「登记 ⇔ 执行」现在有真正的外部见证**（第二十七轮：E1 逃逸的修法）：
  独立的 **`Scripts/check-layout-suite-execution.py`**（**另一个文件** ⇒ 套件改不动
  它的判定逻辑）**亲自执行**版式套件、用**见证方自己装**的观察器记录
  「哪些已登记用例的 runner 真的被调用了」与
  「**被测守卫真的被执行**了几次（按被 spawn 脚本的 **sha256 逐位校验**）」
  ⇒ 然后**自己算差值**（登记 − 实际调用）⇒ **不依赖套件的任何自报数字**
  ⇒ 套件把执行截断成子集、或把 runner 换成空操作并伪造执行记录 ⇒ **当场报红**
  ⇒ ⚠️ 代价：见证要真跑一遍套件 ⇒ 本守卫默认模式约 **11～14 秒**
    （变异套件整轮约 **6～13 分钟** ⇒ **区间**；⚠️ **只覆盖独占执行** ——
     核验独占复测 7m05s ⇒ 落在区间内；与其它重负载任务并发时实测约 **21 分钟**
     ⇒ 引用时请注明是否独占；口径见支持矩阵 G21）
  ⇒ ⚠️ **上一版的「检查 ⓪b」（只读源码 AST 的结构契约 = 语法代理）已删除**：
  第二十六轮实测它拦不住 E1（同一处改动「把基准换成子集」照样通过）⇒ 语法代理不算见证。
  ⇒ ⚠️ **上一版（守卫进程内自带观察器）的两条逃逸已被独立核验实测出来并修掉**：
    ① **分叉执行**：套件能察觉被见证 ⇒ 被见证时跑满、独立跑时只跑一部分
      ⇒ 现在**工作流里不许直接跑套件**（**检查 ⓪d** 机器核对）
      ⇒ ⚠️ **准确表述**：⓪d 核对的是**工作流内容**（静态性质），**不是可达性分析**
        ⇒ **不要写「全仓库只有一条执行路径」**（第二十八轮核验实测的绕过口：
        `python3 -c` + 字符串拼接、shell 续行、复合 action、shell 变量）；
    ② **诱饵 spawn**：旧计数只做 argv 子串匹配 ⇒ 起一个 argv 带守卫名字的
      诱饵进程就骗过计数 ⇒ 现在只把「**脚本内容 sha256 与仓库那份逐位相同**」
      的执行算作一次 ⇒ 诱饵不算数。
- ⚠️ **见证的覆盖域**：只覆盖**版式套件**；其它套件（架构守卫 / 扫描门守卫 /
  退出码自测 / 性能证据 / 文档契约）若出现「登记与执行分家」，本守卫**看不见**
  （第二十四轮 F-1 修复时如实登记，至今未变）。
- ⚠️ **见证跑的是「见证脚本进程内」的那一份套件**：套件**能察觉**自己被见证
  （进程形态 / 模块表 / 观察器痕迹都可能露馅）⇒ 它若据此分叉执行，
  **见证方看到的就是「分叉后」那一份** ⇒ 唯一能过的口径是「分叉后仍然跑满」
  （那样文档承诺依然成立 ⇒ 不算逃逸）⇒ **分叉即自证**：少跑 ⇒ 见证当场报红。
  ⇒ 但「直接跑套件」（不经见证）的那条路必须堵死 ⇒ **检查 ⓪d** 机器核对
  「工作流里不许直接跑版式套件」⇒ ⚠️ **只保证工作流内容长这样**，不是可达性分析。
- ⚠️ **见证的计数器住在见证方的进程里** ⇒ 一个**刻意去找它**的对手
  （例如顺着 `__closure__` / `gc` 去改计数）**理论上能篡改它**
  ⇒ 如实登记；绕开这条路需要「真的把被测守卫跑起来」⇒ 那属于**语义造假**
  （见下条）⇒ 仍属**代码审查**事项。
- ⚠️ **「每个非自检用例都必须真的执行被测守卫」是一条实现约定**：将来若新增一条
  不跑守卫的纯 Python 用例、却仍登记成 inject/fp/baseline ⇒ 见证会**报红**
  （响亮失败 ⇒ 维护者按契约调整 kind，而不是让检查静默失效）。
- ⚠️ **执行记录被伪造现在只堵住了一半**（第二十七轮）：见证按用例统计
  「**被测守卫真的被执行**」的次数（按脚本内容 sha256 逐位校验）
  ⇒ 只写记录、从不跑守卫的用例会被当场报红；
  但「**跑了守卫却没做断言**」这类**语义**造假 ⇒ 见证看不出来 ⇒ 属**代码审查**事项。
- ⚠️ **分家套件自己也会说谎**（第二十五轮 I-1 实测）：别的套件若只跑子集却照旧
  输出「N/N 条变异全部符合预期」⇒ **它报的 N 不是它跑的 N** ⇒ 引用它的输出时
  **同样不可信**。
- ⚠️ **「导入期纯度」不覆盖守卫自己的「自测」套件**（`owner is None`
  ⇒ 守卫不能自己 import 自己）⇒ 当前无实际影响，但机制上**不覆盖**。
  ⇒ ⚠️ **第三十轮**：守卫的「变异」套件**不再** `owner is None`
  ⇒ 它的 owner 指向**实现文件** `Scripts/count-contracts-mutations.py`
  ⇒ 导入期纯度**对它生效**（那一步会 import 它 ⇒ 它**不得**在导入期执行用例）。
- ✅ **第三十轮：判定逻辑搬出「被审对象」**（第二十九轮核验 High-1 的修法）——
  · 变异套件的**实现**搬进 **`Scripts/count-contracts-mutations.py`**
    （**自包含 ⇒ 不 import 守卫本体**）⇒ 守卫**单向 import** 它读 `len(MUTATIONS)` 真值；
  · 变异入口**直接 import 实现文件**跑套件 ⇒ **不采信守卫本体的任何自报**；
  · 自测入口**自己执行**守卫的断言清单 ⇒ **不再调用 `guard.self_test()`**；
  ⇒ 只改守卫本体**一个文件** ⇒ 每条变异都**看不到守卫报红** ⇒ 套件 rc=1 ⇒ **CI 红**
    （变异 M44 就是这条的牙齿证明）。
- ✅ **第三十一轮：「N 条真跑了」不再由被审实现自报**（第三十轮核验 F-1 的修法）——
  第三十轮核验**实测**：把实现文件改成「**不真跑**、只产出契约齐全的成功行」
  （手术式**只改 2 行**）⇒ **三个 CI 步骤全绿** ⇒ 根因是该文件同时握着
  **真值 + 执行器 + 「N 条真跑了」的唯一证据** ⇒ 证据住在**被审文件内部** ⇒ 仍是自证。
  ⇒ 现在**变异套件入口自己装子进程观察器**（住在**另一个文件**里 ⇒ 实现改不动它）：
  只记**事实**（`argv` / `cwd` / 被 spawn 脚本**在那一刻**的内容 `sha256` / 退出码 / 输出），
  再**自己算**「观测到的执行总数」与「每条变异各自的证据（rc≠0 + 该条变异自己的预期文案）」
  ⇒ 实现自报「N/N」**不再**被采信为「N 条真跑了」
  ⇒ 只改**实现文件**一个 ⇒ 观察器只看到 **1 次**真实执行（baseline 那次绿跑）
    而**应有 37 次** ⇒ 入口 rc=1 ⇒ **CI 红**
  （变异 **M47**＝伪造实现 / **M49**＝诱饵 spawn ⇒ 变异本身**就是**牙齿证明）。
- ✅ **第三十二轮：「跑的到底是什么」也不再由被审实现自报**（第三十一轮核验 F-1 的修法）——
  第三十一轮核验**实测**：把实现文件的清单换成「同一条场景的多份拷贝」（**条数不变**）
  ⇒ 套件照样「N/N 全绿」+ 观察器照样看到 N 次真实执行 + 一对一匹配也过得去
  ⇒ **三个 CI 步骤全绿**，而其余场景**从未被执行** ⇒ 根因是「**该跑出什么**」
  （编号 / 目标脚本 / 期望文案）仍取自**被审文件自己的** `mut.expect`。
  ⇒ 现在**变异套件入口用内容锚点**钉住「**整个实现文件的 token 流**」
  ⇒ **实现文件的任何一处代码改动**（清单 / apply 体 / 辅助函数 / 期望文案，哪怕条数不变）
  ⇒ 锚点不符 ⇒ 入口**响亮报红** ⇒ **CI 红**。
  ⇒ ⚠️ **为什么不是「清单三列」**（我方自查发现的**同一个族的另一个口**）：三列不含
    apply 体与辅助函数 ⇒ 攻击者把实现文件重写成「伪造的 apply」（让守卫报出**同一句**
    期望文案）⇒ 锚点照样相符 ⇒ **「只改实现文件一个」仍能骗过** ⇒ 必须钉整个文件。
  ⇒ ⚠️ **为什么用 token 流**（不是文件字节、也不是字节码）：文件字节 ⇒ checkout 的
    换行归一化（CRLF）让同一份代码在两台机器上哈希不同 ⇒ **CI 恒红**；字节码 ⇒
    **跨 Python 版本不同**（3.12 vs 3.14）⇒ **CI 恒红**；token 流 ⇒ 对换行/缩进/注释
    免疫且**跨版本稳定**（实测：两版 token 流逐条相同 ⇒ 摘要须用 token **名字**非编号）。
  ⇒ ⚠️ **维护代价（如实登记）**：改动实现文件 ⇒ 锚点必然不符 ⇒ 必须跑
    `--print-anchor` 回填 ⇒ **改一处必然要改两处**（这是锚点的代价，也是它的价值）。
  ⇒ ⚠️ **锚点与实现同仓** ⇒ 「同改两处」仍能骗过 ⇒ **已如实登记**为残余失明区。
- ✅ **第三十三轮：锚点必须在「导入被审对象之前」计算**（第三十二轮独立核验 F-1【High】 的修法）——
  第三十二轮核验**实测**：入口原先「**先 import 被审对象**、后算锚点」
  ⇒ 被审对象在**导入期**改写 `hashlib.sha256` ⇒ 锚点**算出钉死值**
  ⇒ **三个 CI 步骤全绿**（实测 rc=0）⇒ 「只改实现文件一个 ⇒ CI 红」被**单文件**证伪。
  ⇒ 现在锚点改在 `main()` 的**最开头**算 ⇒ 导入期副作用**来不及生效**
  ⇒ 配套：runner bootstrap 摘掉 `sys.path[0]`（防「标准库影子」）
  ⇒ 配套：**分流点落在套件内部** —— 套件的**判据产出**留 **stdout**、
    **过程细节**（逐条 ✅ 回显 / 失败明细 / 证据转储）走 **stderr**，
    观察器逐条匹配**只认 stdout**（F-3【Info】）
  ⇒ 配套：锚点诊断先于「套件 rc」早退（F-2【Info】）
  ⇒ **变异 M51** ＝ 清单克隆 ＋ 导入期反制 ⇒ 去掉任一修法 ⇒ M51 变绿 ⇒ 牙齿成立。
- ✅ **第三十一轮：报告消费的检测改整行精确匹配**（第三十轮核验 F-2 的修法）——
  ⓪d′ 原先用 **token 子串匹配**判消费步骤 ⇒ 与见证调用的**整行精确匹配**不对称
  ⇒ `echo "（诱饵）test -s $CM3_WITNESS_REPORT …"` 能骗过静态检查
  ⇒ 而见证步同时是诱饵时 ⇒ 报告从未生成 ⇒ **整个 job 全绿**（实测）
  ⇒ 现在两侧**对称**（**逐字相同**才算）⇒ 诱饵不算数 ⇒ 报红（变异 **M48**）。
- ✅ **第三十轮：见证报告的 artifact 锚定**（第二十九轮核验 Critical-1 的修法）——
  见证**成功后**把契约行写进报告文件（路径由 `CM3_WITNESS_REPORT` 给出 ⇒ 不设就不写）
  ⇒ 工作流**必须消费它**（`test -s`）⇒ 见证步骤被换成**永不执行的诱饵**时
  ⇒ 报告不存在 ⇒ **CI 红**；⓪d′ 要求见证调用**恰好一条** + 报告消费**恰好一条**。
- ⚠️ **第三十轮如实登记的边界**（第二十九轮核验实测）：
  · **自测步可被「连断言清单都伪造好」的假守卫骗过**：断言清单住在守卫本体
    ⇒ 假守卫自带一份「全 True」的清单 ⇒ 自测步**会绿**
    ⇒ ⇒ 抓它的是**变异步**（实现已搬出守卫本体）；
  · **⓪d′ 不解析 `if:`** ⇒ 见证步骤被加 `if: false` 时 ⓪d′ 看不出来
    ⇒ 由 **artifact 消费**兜底（报告不存在 ⇒ CI 红）⇒ 两侧都堵才闭环；
  · **替换自测 / 变异入口文件** ⇒ 该 CI 步骤**静默变绿**（旧文档说「会报红」是**说反的**）
    ⇒ 其余步骤**不依赖它** ⇒ 三个步骤会**一起变绿**
    ⇒ 唯一的堵法是**仓库外的锚点**（CI required check）⇒ 私有仓 + 套餐限制**当前不可用**。
    ⇒ ⚠️ **收尾之三十六 订正**：上面「私有仓 + 套餐限制**当前不可用**」是**第三十轮当时**的状态
      ⇒ 现在本仓已是 **public** ⇒ branch protection **已启用** ⇒ ⇒ 这条堵法**已经可用**
      ⇒ ⇒ ⇒ ⇒ （⚠️ 仅 **PR 合并路径**；admin 直推 main 仍可绕过）
- ⚠️ **第三十一轮如实登记**：观察器住在**见证方进程里**（与版式见证同族）⇒ 刻意去找它的
  对手**理论上能篡改**；观察器只认「被 spawn 的脚本内容」⇒ 「跑了守卫却没做断言」这类
  **语义造假**看不出来（属**代码审查**事项）；观察器与实现**同仓** ⇒ **同改两处**的对手
  仍能骗过对账 ⇒ 需**仓库外的锚点**（当前不可用）。
  ⇒ ⚠️ **收尾之三十六 订正**：上面「（当前不可用）」是**当时**的状态 ⇒ 现在本仓已是 **public**
    ⇒ branch protection **已启用** ⇒ ⇒ 「仓库外的锚点」**已可用**
    ⇒ ⇒ ⇒ ⇒ （⚠️ 仅 **PR 合并路径**；admin 直推 main 仍可绕过）
- ⚠️ **守卫对工作区有副作用**（第二十五轮 I-3 实测）：导入 owner 会让 Python 在
  `Scripts/__pycache__/` 落下 `.pyc`（已被 `.gitignore` 覆盖 ⇒ 不入 changeset）
  ⇒ 「守卫只读工作区」这句**不准确**。


用法
----
    python3 Scripts/check-count-contracts.py                # 跑全部检查

⚠️ **自测与变异套件各住一个独立文件**（第二十八轮独立核验 High-3 的修法）：
    python3 Scripts/check-count-contracts-self-test.py        # 只跑本守卫的自测
    python3 Scripts/check-count-contracts-mutation-runner.py  # 证明本守卫有牙齿
  ⇒ 原先三种入口在**同一个文件**里 ⇒ 那个文件被替换成 `sys.exit(0)`
  ⇒ **三个 CI 步骤一起变空操作**且无人察觉 ⇒ 现在拆开，且两个新入口
  **导入失败或产出缺失时一律响亮失败**。
  ⇒ ⚠️ **第三十轮再进一步**：两个入口**不再采信守卫本体的自报**
    （自测入口**自己执行**断言清单；变异入口**直接 import 实现文件**跑套件）
    ⇒ 把守卫本体换成**良构假实现** ⇒ **只改 1 个文件** ⇒ 变异步**必红**。

退出码：0 = 全部符合预期；1 = 有断言不符合预期；2 = 环境不满足（含未知参数）
"""

from __future__ import annotations

import ast
import contextlib
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tokenize
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

#: 仓库根 —— 可用 `CM3_ROOT` 覆盖（变异套件在临时副本上跑时用）。
REPO = Path(os.environ.get("CM3_ROOT", str(Path(__file__).resolve().parents[1]))).resolve()

#: 文档侧要扫的文件后缀（残留扫描）。
DOC_SUFFIXES = frozenset({".md", ".yml", ".yaml", ".txt", ".sh"})

#: 源码侧要扫的文件后缀（硬编码检查）。
CODE_SUFFIXES = frozenset({".py"})

#: 扫描时跳过的目录名。
#:
#: ⚠️ `.workbuddy` 是**入库的 agent 记忆目录**（第二十轮 Info-4 实测）
#:   ⇒ 里面写「N 条变异」这类**叙述**会让守卫误红 ⇒ 不扫。
SKIP_DIRS = frozenset({".git", "target", "node_modules", ".build", ".workbuddy"})


@dataclass(frozen=True)
class Suite:
    """一个「条数契约」的套件。

    ⚠️ **真值只能从 `owner` 的 `attr` 读** ⇒ 不得在守卫里另抄一份数字。
    """

    #: 套件 id（**全仓唯一** ⇒ 标记用它）。
    slug: str
    #: 真值来源脚本（相对仓库根）；``None`` ⇒ **本守卫自己**（直接读模块全局）。
    owner: str | None
    #: 真值属性名（list/tuple ⇒ 取长度；int ⇒ 取值）。
    attr: str
    #: 这个套件用的**单位**（如「条变异」「个用例」）⇒ 用于核对行内数字。
    unit: str
    #: 给人看的名字（报错信息用）。
    title: str
    #: ⚠️ **可选**（第三十四轮换机制）：真值属性是一个**用例登记表**时 ⇒
    #:   真值 = 登记表里该 `kind` 的**条数**（**现算** ⇒ 代码里没有手写副本可腐烂）。
    kind: str | None = None


#: 全部套件（**一个套件一条**，不是「一个副本一条」⇒ 新增副本不需要登记）。
#:
#: ⚠️ `attr` 指向的属性**必须**由 owner 脚本自己保证与实际一致
#:   （如 `check-stage0-perf-evidence.py` 的 `PERF_EVIDENCE_MUTATION_COUNT` 每次运行都自校验）。
SUITES: tuple[Suite, ...] = (
    Suite(
        "arch-mutations",
        "Scripts/architecture-mutation-suite.py",
        "MUTATIONS",
        "条变异",
        "架构守卫变异套件",
    ),
    Suite(
        "scan-gate-mutations",
        "Scripts/check-harness-scan-gate.py",
        "MUTATIONS",
        "条变异",
        "扫描门守卫变异套件",
    ),
    Suite(
        "doc-contracts-mutations",
        "Scripts/check-stage0-doc-contracts.py",
        "SELF_MUTATION_COUNT",
        "条变异",
        "文档契约守卫变异套件",
    ),
    Suite(
        "doc-contracts-self-tests",
        "Scripts/check-stage0-doc-contracts.py",
        "SELF_TEST_COUNT",
        "项",
        "文档契约守卫自测套件",
    ),
    Suite(
        "exit-code-fault-injections",
        "Scripts/stage0/mutation-suite.py",
        "MUTATIONS",
        "条故障注入",
        "退出码自测变异套件",
    ),
    Suite(
        "exit-code-independence-assertions",
        "Scripts/stage0/mutation-suite.py",
        "INDEPENDENCE_ASSERTIONS",
        "条独立性断言",
        "退出码自测独立性断言",
    ),
    Suite(
        "plaintext-scan-self-tests",
        "Scripts/check-stage0-plaintext-scan.py",
        "SELF_TEST_COUNT",
        "个用例",
        "独立扫描器自测",
    ),
    Suite(
        "perf-evidence-mutations",
        "Scripts/check-stage0-perf-evidence.py",
        "PERF_EVIDENCE_MUTATION_COUNT",
        "条变异",
        "性能证据守卫变异套件",
    ),
    Suite(
        "layout-mutation-items",
        "Scripts/lint-main-window-layout-mutation-suite.py",
        "CASES",
        "项",
        "主窗口版式守卫变异套件",
    ),
    # ⚠️ **子项 breakdown 也要守**（第十九轮 L-2 实测）：
    #   「总数守住了、组成没守住」是同一个病的另一个维度 ——
    #   把一个违规注入用例改成假阳性用例（**总数不变**）⇒
    #   文档里的「违规注入 / 假阳性断言」子项计数当场腐烂，而**全部守卫仍然全绿**。
    # ⇒ 四个子项**各自**是一条独立的契约（文档里逐项绑定标记）。
    # ⚠️ 单位刻意**互不相同**（且都不含「项」）⇒ 同一行可以同时声明四个子项
    #   而不会触发「行内同单位数字不一致」的歧义判定。
    # ⚠️ **第三十四轮换机制**：这四个数**不再**是手写常量 ⇒ 改为**现算**：
    #   版式套件的模块体**只登记**用例（`CASES`）⇒ 守卫导入它即可数出
    #   「总数」与「按 kind 的 breakdown」⇒ 代码里**没有**可腐烂的副本。
    Suite(
        "layout-base-count",
        "Scripts/lint-main-window-layout-mutation-suite.py",
        "CASES",
        "基线",
        "主窗口版式套件·基线用例数",
        kind="baseline",
    ),
    Suite(
        "layout-inject-count",
        "Scripts/lint-main-window-layout-mutation-suite.py",
        "CASES",
        "违规注入",
        "主窗口版式套件·违规注入用例数",
        kind="inject",
    ),
    Suite(
        "layout-fp-count",
        "Scripts/lint-main-window-layout-mutation-suite.py",
        "CASES",
        "假阳性断言",
        "主窗口版式套件·假阳性断言用例数",
        kind="fp",
    ),
    Suite(
        "layout-self-count",
        "Scripts/lint-main-window-layout-mutation-suite.py",
        "CASES",
        "套件自检",
        "主窗口版式套件·套件自身自检数",
        kind="selftest",
    ),
    # ⚠️ **本守卫自己**的两个套件（Info I-5 的同一条原则：守卫自己的条数也要机器契约）
    # ⚠️ **第三十轮（第二十九轮核验 High-1 的修法）**：变异套件的**实现搬出了守卫本体**
    #   ⇒ 它的 owner **不是本守卫自己**，而是**实现所在的那个文件**
    #   ⇒ 守卫只**单向 import** 它读 `len(MUTATIONS)` 真值（实现不 import 守卫 ⇒ 无环）
    #   ⇒ 守卫本体被换成**良构假实现**时，本条契约的真值**不受它控制** ⇒ 假实现无法自证。
    Suite(
        "count-contracts-mutations",
        "Scripts/count-contracts-mutations.py",
        "MUTATIONS",
        "条变异",
        "条数契约守卫变异套件",
    ),
    Suite(
        "count-contracts-self-tests",
        None,
        "COUNT_CONTRACTS_SELF_TEST_COUNT",
        # ⚠️ 单位是「组断言」而**不是**「项」：守卫自己输出的就是
        #   「本守卫自测通过（N 组断言全部按预期）」⇒ 文档必须**逐字**引用真输出
        #   （第二十三轮独立核验 F4：文档写「N 项断言」而真实输出是「N 组断言」）。
        "组断言",
        "条数契约守卫自测套件",
    ),
    Suite(
        # ⚠️ **第四十一轮收尾之十二新增**：反向对照套件**进仓**
        #   （在仓外 ⇒ CI 从不执行 ⇒ 它自己腐烂无人报警）
        #   ⇒ 它的条数同样是契约 ⇒ 文档里的数字必须与清单现算一致。
        #   ⚠️ 单位沿用「条变异」⇒ 与其它变异套件同口径。
        "ci-corpus-gate-reverse-mutations",
        "Scripts/check-ci-corpus-gate-reverse.py",
        "MUTATIONS",
        "条变异",
        "CI 语料门禁守卫反向对照套件",
    ),
    Suite(
        # ⚠️ **第四十一轮新增**：CI 语料门禁守卫的自测条数同样是契约
        #   （文档里引用了它的真输出 ⇒ 数字会腐烂 ⇒ 必须有机器校验）。
        #   单位是「组断言」⇒ 与本守卫自己的输出口径一致。
        "ci-corpus-gate-self-tests",
        "Scripts/check-ci-corpus-gate.py",
        "SELF_TEST_COUNT",
        "组断言",
        "CI 语料门禁守卫自测套件",
    ),
)

SUITES_BY_SLUG = {s.slug: s for s in SUITES}

#: 全部**已登记的单位词**（⇒ 带标记的行里若出现**别的**单位的条数声明 ⇒ 报红）。
REGISTERED_UNITS: tuple[str, ...] = tuple(sorted({s.unit for s in SUITES}))

#: HTML 注释形式的标记（markdown / 纯文本）。
MARKER_HTML = re.compile(r"<!--\s*cm3-count:([a-z][a-z0-9-]*)=(\d+)\s*-->")

#: `#` 注释形式的标记（YAML workflow / shell / markdown 代码块）。
#: ⚠️ 要求 `#` 前面是行首或空白 ⇒ 不会误匹配 URL 里的 `#`。
MARKER_HASH = re.compile(r"(?:^|\s)#\s*cm3-count:([a-z][a-z0-9-]*)=(\d+)\b")

#: 数字的**书写形态** —— ASCII / 全角 / 带圈 / 汉字。
#:
#: ⚠️ **第二十一轮 Low-1 实测**：原先只认 `\d+` ⇒「N 条变异」（汉字 / 带圈 / 全角各种写法）
#:   「N 条变异」「N 条 变异」「自测通过(N 项…」（半角括号）**全是无人看守的
#:   手写副本** ⇒ 中文文档里很自然的写法就是绕过口。
_NUM_PATTERN = (
    r"(?:[0-9０-９][0-9０-９_]*"
    r"|[①-⑳⒈-⒛]"
    r"|[零〇一二两三四五六七八九十百千]+)"
)

#: 行尾数字（可带分数分母）—— 用在「单位词前面紧邻的数字」。
_TRAILING_NUMBER_RE = re.compile(
    r"(?P<num>" + _NUM_PATTERN + r")\s*(?:/\s*(?P<den>" + _NUM_PATTERN + r"))?\s*$"
)

#: 带圈数字 → 数值（①-⑳ 与 ⑴-⒛ 两段）。
_CIRCLED_DIGITS: dict[str, int] = {chr(0x2460 + i): i + 1 for i in range(20)}
_CIRCLED_DIGITS.update({chr(0x2474 + i): i + 1 for i in range(20)})

#: 汉字数字 → 数值。
_CN_DIGITS: dict[str, int] = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}
_CN_UNITS: dict[str, int] = {"十": 10, "百": 100, "千": 1000}

#: 「项」的**窄化**措辞 —— 只有这三种算条数声明。
#:
#: ⚠️ 「项」被窄化过：全仓有**大量**非契约用法（「N 项冒烟」「§5 第 N 项：」……）
#:   ⇒ 只认三种措辞：带冒号的「自测通过（N 项」/ 带等号的「N 项 =」/
#:   带「变异验证」的「N 项变异验证」。
#: ⚠️ **半角括号也算**（第二十一轮 Low-1 实测：「自测通过(N 项…」原先完全失明）。
_ITEM_RESIDUAL_RE = re.compile(
    r"自测通过[（(]\s*" + _NUM_PATTERN + r"\s*项"
    r"|" + _NUM_PATTERN + r"\s*项\s*="
    r"|" + _NUM_PATTERN + r"\s*项变异验证"
)

#: 豁免标记（写在**同一行** ⇒ 该行不参与**残留扫描**）。
#:
#: ⚠️ **默认是「报红」**（fail-closed）—— 只有**显式**写豁免才放行
#:   ⇒ 新增副本若忘了绑定，会当场暴露，而不是静默失明。
#: ⚠️ 豁免**必须写理由**（`cm3-exempt:<理由>`）⇒ 审阅者看得见它放行了什么。
#:   ⚠️ **第二十一轮 Low-2 实测**：原先只判「行里有没有这个记号」⇒ 空理由照样放行
#:     ⇒ 现在理由为空 ⇒ **不放行**（并单独报红）。
#: ⚠️ **一个豁免记号只放行一处声明**（第二十一轮 Low-2 实测）：
#:   原先「整行豁免」⇒ 一行里两个不同套件的未绑定声明被一个记号一起放过
#:   ⇒ 现在**声明数 > 豁免记号数** ⇒ 不放行。
#: ⚠️ **豁免只作用于残留扫描** ⇒ 豁免行上的**标记仍会被校验**（第十八轮 M-2 实测的绕过口）。
EXEMPT_MARK = "cm3-exempt:"


def exemption_reasons(line: str) -> list[str]:
    """该行上的**全部**豁免理由（每个 `cm3-exempt:` 记号一个；空理由 ⇒ 空串）。

    ⚠️ **按记号切分**（不是贪婪匹配到行尾）⇒ 一行写多个记号时理由不会互相吞掉。
    ⚠️ 记号后面常跟着 `<!--`（HTML 注释的收尾）⇒ 一并去掉，免得理由看起来像半截标签。
    """
    parts = line.split(EXEMPT_MARK)
    if len(parts) == 1:
        return []
    reasons: list[str] = []
    for part in parts[1:]:
        cleaned = part.strip()
        if cleaned.endswith("<!--"):
            cleaned = cleaned[: -len("<!--")].strip()
        if cleaned.endswith("-->"):
            cleaned = cleaned[: -len("-->")].strip()
        reasons.append(cleaned)
    return reasons


def exemption_applies(line: str) -> bool:
    """该行是否**被豁免**（理由齐备 + 豁免记号数 ≥ 条数声明的**处数**）。

    ⚠️ **按「处」计数，不按「单位」计数**（第二十二轮 Low-1 实测）：
      同一行里**两处同单位**声明也必须写两个记号 ⇒ 否则一个记号就能遮住两处。
    ⚠️ **理由为空 ⇒ 不放行**（第二十一轮 Low-2 实测）。
    """
    reasons = exemption_reasons(line)
    if not reasons or not all(reason for reason in reasons):
        return False
    return len(reasons) >= residual_declaration_count(line)


def _parse_int_token(token: str) -> int | None:
    """把一个数字记号解析成整数（ASCII / 全角 / 带圈 / 汉字）。

    ⚠️ **全角数字不需要特判**（第二十二轮 Info-1 实测）：
      Python 的 `str.isdigit()` 与 `int()` **原生支持** Unicode 十进制数字
      （`'１３'.isdigit()` 为真、`int('１３')` == 13）⇒ 原先那段全角专用分支
      是**死代码** ⇒ 已删（留着会让人以为它在起作用）。
    """
    if not token:
        return None
    if token in _CIRCLED_DIGITS:
        return _CIRCLED_DIGITS[token]
    if token.isdigit():
        return int(token.replace("_", ""))
    return _cn_to_int(token)


def _is_chinese_numeral(token: str) -> bool:
    """这个数字记号是不是**汉字**写的（ASCII 数字一律按条数处理）。"""
    return bool(token) and all(ch in _CN_DIGITS or ch in _CN_UNITS for ch in token)


def _cn_to_int(text: str) -> int | None:
    """汉字数字 → 整数（支持 十三 / 二十 / 二十三 / 一百二十三）。"""
    if not text:
        return None
    total = 0
    number = 0
    seen = False
    for ch in text:
        if ch in _CN_DIGITS:
            number = _CN_DIGITS[ch]
            seen = True
        elif ch in _CN_UNITS:
            total += (number if number else 1) * _CN_UNITS[ch]
            number = 0
            seen = True
        else:
            return None
    return total + number if seen else None


def residual_unit_hits(line: str) -> list[str]:
    """该行里**声明了条数**的已登记单位（每个单位只报一次）。

    ⚠️ 「项」按**窄化措辞**判（见 `_ITEM_RESIDUAL_RE`）；
      其它单位按「数字紧邻单位词」判（数字形态见 `_NUM_PATTERN`）。
    """
    hits: list[str] = []
    for unit in REGISTERED_UNITS:
        if unit == "项":
            if _ITEM_RESIDUAL_RE.search(line):
                hits.append(unit)
        elif unit_occurrences(line, unit):
            hits.append(unit)
    return hits


def residual_declaration_count(line: str) -> int:
    """该行里**条数声明的处数**（不是单位数）。

    ⚠️ **按「处」计数，不按「单位」计数**（第二十二轮 Low-1 实测）：
      原先按单位去重 ⇒ 同一行里**两处同单位**声明只需一个豁免记号
      ⇒ 与「一个记号只放行一处声明」的承诺不符。
    """
    total = 0
    for unit in REGISTERED_UNITS:
        if unit == "项":
            total += len(list(_ITEM_RESIDUAL_RE.finditer(line)))
        else:
            total += len(unit_occurrences(line, unit))
    return total


# ── 真值读取 ────────────────────────────────────────────────────────────────

#: 已导入的 owner 模块（**按路径缓存** ⇒ 同一个文件只导入一次）。
_OWNER_CACHE: dict[str, ModuleType] = {}


def load_owner(owner_rel: str) -> ModuleType:
    """导入 owner 脚本（**不执行** `main` ⇒ 无副作用）。

    ⚠️ **缓存**：同一个 owner 被多个套件引用（版式套件的 5 个子项都指向同一个
      变异套件）⇒ 不缓存就会**重复导入**多次 ⇒ 导入期的副作用会被放大 N 倍。
    """
    cached = _OWNER_CACHE.get(owner_rel)
    if cached is not None:
        return cached
    path = REPO / owner_rel
    if not path.exists():
        raise FileNotFoundError(f"真值来源脚本不存在：{owner_rel}")
    import importlib.util

    mod_name = "cm3_owner_" + re.sub(r"[^a-z0-9]+", "_", owner_rel.lower())
    spec = importlib.util.spec_from_file_location(mod_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载：{owner_rel}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = module
    spec.loader.exec_module(module)
    _OWNER_CACHE[owner_rel] = module
    return module


#: owner 模块里「导入期一旦执行过用例就会出现」的属性名（**协议**）。
IMPORT_PURITY_ATTRS = ("results",)


def check_import_purity(suite: Suite, module: ModuleType) -> list[str]:
    """**导入期纯度**：owner 模块被导入时**不得执行任何用例**。

    ⚠️ **为什么要有这一层**（第二十四轮 F-1 实测的绕过口）：
      版式套件的用例登记表（`CASES`）在导入期填好 ⇒ 外部守卫数的是**登记表**。
      ⇒ 若有人在**模块体**里绕过 `case()` / `selfcheck()` 登记、直接执行用例，
        那些用例**不在登记表里**（守卫数不到）**却真的跑了**
        ⇒ 套件自己报出的条数与文档承诺**各说各话**
        ⇒ 而守卫**看不出来**（第二十四轮实测：守卫 rc=0 假绿）。
      ⇒ 现在导入后立刻检查「有没有已经跑过的用例」⇒ 有 ⇒ 当场报红。
    ⇒ 这是**套件侧** `_registry_gap` 的**另一层**（互为冗余）：
      套件侧管「跑完之后对不对」，本侧管「导入的时候就已经跑过了」。
    """
    problems: list[str] = []
    for attr in IMPORT_PURITY_ATTRS:
        value = getattr(module, attr, None)
        if isinstance(value, list) and value:
            problems.append(
                f"{suite.owner} 在**导入期**就执行了 {len(value)} 条用例"
                f"（`{attr}` 非空）⇒ 绕过了 `case()` / `selfcheck()` 登记"
                f" ⇒ 外部守卫数的是登记表 ⇒ 看不出来 ⇒ 请改用登记入口"
            )
    return problems


def _as_count(value: object) -> int:
    """把属性值换算成条数（list/tuple ⇒ 长度；int ⇒ 值）。"""
    if isinstance(value, (list, tuple)):
        return len(value)
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise TypeError(f"{value!r} 不是 list/int ⇒ 无法读条数")


def suite_count(suite: Suite) -> int:
    """读套件的真值条数（**来自 owner 的代码** ⇒ 不手写）。

    ⚠️ `owner is None` ⇒ 套件归**本守卫自己**所有 ⇒ 直接读模块全局
    （避免「自己 import 自己」⇒ 同一文件被加载两遍）。
    ⚠️ **第三十四轮换机制**：`kind` 非空 ⇒ 真值 = owner 的**用例登记表**里
      该 kind 的**条数**（**现算**）⇒ 版式套件的条数**不再**来自任何手写常量。
    """
    if suite.owner is None:
        if suite.attr not in globals():
            raise AttributeError(f"本守卫自己没有属性 {suite.attr}")
        value = globals()[suite.attr]
    else:
        module = load_owner(suite.owner)
        if not hasattr(module, suite.attr):
            raise AttributeError(f"{suite.owner} 里没有属性 {suite.attr}")
        value = getattr(module, suite.attr)
    if suite.kind is not None:
        return sum(1 for item in value if getattr(item, "kind", None) == suite.kind)
    return _as_count(value)


# ── 行内数字解析 ────────────────────────────────────────────────────────────

#: 单位词的匹配式缓存（允许单位词**内部**有空白：「N 条 变异」也算）。
_UNIT_REGEX_CACHE: dict[str, re.Pattern[str]] = {}


def unit_regex(unit: str) -> re.Pattern[str]:
    """单位词的匹配式（**允许单位词内部有空白**）。"""
    cached = _UNIT_REGEX_CACHE.get(unit)
    if cached is None:
        cached = re.compile(r"[\s\u3000]*".join(re.escape(ch) for ch in unit))
        _UNIT_REGEX_CACHE[unit] = cached
    return cached


def unit_occurrences(line: str, unit: str) -> list[tuple[int, int | None]]:
    """返回行里**紧跟在 `unit` 之前**的数字（支持分数写法 + 多种数字形态）。

    每项 = (分子, 分母或 None)。**按出现顺序**排列。

    ⚠️ **第二十一轮 Low-1 实测**：原先只认 ASCII 数字且单位词必须**逐字紧邻**
      ⇒「N 条变异」（汉字 / 带圈 / 全角各种写法）与「N 条 变异」全是**无人看守的手写副本**。
    """
    found: list[tuple[int, int | None]] = []
    for match in unit_regex(unit).finditer(line):
        head = line[: match.start()]
        num = _TRAILING_NUMBER_RE.search(head)
        if num is None:
            continue
        token = num.group("num")
        # ⚠️ **「第 N 个」是序数，不是计数**（第二十一轮 Low-1 修复的配套判定）：
        #   「第二个用例」＝「the second use case」，不是「N 个用例」⇒ 不算声明。
        if head[: num.start("num")].endswith("第"):
            continue
        # ⚠️ **汉字的「一」是「不定量词」**（第二十一轮 Low-1 修复的配套判定）：
        #   「一条变异」＝「a mutation」，「每一条变异」＝「每一条」——
        #   **不是**在声明条数 ⇒ 不算声明。
        #   （ASCII 的「1」一律按条数处理 ⇒ 与既有行为一致。）
        if _is_chinese_numeral(token) and _parse_int_token(token) == 1:
            continue
        numerator = _parse_int_token(token)
        if numerator is None:
            continue
        denom: int | None = None
        if num.group("den"):
            parsed = _parse_int_token(num.group("den"))
            if parsed is None:
                continue
            denom = parsed
        found.append((numerator, denom))
    return found


def line_declares(line: str, count: int, unit: str) -> tuple[bool, str]:
    """行里**声明的**条数是否恰好是 `count` 个 `unit`；返回 (是否符合, 不符合的原因)。

    ⚠️ **行内该单位的「所有出现」必须一致，且等于真值**：
      - 第十八轮 M-1：原先是「任意一个同单位数字匹配即算通过」
        ⇒ 被篡改的声明能靠**另一个无关数字**蒙混过关
        ⇒ 改成绑定「第一次出现」；
      - ⚠️ **第十九轮 M-1 实测：「第一次出现」本身仍可被绕过** ——
        在**真正的声明之前**放一个**恰好等于真值**的同单位数字（前置诱饵）
        ⇒ 第一次出现就是诱饵 ⇒ 被篡改的声明蒙混过关 ⇒ **实测 rc=0 假绿**。
      ⇒ 现在要求**全部一致**：行内该单位的每一次出现都必须是**同一个值**，
        且那个值等于真值 ⇒ **前置诱饵、后置诱饵、分数写法一律判红**。
    ⇒ 分数写法要求**分子分母都等于** `count`（「13/14」判为不符合）。
    """
    occ = unit_occurrences(line, unit)
    if not occ:
        return False, "行内**并没有声明"
    if len(set(occ)) > 1:
        shown = "、".join(f"{n}" + (f"/{d}" if d is not None else "") for n, d in occ)
        return False, (
            f"行内有多处同单位声明（{shown}）"
            f" ⇒ **无法判定**哪一处是本套件的条数"
            f"（请把这一行里的该单位数字收敛成**唯一一处**）"
        )
    num, denom = occ[0]
    if num != count or (denom is not None and denom != count):
        shown = f"{num}" + (f"/{denom}" if denom is not None else "")
        return False, f"行内声明的是 {shown}，而真值是 {count} ⇒ 条数对不上"
    return True, ""


def strip_markers(line: str) -> str:
    """把行里的标记**摘掉**（避免标记自身的数字干扰判断）。"""
    return MARKER_HTML.sub(" ", MARKER_HASH.sub(" ", line))


# ── 文件遍历 ────────────────────────────────────────────────────────────────

def iter_scanned_files() -> list[Path]:
    """全仓可扫文件（**发现式** ⇒ 不维护文件清单）。

    ⚠️ **本守卫自己的文件也在扫描范围内**（第十八轮 L-2 实测：自我豁免已经
    造成实际损害 —— 守卫自己的文档串里就有腐烂的手写副本）⇒
    本文件里的示例/夹具字符串一律**运行期拼接**（不匹配任何静态模式）。
    """
    out: list[Path] = []
    for path in REPO.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix in DOC_SUFFIXES or path.suffix in CODE_SUFFIXES:
            out.append(path)
    return sorted(out)


def code_only_lines(text: str) -> list[tuple[int, str]]:
    """返回「去掉注释与**文档字符串**」后的代码行。

    ⚠️ **单行字符串（`print("…N 个用例…")`）保留** ⇒ 硬编码在输出串里的数字
    **能被看见** ⇒ 那正是要抓的腐烂形态。
    ⚠️ **文档字符串抹掉** ⇒ 叙述性文字不会被误判成契约声明。

    ⇒ **文档字符串的判定**（「整个逻辑行只有一个字符串字面量」）比「按三引号计数」
    可靠得多：单行文档串同样会被正确识别，而 `x = "普通字符串"` 不会被。
    """
    lines = text.splitlines()
    masked = list(lines)

    def blank(tok: tokenize.TokenInfo) -> None:
        (start_row, start_col), (end_row, _) = tok.start, tok.end
        for row in range(start_row, end_row + 1):
            idx = row - 1
            if idx >= len(masked):
                break
            masked[idx] = masked[idx][:start_col] if row == start_row else ""

    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return list(enumerate(lines, 1))

    # ① 注释一律抹掉；**多行字符串**也抹掉
    #    ⚠️ 多行字符串常是「夹具/数据块」（例如本守卫自己的变异夹具原文）
    #    ⇒ 留着它们会让「代码里出现过某个名字」这类判据**自指命中**。
    for tok in tokens:
        if tok.type == tokenize.COMMENT:
            blank(tok)
        elif tok.type == tokenize.STRING and tok.end[0] > tok.start[0]:
            blank(tok)

    # ② 文档字符串抹掉：整个逻辑行**只有**那一个字符串字面量
    trivia = (tokenize.NL, tokenize.NEWLINE, tokenize.INDENT,
              tokenize.DEDENT, tokenize.COMMENT, tokenize.ENDMARKER)
    logical: list[tokenize.TokenInfo] = []

    def flush() -> None:
        significant = [t for t in logical if t.type not in trivia]
        if len(significant) == 1 and significant[0].type == tokenize.STRING:
            blank(significant[0])
        logical.clear()

    for tok in tokens:
        if tok.type == tokenize.NEWLINE:
            flush()
            continue
        if tok.type in trivia:
            continue
        logical.append(tok)
    flush()

    return list(enumerate(masked, 1))


# ── 检查 ①：标记本身 ───────────────────────────────────────────────────────

def check_markers() -> tuple[list[str], dict[str, int]]:
    """校验每个标记：套件已注册 / 条数与代码真值一致 / 行内确实声明了这个数。

    返回 (问题列表, 各套件被标记到的次数)。

    ⚠️ **豁免行也要校验**（第十八轮 M-2 实测的绕过口）：
      豁免只作用于**残留扫描** ⇒ 否则「一行 `cm3-exempt:` 就能让错标记变绿」，
      且该标记还会被**静默移出统计口径**（标记数从 N 变 N-1，无任何告警）。
    ⚠️ **读不出来的文件必须报红**（第二十一轮 Low-3 实测）：
      原先 `except UnicodeDecodeError: continue` ⇒ 该文件**隐形**却照样报绿。
    ⚠️ **已登记套件一个副本都没有 ⇒ 报红**（第二十一轮 Low-4 实测）：
      原先只**打印**警告、不参与退出码 ⇒ 「没人看守」与「看守一致」得到同一个结论
      ⇒ 改个文件名就能静默丢覆盖。
    """
    problems: list[str] = []
    seen: dict[str, int] = {s.slug: 0 for s in SUITES}
    counts = {s.slug: suite_count(s) for s in SUITES}

    for path in iter_scanned_files():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError) as exc:
            problems.append(
                f"{path.relative_to(REPO)}：**读不出来**（{type(exc).__name__}）"
                f" ⇒ 该文件对标记校验**完全隐形** ⇒ 不得静默放过"
            )
            continue
        rel = path.relative_to(REPO)
        for lineno, line in enumerate(text.splitlines(), 1):
            marks = list(MARKER_HTML.finditer(line)) + list(MARKER_HASH.finditer(line))
            if not marks:
                continue
            bare = strip_markers(line)
            for mark in marks:
                slug, raw = mark.group(1), int(mark.group(2))
                suite = SUITES_BY_SLUG.get(slug)
                if suite is None:
                    problems.append(
                        f"{rel}:{lineno}：标记里的套件 id「{slug}」**未注册**"
                        f" ⇒ 请在 Scripts/check-count-contracts.py 的 SUITES 里登记"
                    )
                    continue
                seen[slug] += 1
                truth = counts[slug]
                if raw != truth:
                    problems.append(
                        f"{rel}:{lineno}：套件「{slug}」的标记写着 {raw}，"
                        f"而代码真值是 {truth} ⇒ 条数已漂移"
                    )
                    continue
                ok, reason = line_declares(bare, truth, suite.unit)
                if not ok:
                    problems.append(
                        f"{rel}:{lineno}：套件「{slug}」的标记说 {truth} {suite.unit}，"
                        f"但{reason} ⇒ 标记与正文对不上"
                    )

    # ⚠️ **已登记套件一个副本都没有 ⇒ 报红**（第二十一轮 Low-4 实测）：
    #   原先只打印警告、不参与退出码 ⇒ 把某个套件的**唯一那份**文档改名，
    #   那个套件就彻底失去看守，而守卫**依然报绿** ⇒
    #   「没人看守」与「看守一致」在退出码上完全不可区分。
    for slug, n in seen.items():
        if n == 0:
            suite = SUITES_BY_SLUG[slug]
            problems.append(
                f"已登记套件「{slug}」（{suite.title}）**当前没有任何副本**"
                f" ⇒ 它就是「没人看守的真值」⇒ 请至少保留一处带标记的副本"
            )
    return problems, seen


# ── 检查 ②：残留扫描（fail-closed） ────────────────────────────────────────

def prose_lines(text: str) -> list[tuple[int, str]]:
    """返回「**散文**」行（注释 + 文档字符串），按行号排序。

    ⚠️ **为什么 `.py` 只扫散文**（第十九轮 L-1 实测的修复）：
      `.py` 里的**字符串字面量**常常是**夹具/搜索键**
      （例如「`✅ N/N 条变异全部符合预期`」就是套件用来在文档里定位的那段原文）
      ⇒ 把字符串字面量也算成「条数声明」会**成片误报**。
      ⇒ 但**注释与文档字符串**是真正的散文 ⇒ 那里出现「N 条变异」就是**手写副本**，
        会随代码一起腐烂 ⇒ **必须扫**。
    ⚠️ **第二十一轮 Low-3 实测**：原先 tokenize 失败就 `return []`
      ⇒ 语法错误的 `.py` 的散文**一条都没扫**却照样报绿 ⇒ 假绿。
      ⇒ 现在**抛异常**（由调用方报红）。
    """
    lines = text.splitlines()
    prose: set[int] = set()
    trivia = (tokenize.NL, tokenize.NEWLINE, tokenize.INDENT,
              tokenize.DEDENT, tokenize.COMMENT, tokenize.ENDMARKER)
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError) as exc:
        raise ValueError(f"tokenize 失败：{type(exc).__name__}: {exc}") from exc

    def mark_docstring(tok: tokenize.TokenInfo) -> None:
        """把**整个文档字符串**的行都算作散文（⚠️ 含续行 —— 第二十轮 Low-1 实测的漏网）。"""
        (srow, _), (erow, _) = tok.start, tok.end
        for row in range(srow, erow + 1):
            if row - 1 < len(lines):
                prose.add(row)

    logical: list[tokenize.TokenInfo] = []
    for tok in tokens:
        if tok.type == tokenize.COMMENT:
            prose.add(tok.start[0])
            continue
        if tok.type == tokenize.NEWLINE:
            significant = [t for t in logical if t.type not in trivia]
            if len(significant) == 1 and significant[0].type == tokenize.STRING:
                mark_docstring(significant[0])
            logical.clear()
            continue
        if tok.type in trivia:
            continue
        logical.append(tok)
    significant = [t for t in logical if t.type not in trivia]
    if len(significant) == 1 and significant[0].type == tokenize.STRING:
        mark_docstring(significant[0])
    return [(i, lines[i - 1]) for i in sorted(prose) if i - 1 < len(lines)]


def check_residual() -> tuple[list[str], list[str]]:
    """凡是**说了条数**却没有标记的行 ⇒ 报红。

    ⇒ 这是「新增副本不再失明」的关键：**漏登记**会当场暴露。

    ⚠️ **覆盖域（第十九轮 L-1 实测后如实登记）**：
      - 文档类文件（`.md` / `.yml` / `.yaml` / `.txt` / `.sh`）：**全文**扫；
      - 源码文件（`.py`）：**只扫注释与文档字符串**（散文）⇒
        字符串字面量里的夹具原文**不扫**（它们是搜索键，不是声明）。
      ⇒ 「`.py` 的代码行里写了手写条数」**不在本守卫管辖范围**
        （owner 脚本另有检查 ③ 覆盖）。
    ⚠️ **读不出来的文件必须响亮失败**（第二十一轮 Low-3 实测）：
      原先 `except UnicodeDecodeError: continue` ⇒ 整个文件对检查 ① / ② **隐形**
      ⇒ 守卫却照样报绿 ⇒ 与「fail-closed」的定位相悖。
      ⇒ 现在：**读不出来 ⇒ 报红**（不是静默跳过）。

    返回 (问题列表, 被豁免的行)。
    """
    problems: list[str] = []
    exempted: list[str] = []
    for path in iter_scanned_files():
        is_doc = path.suffix in DOC_SUFFIXES
        is_code = path.suffix in CODE_SUFFIXES
        if not is_doc and not is_code:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError) as exc:
            problems.append(
                f"{path.relative_to(REPO)}：**读不出来**（{type(exc).__name__}）"
                f" ⇒ 该文件对检查 ① / ② **完全隐形** ⇒ 不得静默放过"
            )
            continue
        rel = path.relative_to(REPO)
        if is_doc:
            candidates = list(enumerate(text.splitlines(), 1))
        else:
            try:
                candidates = prose_lines(text)
            except ValueError as exc:
                problems.append(
                    f"{rel}：**散文无法解析**（{exc}）"
                    f" ⇒ 该 `.py` 的注释与文档字符串对残留扫描**完全隐形**"
                    f" ⇒ 不得静默放过"
                )
                continue
        for lineno, line in candidates:
            hits = residual_unit_hits(line)
            if not hits:
                continue
            reasons = exemption_reasons(line)
            # ⚠️ **豁免必须写理由 + 一个记号只放行一处声明**（第二十一轮 Low-2 实测；
            #   第二十二轮 Low-1 实测：计数口径必须是**声明处数**而不是单位数）：
            #   原先「整行豁免」⇒ 一行里两个不同套件的未绑定声明被一个记号一起放过；
            #   且「`cm3-exempt:` 后面是空的」照样放行 ⇒ 文档承诺的「必须写理由」是假的。
            if exemption_applies(line):
                exempted.append(f"{rel}:{lineno}")
                continue
            if reasons and not all(reason for reason in reasons):
                problems.append(
                    f"{rel}:{lineno}：豁免**没写理由**（`cm3-exempt:` 后面是空的）"
                    f" ⇒ 不放行（豁免必须写理由）"
                )
            marks = list(MARKER_HTML.finditer(line)) + list(MARKER_HASH.finditer(line))
            if marks:
                # ⚠️ **带标记的行不再整行豁免**（第二十轮 Low-2 实测）：
                #   原先「有标记就跳过」⇒ 行里**另一处**未绑定的条数声明被一起放过。
                # ⇒ 现在只豁免「被该标记**认领**的那一处」；
                #   行里出现**别的已登记单位**的条数声明 ⇒ 报红。
                claimed: dict[str, set[int]] = {}
                for mark in marks:
                    suite = SUITES_BY_SLUG.get(mark.group(1))
                    if suite is None:
                        continue
                    claimed.setdefault(suite.unit, set()).add(int(mark.group(2)))
                unclaimed: list[str] = []
                for unit in REGISTERED_UNITS:
                    if unit in claimed:
                        continue
                    for num, _denom in unit_occurrences(line, unit):
                        unclaimed.append(f"{num} {unit}")
                if unclaimed:
                    problems.append(
                        f"{rel}:{lineno}：行内还有**未被标记认领**的条数声明"
                        f"（{'、'.join(unclaimed)}）"
                        f" ⇒ 请给它加标记（同一行可以有多个标记）"
                    )
                continue
            problems.append(
                f"{rel}:{lineno}：这句声明了条数却**没有绑定标记**"
                f" ⇒ 请加 `<!--cm3-count:<套件 id>=<N>-->`"
                f"（或 `# cm3-count:<套件 id>=<N>`）"
            )
    return problems, exempted


# ── 检查 ③：代码里不许有手写的条数常量 ───────────────────────────────────────
#
# ⚠️ **第三十四轮换机制**（第二十三轮独立核验 ⇒ 连续三轮被绕过后的决定）：
#
#   旧判据是「这个裸整数条数常量**有没有被与现算值比较过**」⇒
#   为了回答这个问题，本守卫做过**静态活性分析**（第二十轮）⇒
#   第二十一轮找出 4 个绕过口、第二十二轮找出 6 个、第二十三轮又找出 **2 个**
#   （诱饵模块别名 / 「形状对语义错」的比较）⇒
#   「证明这个比较会执行」在 Python 里**不可判定** ⇒ **永远补不完**。
#
# ⇒ **换机制**：不再问「有没有被比较过」，而是**根本不许手写**：
#   · 承诺**只存在于文档**（文档说 129 ⇒ 必须等于**现算**的 129）；
#   · 代码里的条数**一律现算**（`len(...)` / `sum(...)` / 用例登记表的条数）；
#   · 于是「这个比较会不会执行」这个问题**从机制上消失**。
#
# ⚠️ **判据只剩两条，且都是纯语法事实**（不需要任何控制流推理）：
#   ① owner 脚本里出现**裸整数条数常量**（整数字面量赋给计数样名字）⇒ 报红；
#   ② owner 脚本里**某个套件的真值属性**不是「由数据推导」的 ⇒ 报红。

#: 计数样名字（**命名形态**）—— 命中即视为「条数常量」。
#:
#: ⚠️ **覆盖域限制（如实登记）**：按**命名形态**识别 ⇒ 名字不含这些词的计数常量
#:   **不在**管辖范围（但每个套件的**真值属性名**是**已登记**的 ⇒ 单独兜住）；
#:   另：只扫**模块级**赋值（函数体内的局部变量不是契约）。
COUNT_NAME_RE = re.compile(r"(COUNT|ASSERTIONS|TOTAL|NUM|ITEMS|CASE)")

#: 「由数据推导」的判定里认可的**现算调用**。
DERIVED_CALLS = frozenset({"len", "sum", "count"})


def _module_level_assignments(tree: ast.Module) -> dict[str, ast.stmt]:
    """模块级赋值：名字 ⇒ 赋值语句（`Assign` / `AnnAssign`）。"""
    out: dict[str, ast.stmt] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    out[target.id] = node
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            out[node.target.id] = node
    return out


def _assigned_value(node: ast.stmt) -> ast.AST | None:
    """取赋值语句的右值。"""
    if isinstance(node, ast.Assign):
        return node.value
    if isinstance(node, ast.AnnAssign):
        return node.value
    return None


def _is_int_literal(node: ast.AST) -> bool:
    """该表达式是不是**一个整数**。

    ⚠️ 用 AST 而不是正则 ⇒ **任何进制写法都算**（`14` / `0x0E` / `1_4` / `0b1110`）
      ⇒ 不再有「十六进制 / 下划线分隔」那个绕过口。
    """
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, int)
        and not isinstance(node.value, bool)
    )


def _contains_derived_call(node: ast.AST) -> bool:
    """表达式里有没有「现算」调用（`len(...)` / `sum(...)` …）。"""
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            func = sub.func
            name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
            if name in DERIVED_CALLS:
                return True
    return False


def _truth_expr_is_derived(
    node: ast.AST,
    assignments: dict[str, ast.stmt],
    seen: frozenset[str] = frozenset(),
) -> bool:
    """真值属性的右值是不是「由数据推导」。

    ✓ 允许：`len(...)` / `sum(...)` 等**现算调用**（含它们的组合式，如 `len(X) + 1`）；
    ✓ 允许：**字面量列表 / 元组 / 集合**（那就是数据本身）；
    ✓ 允许：指向另一个**同样由数据推导**的名字（**传递**解析）；
    ✗ 不允许：**整数**（`14` / `0x0E` / `1_4` 一律不算）；
    ✗ 不允许：指向一个**整数**的名字（`MUTATIONS = OTHER` 且 `OTHER = 14` ⇒ 不算）。
    """
    if _is_int_literal(node):
        return False
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return True
    if _contains_derived_call(node):
        return True
    if isinstance(node, ast.Name):
        if node.id in seen:
            return False  # 循环引用 ⇒ 不认
        target = assignments.get(node.id)
        if target is None:
            return False
        value = _assigned_value(target)
        if value is None:
            return False
        return _truth_expr_is_derived(value, assignments, seen | {node.id})
    return False


def _effective_owner(suite: Suite) -> str:
    """这个套件的真值实际住在哪个文件（本守卫自己的 ⇒ 守卫文件本身）。"""
    if suite.owner is not None:
        return suite.owner
    return str(Path(__file__).resolve().relative_to(REPO))


#: **运行时外部见证**脚本（第二十七轮：E1 逃逸的修法）。
#:
#: ⚠️ **为什么是「另一个文件」**（第二十五轮 M-1 的教训）：
#:   见证必须住在**被见证者之外** ⇒ 套件改不动它的判定逻辑。
LAYOUT_WITNESS_SCRIPT = "Scripts/check-layout-suite-execution.py"

#: 版式套件本体（**工作流里不许直接跑它** ⇒ 见检查 ⓪d）。
LAYOUT_SUITE_SCRIPT = "Scripts/lint-main-window-layout-mutation-suite.py"

#: 被测的**版式守卫本体**（见证报告它的前/后 sha256 ⇒ 见检查 ⓪c）。
LAYOUT_GUARD_SCRIPT = "Scripts/lint-main-window-layout.py"

#: 版式守卫的**另一个输入**（冻结清单）—— 第三十轮 Low-2 的修法。
#:
#: ⚠️ 见证原先只给**守卫脚本本身**算哈希 ⇒ 清单在见证期间被改掉**看不出来**
#:   ⇒ 现在清单也进哈希核对（见检查 ⓪c 的第 ④b 段）。
LAYOUT_GUARD_MANIFEST = "Scripts/frozen-design-candidates.json"

#: 见证报告的**环境变量名**（与见证脚本各写一份 ⇒ 改一处必须改另一处）。
WITNESS_REPORT_ENV = "CM3_WITNESS_REPORT"

#: 见证报告的**文件名**（工作流按它消费报告 ⇒ 守卫按它核对「消费步骤」在不在）。
WITNESS_REPORT_NAME = "cm3-witness-report.txt"

#: 工作流目录（检查 ⓪d 的扫描范围）。
WORKFLOW_DIR = ".github/workflows"

#: 见证脚本的**机器可解析契约行**前缀（与见证脚本各写一份 ⇒ 改一处必须改另一处）。
#:
#: ⚠️ **为什么守卫要自己解析它**（第二十八轮我方自测实测的洞）：
#:   守卫原先**只看见证脚本的退出码** ⇒ 见证脚本被改成空操作（`sys.exit(0)`）时
#:   守卫照样 rc=0 ⇒ **见证能力被静默撤销** ⇒ 第二十六轮的 E1 逃逸**整条重开**
#:   （实测：空操作见证 + E1 链 ⇒ 套件只跑 20 项、守卫 rc=0、CI 路径 rc=0）。
#: ⇒ 现在守卫**不信任退出码**，而是解析见证的**契约行**，
#:   并与**自己独立算出**的期望值**逐字段核对** ⇒ 空操作见证当场报红。
WITNESS_CONTRACT_PREFIX = "CM3-WITNESS"

#: 工作流里「**消费见证报告**」那一步的**逐字**命令（第三十一轮 F-2 的修法）。
#:
#: ⚠️ **为什么必须逐字**（第三十轮独立核验 F-2 的**实测**）：
#:   原先用 **token 子串匹配**（`"test -s" in line and 环境变量名 in line`）
#:   ⇒ 把那一步换成 `echo "（诱饵）test -s $CM3_WITNESS_REPORT …"` 就能骗过
#:   ⇒ 而见证那一步同时被换成**永不执行的诱饵**时 ⇒ 报告从未生成
#:   ⇒ **整个 job 全绿**（实测）⇒ 「两侧都要堵」其实有**第三个口子**。
#: ⇒ 现在与见证调用**对称**：**整行精确匹配** ⇒ 诱饵不算数 ⇒ 消费计数为 0 ⇒ 报红。
#: ⇒ ⚠️ 这一行是**工作流与守卫之间的契约** ⇒ 改它必须**同时**改两边
#:   （自测夹具直接引用本常量 ⇒ 不会漂移）。
WITNESS_CONSUMER_RUN_BODY = (
    f'test -s "${WITNESS_REPORT_ENV}" && grep -q "^{WITNESS_CONTRACT_PREFIX} "'
    f' "${WITNESS_REPORT_ENV}"'
)


def _parse_witness_contract(output: str) -> dict[str, str] | None:
    """解析见证脚本的**契约行**（**必须恰好一行** ⇒ 缺行/多行都判不成立）。

    ⚠️ **为什么解析得这么严**（第二十八轮我方自测实测的洞）：
      守卫原先只看见证脚本的**退出码** ⇒ 见证被改成空操作时守卫照样绿
      ⇒ 见证能力可被**静默撤销** ⇒ 现在契约行缺一行、或多出一行，都判不成立。
    """
    hits = [line for line in output.splitlines()
            if line.strip().startswith(WITNESS_CONTRACT_PREFIX + " ")]
    if len(hits) != 1:
        return None
    fields: dict[str, str] = {}
    for token in hits[0].strip().split()[1:]:
        if "=" not in token:
            return None
        key, _, value = token.partition("=")
        if not key or key in fields:
            return None
        fields[key] = value
    return fields


def check_layout_execution_witness(counts: dict[str, int]) -> list[str]:
    """调用**独立见证脚本**（另一个文件 ⇒ 套件改不动它的判定逻辑）。

    ⚠️ **为什么要有这道检查**（第二十六轮独立核验实测的 E1 逃逸）：
      「登记 ⇔ 执行」的核对原先**由套件自己提供**（基准 = 登记表、调用点在套件里）
      ⇒ 实测跑通一条完整伤害链：
        ① `run_all()` 只跑登记表的**前 20 条**；
        ② 比对基准也换成那 20 条 ⇒ 比对恒等；
      ⇒ **套件 rc=0 且守卫 rc=0** ⇒ 文档承诺的 132 项变成**谎言**（只跑了 20 项）。
      ⇒ 上一版的「检查 ⓪b」（**只读源码 AST 的结构契约**）是**语法代理**
        ⇒ 同一处改动**照样通过** ⇒ 拦不住（实测）。
    ⇒ 现在由 `Scripts/check-layout-suite-execution.py`（**另一个文件**）
      **亲自执行**套件、用**见证方自己装的观察器**记录
      「哪些已登记用例的 runner 真的被调用了」与
      「**被测守卫真的被执行**了几次（按脚本内容 sha256 逐位校验 ⇒ 诱饵不算数）」
      ⇒ 然后**自己算差值**（登记 − 实际调用）⇒ **不依赖套件的任何自报数字**。
    """
    expected_total = counts.get("layout-mutation-items")
    expected_self = counts.get("layout-self-count")
    if expected_total is None or expected_self is None:
        return ["条数真值读不出来 ⇒ 无法核对见证报告 ⇒ "
                "「登记 ⇔ 执行」无人见证"]
    # ⚠️ **期望值由守卫自己算**（导入套件数登记数与自检数）⇒
    #   与见证报的「运行时执行数」**不同性质** ⇒ 两边对账才有意义。
    expected_non_selftest = expected_total - expected_self
    problems: list[str] = []
    path = REPO / LAYOUT_WITNESS_SCRIPT
    if not path.exists():
        return [f"{LAYOUT_WITNESS_SCRIPT} 不存在 ⇒ 运行时见证缺失 ⇒ "
                f"「登记 ⇔ 执行」无人见证"]
    env = dict(os.environ)
    env["CM3_ROOT"] = str(REPO)
    env["PYTHONIOENCODING"] = "utf-8"
    # ⚠️ **见证报告落盘**（第三十轮 Critical-1 的修法）：
    #   让见证把报告写进**临时文件** ⇒ 守卫自己核对「报告真的写了、内容对得上」
    #   ⇒ CI 里那条「消费报告」的步骤才有意义（报告写不出来 ⇒ 文件不存在 ⇒ CI 红）。
    report_dir = Path(tempfile.mkdtemp(prefix="cm3-witness-report-"))
    report_path = report_dir / WITNESS_REPORT_NAME
    env[WITNESS_REPORT_ENV] = str(report_path)
    try:
        proc = subprocess.run([sys.executable, str(path)], cwd=str(REPO), env=env,
                              capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        shutil.rmtree(report_dir, ignore_errors=True)
        return [f"{LAYOUT_WITNESS_SCRIPT}：运行时见证超时（900 s）⇒ 见证不成立"]
    out = ((proc.stdout or "") + (proc.stderr or "")).strip()
    if proc.returncode != 0:
        problems.append(f"{LAYOUT_WITNESS_SCRIPT}：运行时见证不通过"
                        f"（rc={proc.returncode}）\n{out[-3000:]}")
    # ── ② 契约行必须在场（**空操作见证没有契约行 ⇒ 当场报红**）────────────
    fields = _parse_witness_contract(out)
    if fields is None:
        problems.append(
            f"{LAYOUT_WITNESS_SCRIPT}：**见证报告缺失**"
            f"（找不到恰好一行 `{WITNESS_CONTRACT_PREFIX} ...`）"
            f" ⇒ 见证脚本可能被改成空操作 ⇒ **见证能力被静默撤销**"
            f" ⇒ 第二十六轮的 E1 逃逸会整条重开")
        return problems
    # ── ③ 逐字段核对（守卫的期望值是自己算的 ⇒ 不采信见证自报的数）────────
    expected_fields = {
        "total": expected_total,
        "non_selftest": expected_non_selftest,
        "executed": expected_non_selftest,
        "suite_rc": 0,
    }
    for key, want in expected_fields.items():
        got = fields.get(key)
        if got != str(want):
            problems.append(
                f"{LAYOUT_WITNESS_SCRIPT}：**见证报告与守卫独立算出的期望不一致**"
                f"（{key}：见证报 {got!r}，守卫独立算出 {want}）")
    if fields.get("status") != "OK":
        problems.append(f"{LAYOUT_WITNESS_SCRIPT}：见证自报 status="
                        f"{fields.get('status')!r}（应为 'OK'）")
    # ── ④ 仓库守卫的**前/后 sha256**（第二十八轮核验 High-2 的修法）────────
    #   见证在**导入套件之前**算「前」、跑完之后算「后」
    #   ⇒ 套件若在运行期间**改掉仓库里那份守卫** ⇒ 两者不同 ⇒ 报红
    #   （实测：套件可把被测对象换成「幽灵」并永久弱化仓库里那份）。
    guard_path = REPO / LAYOUT_GUARD_SCRIPT
    try:
        own_sha = hashlib.sha256(guard_path.read_bytes()).hexdigest()
    except OSError as exc:
        own_sha = f"<读不出来：{exc!r}>"
    before = fields.get("guard_sha_before")
    after = fields.get("guard_sha_after")
    if before != after:
        problems.append(
            f"{LAYOUT_WITNESS_SCRIPT}：**被测守卫在见证期间被改动**"
            f"（前 sha256={before!r}，后 sha256={after!r}）"
            f" ⇒ 套件在运行期间改了仓库里的 `{LAYOUT_GUARD_SCRIPT}`"
            f" ⇒ 被测对象可被替换 ⇒ 「被测守卫真的被执行」这句不成立")
    if before != own_sha or after != own_sha:
        problems.append(
            f"{LAYOUT_WITNESS_SCRIPT}：见证报告的守卫哈希与守卫**自己算的**不一致"
            f"（见证报 前={before!r} 后={after!r}，守卫自己算 {own_sha!r}）")
    # ── ④b 冻结清单的**前/后 sha256**（第三十轮 Low-2 的修法）────────────
    #   清单也是版式守卫的**输入** ⇒ 它在见证期间被改掉 ⇒ 同样必须报红。
    manifest_path = REPO / LAYOUT_GUARD_MANIFEST
    try:
        own_manifest_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    except OSError as exc:
        own_manifest_sha = f"<读不出来：{exc!r}>"
    m_before = fields.get("manifest_sha_before")
    m_after = fields.get("manifest_sha_after")
    if m_before != m_after:
        problems.append(
            f"{LAYOUT_WITNESS_SCRIPT}：**冻结清单在见证期间被改动**"
            f"（前 sha256={m_before!r}，后 sha256={m_after!r}）"
            f" ⇒ 套件在运行期间改了 `{LAYOUT_GUARD_MANIFEST}`"
            f" ⇒ 被测对象的输入可被替换 ⇒ 「被测守卫真的被执行」这句不成立")
    if m_before != own_manifest_sha or m_after != own_manifest_sha:
        problems.append(
            f"{LAYOUT_WITNESS_SCRIPT}：见证报告的清单哈希与守卫**自己算的**不一致"
            f"（见证报 前={m_before!r} 后={m_after!r}，守卫自己算 {own_manifest_sha!r}）")
    # ── ⑤ 见证报告**真的落盘**了（第三十轮 Critical-1 的修法）──────────────
    #   报告是 CI 里「见证真的跑过」的**唯一物证** ⇒ 它写不出来 ⇒ 必须报红。
    try:
        report_text = report_path.read_text(encoding="utf-8")
    except OSError as exc:
        problems.append(
            f"{LAYOUT_WITNESS_SCRIPT}：**见证报告没落盘**"
            f"（{report_path}：{exc!r}）⇒ 工作流里那条「消费报告」的步骤必然红"
            f" ⇒ 见证报告机制本身已失效")
    else:
        if (WITNESS_CONTRACT_PREFIX + " ") not in report_text:
            problems.append(
                f"{LAYOUT_WITNESS_SCRIPT}：见证报告里没有契约行"
                f"（{report_path}）⇒ 报告不是见证写的 ⇒ 消费它的步骤没有意义")
    shutil.rmtree(report_dir, ignore_errors=True)
    return problems


def check_single_execution_path(workflow_dir: Path | None = None) -> list[str]:
    """（检查 ⓪d）工作流里**不许直接跑**版式套件 ⇒ 工作流内容里**只有经见证跑**那条路。

    ⚠️ **不要写「全仓库只有一条执行路径」**（第二十八轮核验实测）：
      本检查核对的是**工作流内容**（静态性质），**不是可达性分析** ⇒ 绕过口见支持矩阵
      G17 的残余登记（`python3 -c` + 字符串拼接 / shell 续行 / 复合 action / shell 变量）。

    ⚠️ **为什么参数可传**（第三十轮）：⓪d′ 的两条**正向要求**（见证调用恰好一条、
      报告消费恰好一条）必须能被**自测**覆盖 ⇒ 工作流目录可注入 ⇒ 自测在临时目录里
      造出各种工作流 ⇒ 不靠真实仓库文件。

    ⚠️ **为什么要有这道检查**（第二十七轮独立核验实测的逃逸 A）：
      套件**能察觉**自己正被见证（进程形态 / 模块表 / 观察器痕迹都可能露馅）
      ⇒ 它若据此**分叉执行**（被见证时跑满、独立跑时只跑一部分）：
        · 见证方看到的是「跑满」那一份 ⇒ 见证报绿；
        · CI 直接跑套件看到的是「跑一半」那一份 ⇒ 套件 rc=0；
      ⇒ **两处都绿** ⇒ 文档承诺的 132 项变成**谎言**（实测 rc=0 / rc=0）。
      ⇒ 唯一的堵法是**不给它第二条路**：工作流里**只能经见证跑**
      ⇒ ⚠️ **准确表述**：本检查只保证**工作流内容**长这样（静态），
        **不是**可达性分析 ⇒ 不要把它读成「全仓库只有一条执行路径」。
    """
    problems: list[str] = []
    root = workflow_dir if workflow_dir is not None else (REPO / WORKFLOW_DIR)
    if not root.is_dir():
        return [f"{WORKFLOW_DIR}/ 不存在 ⇒ 无法核对「单一执行路径」"]
    # ⚠️ **正向要求**（第二十八轮独立核验实测的逃逸 A ⇒ Critical-1）：
    #   原先 ⓪d **只做字面量扫描** ⇒ 把见证步骤换成**包装脚本**即可绕过
    #   ⇒ 「全仓库只有一条执行路径」是**假的**（实测：CI 实际只跑 20/132 项）。
    # ⇒ 现在要求工作流里**必须**存在**恰好**一条「直接调用见证脚本」的步骤：
    #   `run: python3 Scripts/check-layout-suite-execution.py`
    #   ⇒ 这一步是**工作流内容**的性质（静态）⇒ 用**静态契约**核对是对的形态
    #   （⚠️ 与已删除的检查 ⓪b 不同：⓪b 用语法代理去代理**运行期**性质）。
    witness_calls = 0
    consumer_calls = 0
    for path in sorted(root.glob("*.yml")) + sorted(root.glob("*.yaml")):
        try:
            witness_text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        for line in witness_text.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if stripped == f"run: python3 {LAYOUT_WITNESS_SCRIPT}":
                witness_calls += 1
            # ⚠️ **消费报告**的那一步（第三十轮 Critical-1 的修法）：
            #   工作流里必须有**恰好一条** `test -s` 那个报告文件的步骤
            #   ⇒ 见证步骤被换成**永不执行的诱饵**时报告不存在 ⇒ 这一步必须红。
            # ⚠️ **整行精确匹配**（第三十一轮 F-2 的修法）：
            #   原先是 **token 子串匹配** ⇒ `echo "（诱饵）test -s $CM3_WITNESS_REPORT …"`
            #   也能算数 ⇒ 静态检查看不出 ⇒ 报告从未生成时**整个 job 仍全绿**。
            #   ⇒ 现在与见证调用**对称**：整行逐字相同才算。
            if stripped == f"run: {WITNESS_CONSUMER_RUN_BODY}":
                consumer_calls += 1
    if witness_calls != 1:
        problems.append(
            f"{WORKFLOW_DIR}/：工作流里「直接调用见证脚本」的那一步必须**恰好一条**"
            f"（现在是 {witness_calls} 条；必须是 `run: python3 {LAYOUT_WITNESS_SCRIPT}`）"
            f" ⇒ 版式套件**必须经见证跑**"
            f" ⇒ 否则 CI 可以把见证换成包装脚本 ⇒ 套件就能「察觉被见证 ⇒ 分叉执行」"
            f" ⇒ 文档承诺的 132 项变成谎言（第二十八轮核验实测的逃逸 A）")
    if consumer_calls != 1:
        problems.append(
            f"{WORKFLOW_DIR}/：工作流里「消费见证报告」的那一步必须**恰好一条**"
            f"（现在是 {consumer_calls} 条；必须**逐字**是 `run: {WITNESS_CONSUMER_RUN_BODY}`）"
            f" ⇒ 见证成功后要把报告写到那个文件、由这一步核对它存在"
            f" ⇒ 否则见证步骤被换成**永不执行的诱饵**时没人发现"
            f" ⇒ 「见证真的跑过」只是工作流里的一行文字"
            f"（第二十九轮核验实测的 Critical-1）"
            f" ⚠️ **不接受「含这两个 token 的任意一行」**"
            f"（第三十轮核验 F-2 实测：诱饵 `echo` 能骗过子串匹配 ⇒ 整个 job 全绿）")
    for path in sorted(root.glob("*.yml")) + sorted(root.glob("*.yaml")):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            problems.append(f"{path.relative_to(REPO)}：读不出来 ⇒ {exc!r}")
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if LAYOUT_SUITE_SCRIPT in line:
                problems.append(
                    f"{path.relative_to(REPO)}:{lineno}：工作流**直接跑**了"
                    f" `{LAYOUT_SUITE_SCRIPT}` ⇒ 必须改为经 "
                    f"`{LAYOUT_WITNESS_SCRIPT}`（见证）跑"
                    f" ⇒ 否则套件可以「察觉被见证 ⇒ 分叉执行」"
                    f"（第二十七轮核验实测的逃逸 A）")
    return problems


def check_source_hardcoding() -> list[str]:
    """**代码里不许有手写的条数常量** ⇒ 承诺只写在文档里，真值一律现算。

    ⚠️ **为什么只扫 owner 脚本 + 本守卫自己**：
      条数契约的**真值**就住在这些文件里 ⇒ 它们的手写副本就是「可腐烂的真值」。
      其它脚本里的数字**不是条数契约**（例如某个守卫的夹具字符串）⇒ 不在管辖范围。

    ⚠️ **三条判据**（都是**纯语法事实**，不需要任何控制流推理）：
      ① owner 脚本里「带单位词」的**手写**条数 ⇒ 报红；
      ② **裸整数**条数常量（任何进制写法）⇒ 报红；
      ③ 某个套件的**真值属性**不是「由数据推导」的 ⇒ 报红。
    """
    problems: list[str] = []
    owners = sorted({s.owner for s in SUITES if s.owner is not None})
    self_rel = str(Path(__file__).resolve().relative_to(REPO))
    truth_attrs = {s.attr for s in SUITES}

    for owner_rel in [*owners, self_rel]:
        path = REPO / owner_rel
        if not path.exists():
            problems.append(f"{owner_rel}：真值来源脚本不存在 ⇒ 无法校验")
            continue
        text = path.read_text(encoding="utf-8")
        # ① 「带单位词」的手写条数 —— **只查 owner 脚本**
        #    （本守卫自己的**夹具字符串**里就写着那些待匹配的原文 ⇒ 那是搜索键，不是声明）
        if owner_rel in owners:
            for lineno, line in code_only_lines(text):
                if not residual_unit_hits(line):
                    continue
                problems.append(
                    f"{owner_rel}:{lineno}：真值来源脚本里**手写**了条数 ⇒ 必须由清单长度算"
                    f"（如 `len(MUTATIONS)` / `SELF_TEST_COUNT`）"
                )
        # ② ③ AST：裸整数条数常量 + 真值属性是否「由数据推导」
        try:
            tree = ast.parse(text, filename=str(path))
        except SyntaxError:
            problems.append(f"{owner_rel}：**语法错误** ⇒ 无法校验条数来源")
            continue
        assignments = _module_level_assignments(tree)
        for name, stmt in assignments.items():
            value = _assigned_value(stmt)
            if value is None:
                continue
            if not _is_int_literal(value):
                continue
            if not (COUNT_NAME_RE.search(name) or name in truth_attrs):
                continue
            lineno = getattr(stmt, "lineno", 0)
            problems.append(
                f"{owner_rel}:{lineno}：裸整数条数常量「{name} = "
                f"{ast.unparse(value)}」⇒ 代码里**不许**有手写条数常量"
                f" ⇒ 承诺只写在**文档**里，真值一律现算（如 `len(...)` / `sum(...)`）"
            )
        for suite in SUITES:
            if _effective_owner(suite) != owner_rel:
                continue
            stmt = assignments.get(suite.attr)
            if stmt is None:
                continue  # 真值属性不存在 ⇒ 由 `suite_count` 报（AttributeError）
            value = _assigned_value(stmt)
            if value is None:
                continue
            if not _truth_expr_is_derived(value, assignments):
                problems.append(
                    f"{owner_rel}：套件「{suite.title}」的真值属性 `{suite.attr}` "
                    f"**不是由数据推导**（{ast.unparse(value)}）⇒ 它是个**手写**真值"
                    f" ⇒ 请改成由清单长度算（如 `len(...)` / `sum(...)`）"
                )
    return problems


# ── 自测 ────────────────────────────────────────────────────────────────────

#: 自测用的常量（⚠️ **运行期拼接** ⇒ 源码里不出现「数字 + 单位」的静态形态
#:   ⇒ 本文件也能被自己扫描 —— 第十八轮 M-4/L-2 的修复）。
SELF_TEST_N = 14
SELF_TEST_UNIT = "条" + "变异"

#: 自测断言清单（**模块级** ⇒ 条数由 `len()` 算 ⇒ **不手写**）。
#:
#: ⚠️ **为什么清单化**（第十九轮 M-3 实测）：
#:   原先 `COUNT_CONTRACTS_SELF_TEST_COUNT = 14` 是**裸整数常量**
#:   ⇒ 它与实际断言数分家时，只有「运行期自校验」能发现 ——
#:   而那个自校验**用的就是同一个常量** ⇒ 两者一起腐烂 ⇒ 恒绿。
#: ⇒ 现在条数**由清单长度算** ⇒ **不可能分家**。




def _self_test_witness_call_count() -> bool:
    """⓪d′：**见证调用必须恰好一条**（零条 / 两条 ⇒ 判红；一条 ⇒ 判绿）。"""
    with tempfile.TemporaryDirectory(prefix="cm3-selftest-wf-") as tmp:
        d = Path(tmp)

        def write(body: str) -> None:
            (d / "w.yml").write_text(body, encoding="utf-8")

        # ⚠️ **极性**：`check_single_execution_path` 返回的是**问题清单**
        #   ⇒ 空清单 = 判绿；非空 = 判红。
        # ⚠️ **形态必须与真实工作流一致**：`run:` 独占一行（⓪d′ 认的是**整行**）。
        write("jobs:\n  a:\n    steps:\n      - name: x\n        run: echo hi\n")
        if not check_single_execution_path(d):
            return False
        write("jobs:\n  a:\n    steps:\n"
              "      - name: x\n"
              "        run: python3 Scripts/check-layout-suite-execution.py\n"
              "      - name: y\n"
              "        run: python3 Scripts/check-layout-suite-execution.py\n")
        if not check_single_execution_path(d):
            return False
        write("jobs:\n  a:\n    steps:\n"
              "      - name: x\n"
              "        run: python3 Scripts/check-layout-suite-execution.py\n"
              "      - name: y\n"
              f"        run: {WITNESS_CONSUMER_RUN_BODY}\n")
        return not check_single_execution_path(d)


def _self_test_report_consumer_count() -> bool:
    """⓪d′：**报告消费必须恰好一条**（零条 ⇒ 判红；一条 ⇒ 判绿）。"""
    with tempfile.TemporaryDirectory(prefix="cm3-selftest-wf-") as tmp:
        d = Path(tmp)

        def write(body: str) -> None:
            (d / "w.yml").write_text(body, encoding="utf-8")

        write("jobs:\n  a:\n    steps:\n"
              "      - name: x\n"
              "        run: python3 Scripts/check-layout-suite-execution.py\n")
        problems = check_single_execution_path(d)
        if not any("消费见证报告" in item for item in problems):
            return False
        write("jobs:\n  a:\n    steps:\n"
              "      - name: x\n"
              "        run: python3 Scripts/check-layout-suite-execution.py\n"
              "      - name: y\n"
              f"        run: {WITNESS_CONSUMER_RUN_BODY}\n"
              "      - name: z\n"
              f"        run: {WITNESS_CONSUMER_RUN_BODY}\n")
        if not any("消费见证报告" in item for item in check_single_execution_path(d)):
            return False
        write("jobs:\n  a:\n    steps:\n"
              "      - name: x\n"
              "        run: python3 Scripts/check-layout-suite-execution.py\n"
              "      - name: y\n"
              f"        run: {WITNESS_CONSUMER_RUN_BODY}\n")
        return not check_single_execution_path(d)


def _self_test_report_consumer_decoy() -> bool:
    """⓪d′：**含 token 的诱饵不算**消费步骤（第三十一轮 F-2 的修法）。

    ⚠️ **为什么要有这条**（第三十轮独立核验 F-2 的**实测**）：
      原先消费检测是 **token 子串匹配** ⇒ 把那一步换成
      `echo "（诱饵）test -s $CM3_WITNESS_REPORT …"` ⇒ 计数仍是 1/1
      ⇒ 静态检查**完全看不出** ⇒ 而见证步骤同时是诱饵时报告从未生成
      ⇒ **整个 job 全绿** ⇒ ⇒ 现在改**整行精确匹配** ⇒ 诱饵必须被判红。
    """
    with tempfile.TemporaryDirectory(prefix="cm3-selftest-wf-") as tmp:
        d = Path(tmp)

        def write(body: str) -> None:
            (d / "w.yml").write_text(body, encoding="utf-8")

        write("jobs:\n  a:\n    steps:\n"
              "      - name: x\n"
              "        run: python3 Scripts/check-layout-suite-execution.py\n"
              "      - name: y\n"
              "        run: echo \"（诱饵）test -s $CM3_WITNESS_REPORT\"\n")
        problems = check_single_execution_path(d)
        if not any("消费见证报告" in item for item in problems):
            return False
        # ⚠️ **反向也要验**：把真正的那一步加回去 ⇒ 消费计数回到 1 ⇒ 不再报红。
        write("jobs:\n  a:\n    steps:\n"
              "      - name: x\n"
              "        run: python3 Scripts/check-layout-suite-execution.py\n"
              "      - name: y\n"
              f"        run: {WITNESS_CONSUMER_RUN_BODY}\n")
        return not check_single_execution_path(d)


SELF_TEST_SPECS: tuple[tuple[str, Callable[[], bool]], ...] = (
    (
        "⓪c 见证契约行·正常解析",
        lambda: _parse_witness_contract(
            "CM3-WITNESS total=132 non_selftest=125 executed=125 suite_rc=0 status=OK"
        ) == {"total": "132", "non_selftest": "125", "executed": "125",
              "suite_rc": "0", "status": "OK"},
    ),
    (
        "⓪c 见证契约行·**缺行**判不成立",
        lambda: _parse_witness_contract("什么也没打印") is None,
    ),
    (
        "⓪c 见证契约行·**两行**判不成立",
        lambda: _parse_witness_contract(
            "CM3-WITNESS total=132 non_selftest=125 executed=125 suite_rc=0 status=OK\n"
            "CM3-WITNESS total=1 non_selftest=1 executed=1 suite_rc=0 status=OK"
        ) is None,
    ),
    (
        "① 行内数字解析·分数写法",
        lambda: unit_occurrences(
            f"✅ {SELF_TEST_N}/{SELF_TEST_N} {SELF_TEST_UNIT}全部符合预期", SELF_TEST_UNIT
        ) == [(14, 14)],
    ),
    (
        "①b 行内数字解析·整数写法",
        lambda: unit_occurrences(
            f"架构守卫变异套件：**{SELF_TEST_N} {SELF_TEST_UNIT}**", SELF_TEST_UNIT
        ) == [(14, None)],
    ),
    (
        "①c 行内数字解析·后置单位",
        lambda: unit_occurrences(
            "**10 " + "条故障注入" + " + 1 " + "条独立性断言" + "**", "条独立性断言"
        ) == [(1, None)],
    ),
    (
        "② 分数写法的声明应被判为符合",
        lambda: line_declares(
            f"✅ {SELF_TEST_N}/{SELF_TEST_N} {SELF_TEST_UNIT}全部符合预期", 14, SELF_TEST_UNIT
        )[0],
    ),
    (
        "②b 分子不等于真值时应判为不符合",
        lambda: not line_declares(
            f"✅ 13/14 {SELF_TEST_UNIT}全部符合预期", 14, SELF_TEST_UNIT
        )[0],
    ),
    (
        "②c 带个用例单位的声明应判为符合",
        lambda: line_declares("（3 " + "个用例" + "全部按预期）", 3, "个用例")[0],
    ),
    (
        "②d 同行多个同单位数字且**不一致** ⇒ 判红",
        lambda: not line_declares(
            "✅ 自测通过（13 项：1 项应绿 + 11 项应红）", 11, "项"
        )[0],
    ),
    (
        "②e 行内该单位**只有一处**且等于真值 ⇒ 判绿",
        lambda: line_declares(
            "✅ 自测通过（11 项：1 应绿 + 10 应红）", 11, "项"
        )[0],
    ),
    (
        "②f **后置**无关同单位数字 ⇒ 判红（第十八轮 M-1 的绕过口）",
        lambda: not line_declares(
            f"✅ 13/13 {SELF_TEST_UNIT}全部符合预期（另有 14 {SELF_TEST_UNIT}属另一套件）",
            14,
            SELF_TEST_UNIT,
        )[0],
    ),
    (
        "②g **前置**无关同单位数字 ⇒ 判红（第十九轮 M-1 的绕过口）",
        lambda: not line_declares(
            f"（另 14 {SELF_TEST_UNIT}属另一套件）✅ 14/14 {SELF_TEST_UNIT}全部符合预期",
            14,
            SELF_TEST_UNIT,
        )[0],
    ),
    (
        "②h 行内同一单位出现**多次但值相同** ⇒ 判绿（允许重复陈述）",
        lambda: line_declares(
            f"✅ {SELF_TEST_N} {SELF_TEST_UNIT}（共 {SELF_TEST_N} {SELF_TEST_UNIT}）",
            14,
            SELF_TEST_UNIT,
        )[0],
    ),
    (
        "③ HTML 标记解析",
        lambda: [
            m.group(1) for m in MARKER_HTML.finditer(
                f"x <!--cm3-count:arch-mutations={SELF_TEST_N}--> y"
            )
        ] == ["arch-mutations"],
    ),
    (
        "③b `#` 注释标记解析",
        lambda: [
            m.group(1) for m in MARKER_HASH.finditer(
                "- name: x  # cm3-count:scan-gate-mutations=" + "3"
            )
        ] == ["scan-gate-mutations"],
    ),
    (
        "③c URL 里的 `#` 被误当成标记",
        lambda: not list(MARKER_HASH.finditer("url=http://x/#cm3-count:foo=1")),
    ),
    (
        "④ 摘标记后不再干扰行内判断",
        lambda: strip_markers(
            f"x <!--cm3-count:a={SELF_TEST_N}--> y"
        ).strip() == "x   y",
    ),
    (
        "⑤ 源码行的注释/文档字符串剥离",
        lambda: [
            line for _, line in code_only_lines(
                '# 注释里说 3 条变异\nprint("3 个用例")\n"""doc 里的 9 条变异"""\n'
            ) if "条变异" in line or "个用例" in line
        ] == ['print("3 个用例")'],
    ),
    (
        "⑥ 散文行提取：.py 的注释与文档串收进来、代码行不收（第十九轮 L-1）",
        lambda: [i for i, _ in prose_lines('# c\nx = 1\n"""d"""\n')] == [1, 3],
    ),
    (
        "⑧ 版式套件的四个子项单位**互不相同**（否则同一行必歧义）",
        lambda: len({
            s.unit for s in SUITES
            if s.slug.startswith("layout-") and s.slug.endswith("-count")
        }) == 4,
    ),
    (
        "⑨ **未知参数**必须被拒绝（退出码 2 ⇒ 不静默跑默认模式）",
        lambda: _main_rejects_unknown_arg(),
    ),
    (
        "⑬ **多行文档串的续行**也要算散文（第二十轮 Low-1）",
        lambda: [i for i, _ in prose_lines('"""line1\nline2\n"""\n')] == [1, 2, 3],
    ),
    (
        "⑰ **汉字数字**能解析（第二十一轮 Low-1）",
        lambda: _parse_int_token("十三") == 13,
    ),
    (
        "⑱ **带圈数字**能解析（第二十一轮 Low-1）",
        lambda: _parse_int_token("⑬") == 13,
    ),
    (
        "⑲ **全角数字**能解析（第二十一轮 Low-1）",
        lambda: _parse_int_token("１３") == 13,
    ),
    (
        "⑳ 汉字的「一」是**不定量词** ⇒ 不算声明（第二十一轮 Low-1）",
        lambda: unit_occurrences("随手补一句：一条变异。", "条变异") == [],
    ),
    (
        "㉑ 「第 N 个」是**序数** ⇒ 不算声明（第二十一轮 Low-1）",
        lambda: unit_occurrences("H1 的第二个用例", "个用例") == [],
    ),
    (
        "㉒ 单位词**内部**有空白也算（第二十一轮 Low-1）",
        lambda: unit_occurrences("架构守卫变异套件：**N 条 变异**".replace("N", "13"), "条变异")
        == [(13, None)],
    ),
    (
        "㉓ 豁免**没写理由** ⇒ 不放行（第二十一轮 Low-2）",
        lambda: exemption_reasons("随手补一句：13 条变异。 <!--cm3-exempt:-->") == [""],
    ),
    (
        "㉔ 豁免**一个记号只放行一处声明**（第二十一轮 Low-2）",
        lambda: (
            len(exemption_reasons("13 条变异；3 个用例。 <!--cm3-exempt:举例")) == 1
            and len(exemption_reasons(
                "13 条变异；3 个用例。 <!--cm3-exempt:举例 <!--cm3-exempt:举例"
            )) == 2
        ),
    ),
    (
        "㊿ 真值属性由 `len(...)` 推导 ⇒ 算「由数据推导」（第三十四轮换机制）",
        lambda: _truth_expr_is_derived(
            ast.parse("MUTATIONS = len(_LIST)").body[0].value, {}
        ),
    ),
    (
        "㊿b 真值属性是**整数** ⇒ 不算「由数据推导」（那就是手写真值）",
        lambda: not _truth_expr_is_derived(
            ast.parse("MUTATIONS = 14").body[0].value, {}
        ),
    ),
    (
        "㊿c 真值属性是**字面量列表** ⇒ 算「由数据推导」（列表本身就是数据）",
        lambda: _truth_expr_is_derived(
            ast.parse("MUTATIONS = [1, 2]").body[0].value, {}
        ),
    ),
    (
        "㊿d 真值属性指向**另一个整数** ⇒ 不算「由数据推导」（传递解析）",
        lambda: not _truth_expr_is_derived(
            ast.parse("MUTATIONS = OTHER").body[0].value,
            _module_level_assignments(ast.parse("OTHER = 14")),
        ),
    ),
    (
        "㊿e **十六进制**裸整数常量**也**被识别（旧正则抓不到 ⇒ 第三十四轮补上）",
        lambda: _is_int_literal(ast.parse("X = 0x0E").body[0].value),
    ),
    (
        "㊿f **下划线分隔**的裸整数常量**也**被识别",
        lambda: _is_int_literal(ast.parse("X = 1_4").body[0].value),
    ),
    (
        "㊿g 带**类型注解**的裸整数常量**也**被识别（第二十二轮 M-G 的能力保留）",
        lambda: _is_int_literal(ast.parse("X: int = 14").body[0].value),
    ),
    (
        "㊿h 计数样名字（COUNT/TOTAL/NUM/ITEMS/ASSERTIONS/CASE）**命中**",
        lambda: all(
            COUNT_NAME_RE.search(n)
            for n in ("MUTATION_COUNT", "TOTAL_ITEMS", "NUM_CASES",
                      "ASSERTIONS", "SELF_COUNT")
        ),
    ),
    (
        "㉞ 豁免按**声明处数**计数（同单位两处声明要两个记号）（第二十二轮 Low-1）",
        lambda: (
            residual_declaration_count("13 条变异；14 条变异") == 2
            and residual_declaration_count("13 条变异；3 个用例") == 2
            and residual_declaration_count("随手一句") == 0
        ),
    ),
    (
        "㉟ 一个豁免记号**放行不了一行两处同单位声明**（第二十二轮 Low-1）",
        lambda: (
            not exemption_applies("13 条变异；14 条变异。 <!--cm3-exempt:举例")
            and exemption_applies("13 条变异；14 条变异。"
                                  " <!--cm3-exempt:举例 <!--cm3-exempt:举例")
            and not exemption_applies("13 条变异。 <!--cm3-exempt:-->")
        ),
    ),
    (
        "㉙ 半角括号的「自测通过(N 项」也算**声明**（第二十一轮 Low-1）",
        lambda: residual_unit_hits("自测通过(13 项：1 项应绿)") == ["项"],
    ),
    (
        "⓪d′ 见证调用必须**恰好一条**（零条 / 两条 ⇒ 判红；一条 ⇒ 判绿）"
        "（第三十轮 Low-1 的修法）",
        _self_test_witness_call_count,
    ),
    (
        "⓪d′ 见证报告的消费必须**恰好一条**（零条 / 两条 ⇒ 判红；一条 ⇒ 判绿）"
        "（第三十轮 Critical-1 的修法）",
        _self_test_report_consumer_count,
    ),
    (
        "⓪d′ **含 token 的诱饵不算**消费步骤（判红）"
        "（第三十一轮 F-2 的修法：消费检测改整行精确匹配）",
        _self_test_report_consumer_decoy,
    ),
)


def _main_rejects_unknown_arg() -> bool:
    """未知参数必须让 `main()` 返回 2（第二十轮 Low-4）。

    ⚠️ 原先只判断「argv 里有没有某个已知 flag」⇒ **打错的 flag 被静默忽略**
      ⇒ CI 里 `check-count-contracts.py --self-tst` 会**静默跑成默认模式**并通过。
    """
    original = sys.argv
    sys.argv = ["check-count-contracts.py", "--self-tst"]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            rc = main()
    finally:
        sys.argv = original
    return rc == 2


#: 本守卫自测的断言条数（**由清单长度算** ⇒ 不可能与实际分家）。
#:
#: ⚠️ 原先是**裸整数**（`= 14`）⇒ 它与实际断言数分家时，
#:   只有「运行期自校验」能发现 —— 而那个自校验用的就是**同一个常量**
#:   ⇒ 两者一起腐烂 ⇒ 恒绿（第十九轮 M-3 实测的形态）。
COUNT_CONTRACTS_SELF_TEST_COUNT = len(SELF_TEST_SPECS)


# ── 主流程 ──────────────────────────────────────────────────────────────────

#: 本守卫接受的命令行参数（**其它一律拒绝** ⇒ 退出码 2）。
#:
#: ⚠️ **为什么要拒绝未知参数**（第二十轮 Low-4 实测）：
#:   原先只判断「argv 里有没有某个已知 flag」⇒ **打错的 flag 被静默忽略**
#:   ⇒ CI 里 `check-count-contracts.py --self-tst` 会**静默跑成默认模式**并通过。
#:
#: ⚠️ **为什么现在是空的**（第二十八轮独立核验 High-3 的修法）：
#:   自测与变异套件**各住一个独立文件**（`check-count-contracts-self-test.py` /
#:   `check-count-contracts-mutation-runner.py`）⇒ 三种入口不再同文件
#:   ⇒ 把这个文件替换成 `sys.exit(0)` **不会**让三个 CI 步骤一起变空操作。
#:   ⇒ 因此本守卫**只接受默认模式**；旧的 `--self-test` / `--mutation-suite`
#:   **一律拒绝并指向新脚本** ⇒ 不留第二条路。
ALLOWED_MODES: tuple[str, ...] = ()
MODE_HINTS = (
    "   ⇒ 自测请用：python3 Scripts/check-count-contracts-self-test.py",
    "   ⇒ 变异套件请用：python3 Scripts/check-count-contracts-mutation-runner.py",
)


def main() -> int:
    args = sys.argv[1:]
    unknown = [a for a in args if a not in ALLOWED_MODES]
    if unknown:
        print(f"❌ 未知参数：{' '.join(unknown)}")
        print("   只接受：（无参数 ⇒ 默认模式）")
        for hint in MODE_HINTS:
            print(hint)
        print("   ⇒ 静默跑默认模式会让 CI 里的 flag 打错**无声通过**")
        return 2
    if len(args) > 1:
        print(f"❌ 一次只能给一个模式（收到 {' '.join(args)}）")
        return 2

    print("▶ 读取各套件的条数真值（**来自 owner 脚本** ⇒ 不手写）")
    counts: dict[str, int] = {}
    for suite in SUITES:
        try:
            counts[suite.slug] = suite_count(suite)
        except (Exception, SystemExit) as exc:  # noqa: BLE001 —— 环境不满足 ⇒ 退出码 2
            # ⚠️ **必须连 `SystemExit` 一起抓**（第二十轮 Low-3 实测）：
            #   owner 脚本在 import 期 `sys.exit(0)` ⇒ 旧写法只抓 `Exception`
            #   ⇒ 守卫会**只检查了部分套件却 rc=0 假绿**。
            print(f"❌ 环境不满足：读不到「{suite.title}」的真值 ⇒ {exc!r}")
            return 2
        print(f"   · {suite.slug}（{suite.title}）= {counts[suite.slug]} {suite.unit}")

    problems: list[str] = []
    print()
    print("▶ 检查 ⓪：owner 模块的**导入期纯度**（导入不得执行任何用例）")
    p0: list[str] = []
    for suite in SUITES:
        if suite.owner is None:
            continue
        try:
            module = load_owner(suite.owner)
        except (Exception, SystemExit) as exc:  # noqa: BLE001 —— 环境不满足
            p0.append(f"{suite.owner} 导入失败 ⇒ {exc!r}")
            continue
        p0 += check_import_purity(suite, module)
    problems += p0
    print(f"   不纯的 owner：{len(p0)} 处")
    for item in p0:
        print("     · " + item)

    print()
    print("▶ 检查 ⓪c：版式套件的**运行时外部见证**"
          "（独立见证脚本：亲自执行套件 + 自装观察器 + 自己算差值）")
    p0c = check_layout_execution_witness(counts)
    problems += p0c
    print(f"   见证结论：{len(p0c)} 处问题")
    for item in p0c:
        print("     · " + item)

    print()
    print("▶ 检查 ⓪d：**单一执行路径**（工作流里不许直接跑版式套件）")
    p0d = check_single_execution_path()
    problems += p0d
    print(f"   违规：{len(p0d)} 处")
    for item in p0d:
        print("     · " + item)

    print()
    print("▶ 检查 ①：标记（套件已注册 / 条数与代码真值一致 / 行内数字对得上）")
    p1, seen = check_markers()
    problems += p1
    covered = sum(1 for v in seen.values() if v)
    print(f"   标记数：{sum(seen.values())} 处，实际有副本的套件 {covered} 个"
          f"（已登记 {len(SUITES)} 个）")
    for slug, n in seen.items():
        flag = "" if n else "   ⚠️ 已登记但**当前没有任何副本**"
        print(f"     · {slug}：{n} 处{flag}")

    print()
    print("▶ 检查 ②：残留扫描（说了条数却没绑定的行 ⇒ 报红）")
    p2, exempted = check_residual()
    problems += p2
    print(f"   未绑定：{len(p2)} 处；显式豁免：{len(exempted)} 处"
          f"（豁免只作用于本项；豁免行的**标记仍会被校验**）")
    for item in exempted:
        print(f"     · 已豁免：{item}")

    print()
    print("▶ 检查 ③：真值来源脚本里不许手写条数")
    p3 = check_source_hardcoding()
    problems += p3
    print(f"   硬编码：{len(p3)} 处")

    print()
    if problems:
        print(f"❌ {len(problems)} 处条数契约不一致：")
        for p in problems:
            print("   · " + p)
        print("   ⇒ 文档里的条数是**手写副本** ⇒ 必须与代码真值一致（否则会腐烂）。")
        return 1

    total = sum(seen.values())
    print(f"✅ 全部条数契约一致（{total} 处标记 / {covered} 个有副本的套件"
          f" / {len(SUITES)} 个已登记 / {len(exempted)} 处显式豁免）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
