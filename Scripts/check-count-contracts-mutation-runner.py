#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""条数契约守卫的**变异套件**入口（**独立文件** ⇒ 守卫本体被改坏时本步仍会报红）。

⚠️ **第三十轮（第二十九轮独立核验 High-1 的修法）**：变异套件的**实现**已经
  **搬出守卫本体** ⇒ 本入口**直接 import 实现文件**、跑**它自己的清单**
  ⇒ 守卫本体被换成**良构假实现**时：
  ① 假实现自己会说「我全过了」⇒ **不被采信**（本入口根本不问它）；
  ② 本入口跑的是**实现文件里的清单** ⇒ 每条变异都要求**守卫本体真的报红**
     ⇒ 假实现永远不报红 ⇒ **全部变异都不符合预期** ⇒ 本步 rc=1 ⇒ CI 红。
⇒ 换句话说：**判定逻辑住在实现文件这一侧**，守卫本体只提供「被测对象」。

⚠️ **第三十一轮（第三十轮独立核验 F-1 的修法）：「N 条真跑了」不再由被审实现自报**
  第三十轮核验**实测**：把 `Scripts/count-contracts-mutations.py` 改成
  「**不真跑变异**、只产出契约齐全的成功行」（手术式**只改 2 行**：
  `executed = 0` → `len(MUTATIONS)`、`for mut in MUTATIONS:` → `for mut in ():`）
  ⇒ **三个 CI 步骤全 rc=0** ⇒ 文档承诺的「N 条真跑了」变成**谎言**。
  ⇒ **根因**：该实现文件同时握着**真值 + 执行器 + 「N 条真跑了」的唯一证据**
    ⇒ 证据住在**被审文件内部** ⇒ 仍是**自证**（版式套件有外部见证，条数契约的
    变异套件**没有** ⇒ 结构性不对称）。
  ⇒ 现在**本文件自己装观察器**，独立观测「实现文件真的 spawn 了什么」：
    · 观察器装在**见证方**（本文件）⇒ 实现文件改不动它的判定逻辑；
    · 判定依据是**被 spawn 的脚本的内容 sha256**（与**仓库里同路径那份**逐位相同）
      ⇒ argv 里带名字的**诱饵进程不算数**；
    · 本文件**自己算**：观测到的执行总数 + 每条变异各自的证据
      （目标脚本、**rc≠0**、输出含**该条变异自己的预期文案**）
      ⇒ 实现自报「N/N 条变异全部符合预期」**不再**被采信为「N 条真跑了」。
  ⇒ 只改**实现文件**一个 ⇒ 观察器只看到 **1 次**真实执行（baseline 那次绿跑）
    而**应有 37 次** ⇒ 本步 rc=1 ⇒ **CI 红**
    （变异 **M47**＝伪造实现 ⇒ 本入口必须报红 ⇒ 这条变异本身就是牙齿证明；
      变异 **M49**＝诱饵 spawn ⇒ 同样必须报红 ⇒ 证明观察器认的是**内容**不是**名字**）。
  ⇒ ⚠️ **覆盖面要说准**（第三十轮核验的批评，本轮照办）：
    本机制**只覆盖**「只改**守卫本体**」与「只改**实现文件**」两种单点失守；
    **替换入口文件**（本文件 / 自测入口）⇒ **该 CI 步骤静默变绿**
    ⇒ 需**仓库外锚点**（CI required check）⇒ 当前不可用 ⇒ 已如实登记。
    ⇒ ⚠️ **收尾之三十六 订正**：上面「当前不可用」是**当时**的状态 ⇒ 现在本仓已是 **public**
      ⇒ branch protection **已启用** ⇒ ⇒ 「仓库外锚点」**已可用**
      ⇒ ⇒ ⇒ ⇒ （⚠️ 仅 **PR 合并路径**；admin 直推 main 仍可绕过）

⚠️ **第三十二轮（第三十一轮独立核验 F-1 的修法）：「跑的到底是什么」也不再由被审实现自报**
  第三十一轮核验**实测**：第三十轮的观察器只把「**执行次数**」搬出了被审对象，
  但「**每条变异该跑出什么**」（编号 / 目标脚本 / 期望文案）**仍取自被审文件自己的**
  `mut.expect` ⇒ 攻击者把清单换成「**同一条场景的多份拷贝**」（**条数不变**）
  ⇒ 套件照样「N/N 全绿」+ 观察器照样看到 N 次真实执行 + 一对一匹配也过得去
  ⇒ **三个 CI 步骤全绿**，而其余场景**从未被执行** ⇒ 文档承诺变成谎言。
  ⇒ 现在本文件用**内容锚点**（`PINNED_IMPL_SHA256`）钉住**整个实现文件的 token 流**
    ⇒ 清单 / **apply 函数体** / **辅助函数** / 期望文案 **任何一处**被改
    ⇒ 锚点不符 ⇒ 计入本文件的 problems ⇒ 入口 rc=1 ⇒ **CI 红**
    （变异 **M50**＝清单克隆 ⇒ 本入口必须报红 ⇒ 这条变异本身就是牙齿证明）。
  ⇒ ⚠️ **为什么钉「整个文件」而不是「清单三列」**（第三十二轮我方自测的发现）：
    只钉三列 ⇒ **apply 体与辅助函数不在锚点里** ⇒ 攻击者把整个实现文件重写成
    「伪造的 apply」（让守卫报出**同一句**期望文案）⇒ 锚点照样相符 ⇒ 套件照样全绿
    ⇒ **「只改实现文件一个」仍能骗过** ⇒ ⇒ 必须钉整个文件。
  ⇒ ⚠️ **为什么用 token 流**（不是文件字节、也不是字节码）：
    · 文件字节 ⇒ checkout 的换行归一化（CRLF）会让**同一份代码**在两台机器上哈希不同
      ⇒ **CI 恒红**；
    · 字节码 ⇒ **跨 Python 版本不同**（3.12 vs 3.14）⇒ 同一份源码两版哈希不同
      ⇒ **CI 恒红**；
    · token 流 ⇒ 对换行 / 缩进 / 注释免疫，且**跨版本稳定**（已实测）。
  ⇒ ⚠️ **维护代价（如实登记）**：改动实现文件（新增 / 改写任何一条变异、辅助函数……）
    ⇒ 锚点必然不符 ⇒ 入口**响亮报红**
    ⇒ 跑 `python3 Scripts/check-count-contracts-mutation-runner.py --print-anchor`
    拿到新摘要并回填 ⇒ **改一处必然要改两处**（这是锚点的代价，也是它的价值）。
  ⇒ ⚠️ **锚点与被审实现同仓** ⇒ 「同改两处」仍能骗过 ⇒ **已如实登记**为残余失明区。

⚠️ **第三十三轮（第三十二轮独立核验 F-1【High】 的修法）：锚点必须在「导入被审文件之前」算**
  第三十二轮核验**实测**：入口原先的顺序是「**先 import 被审文件**、后算锚点」
  ⇒ 被审文件只要在**导入期**改写 `hashlib.sha256`（或本文件的摘要函数）
  ⇒ 锚点就**算出钉死值** ⇒ **三个 CI 步骤全绿**（实测 rc=0）
  ⇒ 「只改实现文件一个 ⇒ CI 红」这条**主口径**被**单文件**证伪。
  ⇒ 现在锚点改在 **`main()` 的最开头**算 ⇒ 被审文件的**导入期副作用来不及生效**
  ⇒ ⇒ 变异 **M51**＝清单克隆 **＋** 导入期反制锚点计算 ⇒ 入口必须报红
  ⇒ **去掉修法 ⇒ M51 变绿 ⇒ 这条变异本身就是该修法的牙齿证明**（实测成立）。
  ⇒ ⚠️ **配套：runner bootstrap 摘掉 `sys.path[0]`**（防「标准库影子」）：
    本文件以 `python3 Scripts/xxx.py` 运行 ⇒ **脚本所在目录会进 `sys.path[0]`**
    ⇒ 仓库里放一个 `Scripts/hashlib.py` 就能**劫持**标准库模块
    ⇒ ⇒ 文件最前只 `import sys`（**内建**模块 ⇒ 仓库文件影子不了它）
    ⇒ 然后 `del sys.path[0]` ⇒ 之后所有 import 拿到的都是**真标准库**。
  ⇒ ⚠️ **配套：自报与证据分通道**（修 F-3【Info】）——
    **分流点落在套件内部**：逐条 ✅ 回显 / 失败明细 / 证据转储 → **stderr**；
    判据产出（绿 ⇒ 总结行；红 ⇒ 失败的一行式判定「❌ Mxx 不符合预期」）→ **stdout**
    ⇒ 观察器逐条匹配**只认 stdout** ⇒ 套件那几行**回显期望串**的自报
    **不再能顶包** ⇒ 标签判别力为真。
    ⇒ ⚠️ **第三十三轮我方自测实测的回归（已修）**：第一版修法是「**整套件输出改走 stderr**」
      ⇒ 那会把**失败的一行式判定**也搬走 ⇒ 变异 **M44** 的证据链断裂
      ⇒ 套件自身全绿、而外层观察器「逐条」关报红
      ⇒ ⇒ **分流点必须落在套件内部**（这条教训已写进 AGENTS.md）。
  ⇒ ⚠️ **配套：锚点诊断先于「套件 rc」早退**（修 F-2【Info】）——
    套件不绿时**也**报锚点不符 ⇒ 不再丢诊断线索。
⚠️ **为什么必须独立成一个文件**（第二十八轮独立核验 High-3）：
  原先守卫的「默认模式 / 自测 / 变异套件」三种入口**在同一个文件里**
  ⇒ 把那个文件替换成 `sys.exit(0)` ⇒ **三个 CI 步骤一起变成空操作**，
  而**没有任何其它门禁发现**（实测：全仓只有它自己引用 `cm3-count` 标记）。
  ⇒ 现在变异套件住在**自己的文件**里 ⇒
  本步**导入实现文件**并调用它的 `mutation_suite()` ⇒ 实现不可用时：
  ① **导入失败**（含 `SystemExit`）⇒ 本步**响亮失败**；
  ② 实现被换成**空操作**（不产出成功行）⇒ 本步**响亮失败**；
  ③ 实现被换成**永远绿**（变异都不报红）⇒ `mutation_suite()` 自己会报红；
  ④ 实现被换成**契约齐全但不真跑**（第三十轮核验的 F-1）⇒ **观察器**会报红。

用法：
    python3 Scripts/check-count-contracts-mutation-runner.py

退出码：0 = 全部变异都按预期报红（守卫有牙齿）**且外部观测到每一次真实执行**；
非 0 = 有变异不符合预期、外部观测与实现自报对不上，或**实现文件不可用**
（一律响亮失败）。
"""
from __future__ import annotations

import sys

# ⚠️ **防「标准库影子」**（第三十三轮修法 ⇒ 核验 F-1 的**同一个族的另一个口**）：
#   本文件以 `python3 Scripts/xxx.py` 运行 ⇒ **脚本所在目录会进 sys.path[0]**
#   ⇒ 仓库里放一个 `Scripts/hashlib.py` / `Scripts/tokenize.py` 就能**劫持**
#     本文件 import 的标准库模块 ⇒ 攻击者**单加一个文件**就能让锚点计算失真
#     ⇒ ⇒ 现在**先摘掉 sys.path[0]**（只用到 `sys` —— 它是**内建**模块 ⇒ 仓库文件影子不了它）
#   ⇒ 之后所有 import 拿到的都是**真标准库**。
# ⚠️ **必须排在其它 import 之前** ⇒ 否则被劫持的模块已经 import 完了。
if sys.path:
    del sys.path[0]

import contextlib
import hashlib
import importlib.util
import io
import os
import pathlib
import subprocess
import tokenize
from typing import Any

#: 变异套件的**实现**（第三十轮：从守卫本体搬出来 ⇒ 守卫换成假实现时骗不过这里）。
MUTATIONS_REL = "Scripts/count-contracts-mutations.py"

#: **被测对象**：守卫本体（变异默认跑它的默认模式）。
GUARD_REL = "Scripts/check-count-contracts.py"

#: **变异套件入口**（M44 的目标：证明「变异步自己不被假守卫骗过」）。
MUTATION_RUNNER_REL = "Scripts/check-count-contracts-mutation-runner.py"

#: 仓库根 —— 与实现文件同口径（可用 `CM3_ROOT` 覆盖 ⇒ 套件在临时副本上跑时用）。
REPO = pathlib.Path(
    os.environ.get("CM3_ROOT", str(pathlib.Path(__file__).resolve().parents[1]))
).resolve()

#: **变异实现文件的内容锚点**（第三十二轮：第三十一轮独立核验 F-1 的修法）。
#:
#: ⚠️ **为什么需要它**（第三十一轮核验**实测**）：
#:   v6 把「**执行次数**」搬到了被审对象之外（观察器数真实 spawn 次数），
#:   但「**每条变异该跑出什么**」（编号 / 目标脚本 / 期望文案）仍取自
#:   **被审文件自己的** `mut.expect` ⇒ 攻击者把清单换成「同一条场景的多份拷贝」
#:   ⇒ 套件照样「N/N 全绿」+ 观察器照样看到 N 次真实执行 + 一对一匹配也过得去
#:   ⇒ **三个 CI 步骤全绿**，而其余场景**从未被执行** ⇒ 文档承诺变成谎言。
#:
#: ⚠️ **为什么钉的是「整个实现文件的 token 流」，而不是「清单三列」**（第三十二轮
#:   我方自测的发现 —— **同一个族的另一个口**）：
#:   只钉三列 ⇒ **apply 函数体**与**它调用的辅助函数**都**不在**锚点里
#:   ⇒ 攻击者可以把整个实现文件重写成「伪造的 apply」（让守卫报出**同一句**期望文案）
#:   ⇒ 锚点照样相符 ⇒ 套件照样全绿 ⇒ **「只改实现文件一个」仍能骗过**
#:   ⇒ ⇒ 现在钉**整个实现文件** ⇒ 清单 / apply 体 / 辅助函数 / 期望文案
#:     **任何一处**被改 ⇒ 锚点不符 ⇒ 入口报红 ⇒ **CI 红**。
#:
#: ⚠️ **为什么不用「文件字节 sha256」**：checkout 时的换行归一化（CRLF）会让**同一份代码**
#:   在不同机器上哈希不同 ⇒ **CI 会恒红** ⇒ token 流天然对换行 / 缩进 / 注释免疫。
#: ⚠️ **为什么不用「字节码」**：字节码**跨 Python 版本不同**（3.12 vs 3.14）
#:   ⇒ 同一份源码两版哈希不同 ⇒ **CI 会恒红** ⇒ token 流跨版本稳定。
#:
#: ⚠️ **维护口径**：改动实现文件（新增 / 改写任何一条变异、辅助函数、期望文案……）
#:   ⇒ 锚点必然不符 ⇒ 入口会**响亮报红**
#:   ⇒ 跑 `python3 Scripts/check-count-contracts-mutation-runner.py --print-anchor`
#:   拿到新摘要并回填本常量 ⇒ **改一处必然要改两处**（这是「锚点」的代价，也是它的价值）。
PINNED_IMPL_SHA256 = "54e702bba0f25be7b4f4e91985d4a5322aa71e7d3449e04948aefc4cbbd0f617"

#: 规范摘要的**前缀**（第三十三轮提成常量）：
#:   ⇒ 变异 **M51**（导入期反制锚点）按它**精准**地伪造摘要 ⇒
#:   ⇒ 改这个常量 ⇒ M51 会**自动失配**（不会悄悄变成假牙）。
SOURCE_DIGEST_PREFIX = b"cm3-source-token-stream-v2\x00"

#: 规范化源码摘要时**跳过**的 token 类型（注释 / 空行 / 编码声明 / 结束标记）。
#: ⚠️ **保留** `NEWLINE` / `INDENT` / `DEDENT` ⇒ 块结构变了摘要就变（否则
#:   「块写法」与「单行写法」会撞成同一个摘要）。
_SKIP_TOKEN_TYPES = frozenset({
    tokenize.COMMENT,
    tokenize.NL,
    tokenize.ENCODING,
    tokenize.ENDMARKER,
})


def canonical_source_digest(path: pathlib.Path) -> str:
    """一个 .py 文件的**规范摘要**（**token 流** ⇒ 不含注释 / 空白 ⇒ 换行缩进不影响）。

    ⚠️ **判别力**：摘要覆盖**整个文件** ⇒ 实现文件里的**任何一处**代码改动
      （清单 / apply 体 / 辅助函数 / 期望文案）都会让摘要变 ⇒ 锚点当场报红。
    ⚠️ **跨版本稳定**（实测：同一份源码在 3.12 与 3.14 下 token 流**逐条相同**、0 行差异
      ⇒ ⚠️ **不写死 token 条数**（它随实现文件改动而变 ⇒ 必然腐烂；本行曾写
      「4430 个 token」⇒ 实现文件加一轮改动后即陈旧）
      ⇒ **复算方法**：两版各跑本入口的 `--print-anchor` ⇒ 两行输出**逐位相同**即证明跨版本稳定）：
      · **用 token 的「名字」而不是「编号」** —— 编号**跨版本会位移**
        （3.14 增了新的 token 类型）⇒ 用编号会让同一份源码两版摘要不同 ⇒ **CI 恒红**；
      · **归一化 token 文本** —— `NEWLINE` 受换行符影响（CRLF/LF）、
        `INDENT`/`DEDENT` 受缩进宽度影响 ⇒ 归一化 ⇒ 换行与缩进都不影响摘要；
      · `INDENT`/`DEDENT` **本身保留** ⇒ 块结构变了摘要就变
        （否则「块写法」与「单行写法」会撞成同一个摘要）。
    """
    source = path.read_text(encoding="utf-8")
    digest = hashlib.sha256()
    digest.update(SOURCE_DIGEST_PREFIX)
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type in _SKIP_TOKEN_TYPES:
                continue
            digest.update(tokenize.tok_name[tok.type].encode("utf-8"))
            digest.update(b"\x1e")
            text = tok.string
            if tok.type in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT):
                text = "\n"
            # ⚠️ **换行归一化要覆盖字符串内部**：多行 docstring 里的 CRLF 也得归一
            #   ⇒ 否则「同一份代码」在 CRLF 检出与 LF 检出下摘要不同 ⇒ **CI 恒红**。
            text = text.replace("\r\n", "\n")
            digest.update(text.encode("utf-8"))
            digest.update(b"\x1f")
    except (tokenize.TokenError, IndentationError, SyntaxError):
        # ⚠️ **fail-closed**：解析失败 ⇒ 用**归一化原文**兜底 ⇒ 必然与钉死值不符 ⇒ 报红。
        digest.update(source.replace("\r\n", "\n").encode("utf-8"))
    return digest.hexdigest()


def load_mutations():
    """导入变异套件实现（**失败一律响亮** ⇒ 绝不允许「静默跳过」）。"""
    path = REPO / MUTATIONS_REL
    spec = importlib.util.spec_from_file_location("cm3_count_contracts_mutations", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载：{MUTATIONS_REL}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["cm3_count_contracts_mutations"] = module
    # ⚠️ **必须连 `SystemExit` 一起抓**：实现文件被换成 `sys.exit(0)` 时，
    #   导入期就会抛 `SystemExit` ⇒ 若不抓，本步会「看起来成功」。
    spec.loader.exec_module(module)
    return module


class ExecutionObserver:
    """**见证方**（本文件）自己装的子进程观察器。

    ⚠️ **它回答的问题只有一个**：**实现文件真的 spawn 了守卫几次？**
    ⇒ 「N 条变异真跑了」这件事**不再由实现文件自报**。

    记录里存的是**事实**（不是判断）：
      · `argv` / `cwd`  —— 这次 spawn 到底是什么；
      · `rel`          —— 被 spawn 的脚本相对仓库根的路径（`None` ⇒ 无法归因）；
      · `sha`          —— 被 spawn 的脚本**在 spawn 那一刻**的内容 sha256；
      · `rc` / `out`   —— 退出码与输出（用来核对「报红且命中预期文案」）。
    """

    def __init__(self, repo: pathlib.Path) -> None:
        self.repo = repo
        self.records: list[dict[str, Any]] = []
        self._baseline: dict[str, str] = {}
        self._orig_init = subprocess.Popen.__init__
        self._orig_communicate = subprocess.Popen.communicate

    # ── 安装 / 卸载 ────────────────────────────────────────────────────────
    def install(self) -> None:
        """把观察器装到 `subprocess` 上（**只在本进程内** ⇒ 不影响被测对象）。"""
        self._snapshot_baseline()
        observer = self
        orig_init = self._orig_init
        orig_communicate = self._orig_communicate

        def _observed_init(self, args, *a, **kw):
            record = observer._new_record(args, kw)
            setattr(self, "_cm3_record", record)
            observer.records.append(record)
            result = orig_init(self, args, *a, **kw)
            record["proc"] = self
            return result

        def _observed_communicate(self, *a, **kw):
            out, err = orig_communicate(self, *a, **kw)
            record = getattr(self, "_cm3_record", None)
            if record is not None:
                record["out"] = out or ""
                record["err"] = err or ""
                record["rc"] = self.returncode
            return out, err

        subprocess.Popen.__init__ = _observed_init
        subprocess.Popen.communicate = _observed_communicate

    def uninstall(self) -> None:
        """把 `subprocess` 还原（**不留任何后门**）。"""
        subprocess.Popen.__init__ = self._orig_init
        subprocess.Popen.communicate = self._orig_communicate

    # ── 记录 ──────────────────────────────────────────────────────────────
    def _new_record(self, args: Any, kw: dict[str, Any]) -> dict[str, Any]:
        """记下一次 spawn 的**事实**（不做任何判断）。"""
        if isinstance(args, (list, tuple)):
            argv = [item for item in args]
        elif isinstance(args, str):
            argv = [args]
        else:
            argv = []
        cwd = kw.get("cwd")
        script = None
        rel = None
        if len(argv) >= 2 and isinstance(argv[1], str) and argv[1].endswith(".py"):
            script = pathlib.Path(argv[1])
            try:
                # ⚠️ **基准是「仓库相对路径」** ⇒ 相对路径必须以**仓库根**为基准
                #   ⇒ `cwd` 缺省时子进程继承的是**本进程的工作目录**（= 仓库根）
                #   ⇒ 不能拿「脚本自己的目录」当基准（那样得到的是**裸文件名**
                #   ⇒ 查不到基准 ⇒ 误判「不在基准里」）。
                base = pathlib.Path(cwd).resolve() if cwd else pathlib.Path.cwd()
                rel = str(script.resolve().relative_to(base))
            except (ValueError, OSError):
                rel = None
        sha = None
        if script is not None:
            try:
                sha = hashlib.sha256(script.read_bytes()).hexdigest()
            except OSError:
                sha = None
        return {
            "argv": argv,
            "cwd": str(cwd) if cwd else None,
            "rel": rel,
            "sha": sha,
            "rc": None,
            "out": "",
            "err": "",
            "proc": None,
        }

    def _snapshot_baseline(self) -> None:
        """在**装观察器的那一刻**给仓库里的脚本拍一张 sha256 快照（= **基准**）。

        ⚠️ **为什么必须「运行开始时」拍**（第三十一轮我方自测实测的教训）：
          原先基准是**核对时**现算的 ⇒ 运行期间仓库内容一变 ⇒ 基准跟着变
          ⇒ 「被 spawn 的脚本 ≠ 基准」这条判据的**含义**漂移了
          ⇒ 实测：套件跑到一半时我改了守卫的 docstring ⇒ **26 条**判红
          （它们其实都跑得好好的）⇒ **假红**。
        ⇒ 现在基准 = **本次运行开始时的仓库** ⇒ 语义稳定；
        ⇒ 附带好处：**运行期间仓库被改** ⇒ 后半程拷出来的副本与基准不符 ⇒ 报红
        ⇒ 这与版式见证的「前/后 sha256」是**同一个性质**的检查。
        """
        skip_dirs = {"target", ".git", "__pycache__", "node_modules", "out"}
        for dirpath, dirnames, filenames in os.walk(self.repo):
            dirnames[:] = [d for d in dirnames if d not in skip_dirs]
            for name in filenames:
                if not name.endswith(".py"):
                    continue
                path = pathlib.Path(dirpath) / name
                try:
                    rel = str(path.relative_to(self.repo))
                    data = path.read_bytes()
                except (OSError, ValueError):
                    continue
                self._baseline[rel] = hashlib.sha256(data).hexdigest()

    def baseline_sha(self, rel: str) -> str | None:
        """基准里那个路径的 sha256（**不在快照里** ⇒ `None` ⇒ 不采信）。"""
        return self._baseline.get(rel)

    # ── 核对 ──────────────────────────────────────────────────────────────
    def verify(self, mutations: Any) -> list[str]:
        """把「观测到的执行」与「清单里的变异」逐条对账 ⇒ 返回所有出入。"""
        problems: list[str] = []
        records = self.records

        # ⓪ **实现文件的内容锚点**这一关**不在这里**（第三十三轮修法）：
        #   锚点必须在**导入被审文件之前**算 ⇒ 否则被审文件能在**导入期**反制它
        #   （第三十二轮核验 F-1【High】的实测）⇒ 锚点已挪到 `main()` 开头计算并报出。

        # ① 每一次 spawn 都必须**能归因**到仓库里的某个脚本，且**内容未被改过**。
        for rec in records:
            if rec["rel"] is None:
                problems.append(
                    f"[归因] 观测到一次**无法归因**的子进程（argv={rec['argv']!r}）"
                    f" ⇒ 实现没按「跑仓库里那个脚本」的方式执行 ⇒ 不采信"
                )
                continue
            base = self.baseline_sha(rec["rel"])
            if base is None:
                problems.append(
                    f"[不在基准] 被 spawn 的脚本 `{rec['rel']}` **不在本次运行开始时的基准里**"
                    f" ⇒ 它不是被测对象 ⇒ 不采信这次执行"
                )
            elif rec["sha"] != base:
                problems.append(
                    f"[内容变了] 被 spawn 的脚本 `{rec['rel']}` 的内容与**基准**不一致"
                    f" ⇒ 被测对象在执行前被换过（或**运行期间仓库被改**）⇒ 不采信这次执行"
                )

        # ② baseline：守卫本体应当**恰好绿着跑 1 次**（副本未被改动时它必须绿）。
        green_guard = [
            rec for rec in records if rec["rel"] == GUARD_REL and rec["rc"] == 0
        ]
        if len(green_guard) != 1:
            problems.append(
                f"[绿跑次数] 守卫本体在 baseline 阶段应当**恰好绿着跑 1 次**，"
                f"实际 {len(green_guard)} 次 ⇒ 实现要么没跑 baseline，要么跑了多次"
            )

        # ③ 每条变异都要有一次「目标脚本报红 **且** 输出含该条变异自己的预期文案」。
        unmatched = _unmatched_mutations(records, mutations)
        for mid in unmatched:
            problems.append(
                f"[逐条] {mid}：没有观测到「目标脚本报红（rc≠0）且输出含预期文案」的**真实执行**"
                f" ⇒ 这一条要么没跑，要么跑出来的红不是预期的那一种"
            )

        # ④ 总数：1 次 baseline + 每条变异 1 次（多一条少一条都说明实现没按清单执行）。
        expected_total = 1 + len(mutations)
        if len(records) != expected_total:
            problems.append(
                f"[总次数] 观测到的子进程共 {len(records)} 次，期望 {expected_total} 次"
                f"（1 次 baseline + 每条变异 1 次）⇒ 多/少都说明实现没按清单逐条执行"
            )
        return problems


def _unmatched_mutations(records: list[dict[str, Any]], mutations: Any) -> list[str]:
    """把「观测到的执行」与「清单里的变异」做**一对一**匹配 ⇒ 返回匹配不上的编号。

    ⚠️ **为什么要一对一**（而不是「每条都能找到一条就算过」）：
      多条变异的预期文案可能相同（例如「条数已漂移」）⇒ 只判「存在」会让
      **同一次执行**同时满足好几条 ⇒ 少跑几条也能过 ⇒ 判据失去判别力。
    """
    try:
        items = list(mutations)
    except TypeError:
        return ["<清单不可读>"]
    candidates: list[list[int]] = []
    for mut in items:
        target = getattr(mut, "target", None)
        expect = getattr(mut, "expect", None)
        mid = getattr(mut, "mid", "<未知>")
        if not isinstance(target, str) or not isinstance(expect, str):
            candidates.append([])
            continue
        candidates.append(
            [
                idx
                for idx, rec in enumerate(records)
                if rec["rel"] == target
                and rec["rc"] not in (0, None)
                # ⚠️⚠️ **只认 stdout**（第三十三轮修法 ⇒ 核验 F-3 的延伸）：
                #   被测对象**自报**的输出走 stderr ⇒ 不构成「证据」
                #   ⇒ 若这里连 stderr 一起 grep，套件那几行**回显了期望串**的自报
                #   **就会顶包** ⇒ 标签的判别力形同虚设 ⇒ 判别力必须是**行为**。
                and expect in rec["out"]
            ]
        )
    # 增广路求最大匹配（规模很小 ⇒ 直接递归即可）。
    record_to_mut: dict[int, int] = {}

    def _augment(mut_idx: int, seen: set[int]) -> bool:
        for rec_idx in candidates[mut_idx]:
            if rec_idx in seen:
                continue
            seen.add(rec_idx)
            if rec_idx not in record_to_mut or _augment(record_to_mut[rec_idx], seen):
                record_to_mut[rec_idx] = mut_idx
                return True
        return False

    for mut_idx in range(len(items)):
        _augment(mut_idx, set())
    matched = set(record_to_mut.values())
    out: list[str] = []
    for mut_idx, mut in enumerate(items):
        if mut_idx in matched:
            continue
        mid = getattr(mut, "mid", "<未知>")
        if not isinstance(getattr(mut, "target", None), str) or not isinstance(
            getattr(mut, "expect", None), str
        ):
            out.append(f"{mid}（清单条目缺少 target/expect 字段）")
        else:
            out.append(mid)
    return out


def main() -> int:
    # ⚠️ **`--print-anchor`**（第三十二轮）：维护「实现文件内容锚点」用的**只读**模式
    #   ⇒ 打印当前实现文件（token 流）的规范摘要 ⇒ 把它回填到本文件的常量里。
    if "--print-anchor" in sys.argv[1:]:
        try:
            digest = canonical_source_digest(REPO / MUTATIONS_REL)
        except OSError as exc:  # noqa: BLE001
            print(f"❌ 读不到变异套件实现（{MUTATIONS_REL}）：{exc!r}")
            return 1
        print(digest)
        return 0

    # ⚠️⚠️ **锚点必须在这里算**（第三十三轮修法 ⇒ 第三十二轮核验 F-1【High】的实测）：
    #   原先的顺序是「**先 import 被审文件**、后算锚点」⇒ 被审文件只要在**导入期**
    #   改写 `hashlib.sha256`（或本文件的摘要函数）⇒ 锚点就会**算出钉死值**
    #   ⇒ **三个 CI 步骤全绿**（核验员实测 rc=0）⇒ 「只改实现文件一个 ⇒ CI 红」
    #   这条**主口径**被**单文件**证伪。
    # ⇒ 现在**在导入被审文件之前**就算 ⇒ 它的**导入期副作用来不及生效**
    #   ⇒ 单文件反制失效（变异 **M51**＝清单克隆 + 导入期反制 ⇒ 必须报红）。
    # ⇒ 而且这里算出来的摘要与**观察器基准**取自**同一时刻**的仓库 ⇒ 语义一致。
    try:
        anchor_digest = canonical_source_digest(REPO / MUTATIONS_REL)
    except OSError as exc:  # noqa: BLE001 —— 读不到 ⇒ fail-closed
        anchor_digest = f"<unreadable: {exc!r}>"
    anchor_ok = anchor_digest == PINNED_IMPL_SHA256

    try:
        module = load_mutations()
    except (Exception, SystemExit) as exc:  # noqa: BLE001 —— 实现不可用 ⇒ 响亮失败
        print(f"❌ 变异套件实现不可用（{MUTATIONS_REL}）：{exc!r}")
        print("   ⇒ 这一步**不能**被跳过：实现文件被改坏时必须当场报红")
        return 1

    runner = getattr(module, "mutation_suite", None)
    if not callable(runner):
        print("❌ 实现文件里没有 `mutation_suite()` ⇒ 变异套件无法执行 ⇒ 报红")
        return 1
    mutations = getattr(module, "MUTATIONS", None)
    # ⚠️ **别把容器类型写死**：清单是 `tuple` ⇒ 只认 `list` 会**误报**「读不到」
    #   ⇒ 这里只要求「是序列且非空」。
    if not isinstance(mutations, (list, tuple)) or len(mutations) == 0:
        print("❌ 实现文件里读不到变异清单（MUTATIONS）⇒ 变异套件无法执行 ⇒ 报红")
        return 1

    # ⚠️ **观察器必须在跑套件**之前**装上**（第三十一轮 F-1 的修法）：
    #   实现文件是**被审对象** ⇒ 它对「有没有真跑」的自报**不可采信**
    #   ⇒ 本文件（见证方）自己装、自己算。
    observer = ExecutionObserver(REPO)
    buf = io.StringIO()
    rc: Any = None
    crash: Any = None
    observer.install()
    try:
        with contextlib.redirect_stdout(buf):
            rc = runner()
    except (Exception, SystemExit) as exc:  # noqa: BLE001
        crash = exc
    finally:
        observer.uninstall()
    output = buf.getvalue()
    # ⚠️⚠️ **套件内部已按「判据产出 / 过程细节」分好通道**（第三十三轮修法）：
    #   套件把**逐条 ✅ 回显 / 失败明细 / 证据转储**印到 **stderr**，
    #   把**判据产出**（绿 ⇒ 总结行；红 ⇒ 失败的一行式判定）留在 **stdout**
    #   ⇒ 外层观察器那条「输出含该条变异自己的期望文案」的 grep **只认 stdout**
    #   ⇒ 套件那几行**逐字回显了期望串**的自报**不在 stdout** ⇒ 不会被自报顶包
    #   ⇒ 标签的判别力成立。
    # ⚠️ **这里必须把捕获到的 stdout 原样转发到 stdout**（第三十三轮我方自测实测）：
    #   变异 **M44** 的目标就是**本文件** ⇒ 外层观察器要在**内层入口的 stdout** 里
    #   看到「内层套件判定某条变异没按预期」⇒ 而那正是套件的**判据产出**（stdout）
    #   ⇒ 若这里改投 stderr（第三十三轮的第一版修法）⇒ 证据链断裂
    #   ⇒ M44 报红 ⇒ **实测踩过这个坑**（套件自身全绿、外层「逐条」关红）。
    print(output, end="" if output.endswith("\n") else "\n")

    # ⚠️ **锚点诊断要先于「套件 rc」的早退**（第三十三轮修法 ⇒ 核验 F-2【Info】）：
    #   套件一旦不绿，原先的早退会让维护者只看到「套件没过」，
    #   看不到「锚点不符 ⇒ 回填锚点」⇒ 诊断线索丢失。
    anchor_problem: str | None = None
    if not anchor_ok:
        anchor_problem = (
            f"[锚点] 变异实现文件的**内容锚点**不符"
            f"（钉死 {PINNED_IMPL_SHA256[:12]}…，实测 {anchor_digest[:12]}…）"
            f" ⇒ 实现文件被改过/被弱化（第三十一轮核验 F-1 实测：换成同一条场景的多份拷贝"
            f" ⇒ 三个 CI 步骤全绿而其余场景从未执行；apply 体与辅助函数若被改写"
            f" ⇒ 清单三列不变也能骗过；第三十二轮核验 F-1 实测：**导入期**改写 hashlib"
            f" 也能骗过 ⇒ 现在锚点改为**导入之前**计算 ⇒ 这条已被堵）"
            f" ⇒ 回填锚点：`python3 Scripts/check-count-contracts-mutation-runner.py --print-anchor`"
        )
        print(f"❌ {anchor_problem}")

    if crash is not None:
        print(f"❌ 变异套件执行时抛出异常：{crash!r}")
        return 1
    if rc != 0:
        print(f"❌ 变异套件未通过（rc={rc}）")
        return 1
    # ⚠️ **产出核对**（这是「实现被换成空操作」的一个可观测信号）：
    #   成功**必须**打印「N/N 条变异全部符合预期」⇒ N 由**代码真值**推导，不手写。
    n = len(mutations)
    expect = f"{n}/{n} 条变异全部符合预期"
    if expect not in output:
        print(f"❌ 变异套件的产出里没有「{expect}」⇒ 实现文件可能被换成了空操作 ⇒ 报红")
        return 1

    # ── **外部观测核对**（第三十一轮 F-1 的修法） ──────────────────────────
    #   到这里为止的一切都是「实现文件**自己说的**」⇒ 还不够。
    #   现在由**见证方**（本文件）核对：每一次 spawn 的**事实**。
    problems = observer.verify(mutations)
    if problems:
        print("❌ 外部观测发现出入（「真跑了几条」不由被审实现自报说了算）：")
        for item in problems:
            print("   · " + item)
        return 1
    if anchor_problem is not None:
        return 1
    observed = len(observer.records)
    print(
        f"✅ 外部观测：{observed} 次真实执行（1 次 baseline + {n} 条变异）"
        f" —— 观测点在 {pathlib.Path(__file__).name}（与实现文件无关）"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
