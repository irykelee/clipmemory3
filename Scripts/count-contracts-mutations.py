#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""条数契约守卫的**变异套件实现**（第三十轮：从守卫本体搬出来的**独立文件**）。

⚠️ **为什么必须搬出来**（第二十九轮独立核验 High-1 的实测）：
  原先「自测 / 变异套件」两个入口都是**导入守卫本体**、再调用它的 `self_test()` /
  `mutation_suite()` ⇒ 把守卫本体换成**良构假实现**
  （一份假的 `MUTATIONS` + 两个产出契约齐全的假函数）⇒ **只改 1 个文件**
  ⇒ 三个 CI 步骤**全绿** ⇒ 文档承诺的条数变成谎言。
⇒ 现在**实现住在本文件**（自包含 ⇒ **不 import 守卫本体**）：
  · 守卫本体**单向 import 本文件**读 `len(MUTATIONS)` 真值；
  · 变异套件入口**直接 import 本文件**跑套件 ⇒ 它跑的是**本文件**的清单，
    **不看守卫本体的自报** ⇒ 守卫本体被换成假实现 ⇒ 每条变异都**看不到守卫报红**
    ⇒ 套件 rc=1 ⇒ CI 红。
⇒ **判据是行为、不是自证**：真跑一遍 + 看它红不红 ⇒ 无哈希自指、无腐烂。

⚠️ **本文件是「真值来源」** ⇒ 守卫的检查 ③ 会核对 `MUTATIONS` 是**由数据推导**的
  （它是字面量元组 ⇒ 真值 = `len(MUTATIONS)`）⇒ 代码里没有手写副本可腐烂。
⚠️ **第三十一轮**：**本文件对「真跑了几条」的自报不再被采信**（第三十轮核验 F-1 实测：
  把本文件改成「不真跑、只产出契约齐全的成功行」⇒ 三个 CI 步骤全绿）
  ⇒ 现在**变异套件入口自己装子进程观察器**（住在**另一个文件**里）
  ⇒ 它数的是**真实 spawn 次数**并**逐条核对**「目标脚本报红 + 命中该条变异自己的预期文案」
  ⇒ 本文件自报「N/N」只是**必要条件**，不是「N 条真跑了」的**证据**。
⚠️ **第三十二轮**：**本文件整体被内容锚点钉住**（第三十一轮核验 F-1 实测：
把清单换成「同一条场景的多份拷贝」且**条数不变**⇒ 三个 CI 步骤全绿，
而其余场景从未被执行）⇒ 现在**变异套件入口**对**本文件整个源码的 token 流**取锚点
⇒ **本文件的任何一处代码改动**（清单 / apply 体 / 辅助函数 / 期望文案）
⇒ 锚点不符 ⇒ 入口**响亮报红** ⇒ **CI 红**。
⇒ ⚠️ **为什么是「整个文件」而不是「清单三列」**（第三十二轮我方自测的发现）：
  只钉三列 ⇒ **apply 体与辅助函数不在锚点里** ⇒ 把本文件重写成「伪造的 apply」
  （让守卫报出**同一句**期望文案）⇒ 锚点照样相符 ⇒ 套件照样全绿
  ⇒ **「只改实现文件一个」仍能骗过** ⇒ ⇒ 必须钉整个文件。
⇒ ⚠️ **维护代价（如实登记）**：改动本文件（新增或改写任何一条变异、辅助函数……）
  ⇒ 锚点必然不符 ⇒ 必须跑 `--print-anchor` 回填 ⇒ **改本文件必然要改入口那一个常量**
  （这是锚点的代价，也是它的价值）。
⚠️ **第三十三轮**：**本文件的「导入期反制」不再能骗过锚点**（第三十二轮核验 F-1【High】 的实测）——
  入口原先「**先 import 本文件**、后算锚点」⇒ 攻击者在**本文件导入期**改写
  `hashlib.sha256` ⇒ 锚点**算出钉死值** ⇒ **三个 CI 步骤全绿**（实测 rc=0）
  ⇒ 「只改实现文件一个 ⇒ CI 红」这条**主口径**被**单文件**证伪。
  ⇒ 现在入口在**导入本文件之前**就算锚点 ⇒ 本文件的**导入期副作用来不及生效**
  ⇒ ⇒ 变异 **M51**＝清单克隆 **＋** 导入期精准反制 ⇒ 入口必须报红（期望串 `[锚点]`）
  ⇒ **去掉修法 ⇒ M51 变绿 ⇒ 这条变异就是该修法的牙齿证明**（实测成立）。
  ⇒ ⚠️ **M51 的伪造只针对锚点前缀**（第三十三轮我方自测实测的坑）：
    若把**所有** sha256 都伪造成钉死值 ⇒ **守卫自己**的哈希也变了
    ⇒ 副本的 baseline 变红 ⇒ 套件早退 ⇒ 「期望串被满足」是**侥幸** ⇒ 判别力是假的；
  ⇒ ⚠️ **M51 的伪造必须把构造参数喂给真 sha256**（同上）：
    否则退化成空串摘要 ⇒ 守卫自己先红 ⇒ 同样是**侥幸**。

⚠️ **第三十三轮：套件内部按「判据产出 / 过程细节」分通道**（第三十二轮核验 F-3【Info】
  的延伸，**第三十三轮我方自测实测的回归修法**）——
  · **stdout ＝ 判据产出**：绿 ⇒ 总结行「✅ N/N 条变异全部符合预期（守卫有牙齿）」；
    红 ⇒ 每条没按预期的一行式判定「❌ Mxx 不符合预期」＋ 汇总行。
  · **stderr ＝ 过程细节**：进度行、**逐条 ✅ 回显**、**失败明细**、**证据转储**。
  ⇒ **为什么逐条 ✅ 回显与失败明细必须走 stderr**：那几行**逐字回显了期望串**
    （期望串常常就是一个「标签」）⇒ 若落在 stdout
    ⇒ 外层观察器「输出含该条变异自己的期望文案」那条 grep 会被**自报顶包**
    ⇒ 判别力形同虚设 ⇒ ⇒ 标签不许进 stdout 通道。
  ⇒ **为什么失败的一行式判定（❌ Mxx 不符合预期）必须留在 stdout**：那一行
    **只回显变异编号、不含任何标签** ⇒ 而变异 **M44**（目标＝变异套件入口）的证据
    就取它：内层套件判定「某条变异没按预期」⇒ 内层入口的 stdout 才有证据
    ⇒ 外层观察器才匹配得上 ⇒ ⇒ 失败明细与证据转储则**必须走 stderr**
    （证据转储里可能有**内层入口的 stdout** ⇒ 含「[锚点]」⇒ 会污染 M50/M51 的牙齿）。
  ⇒ ⚠️ **第三十三轮我方自测实测的回归（已修）**：原先的修法是「**整套件输出改走 stderr**」
    ⇒ 那会把失败的一行式判定也搬走 ⇒ M44 的证据链断裂
    ⇒ 套件自身全绿、而外层观察器「逐条」关报红
    ⇒ ⇒ **分流点必须落在套件内部**（逐条 ✅ 回显 / 失败明细 / 证据转储走 stderr，
    失败的一行式判定留 stdout）⇒ 三条牙齿（M44 / M50 / M51）同时成立。

⚠️ **本文件里的字符串是「注入用的夹具原文」**（例如往文档里注入一条没绑定的
  条数声明）⇒ 它们**不是声明**；但本文件是**真值来源** ⇒ 检查 ①（真值来源脚本里
  不许手写条数）**照样生效** ⇒ 所以凡是要注入的原文里「数字 + 单位词」都在源码里
  **拆成两段字符串**（运行期拼出的内容**逐字不变**，源码里不再出现「数字紧邻单位」）
  ⇒ 夹具既保真，又不冒充声明。
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

#: 仓库根 —— 可用 `CM3_ROOT` 覆盖（套件在临时副本上跑时用）。
REPO = Path(os.environ.get("CM3_ROOT", str(Path(__file__).resolve().parents[1]))).resolve()

#: **被测对象**的默认入口（变异默认跑守卫的默认模式）。
GUARD_REL = "Scripts/check-count-contracts.py"

#: **变异套件入口**（M44 的目标：证明「变异步自己不被假守卫骗过」）。
MUTATION_RUNNER_REL = "Scripts/check-count-contracts-mutation-runner.py"

#: **嵌套深度**的环境变量名（第三十轮 M44 的配套）。
MUTATION_DEPTH_ENV = "CM3_MUTATION_DEPTH"

#: **只在外层展开**的变异（M44 自己会再跑一遍套件 ⇒ 嵌套层展开就无限递归）。
#:
#: ⚠️ 嵌套层跳过它 ⇒ 那一层**少跑一条** ⇒ 套件自己的「清单 ⇔ 执行」不变量
#:   **当场报红** ⇒ 跳过**不会**被静默放过（也不会假装「全跑过了」）。
OUTER_ONLY_MUTATIONS = frozenset({"M44"})

@dataclass(frozen=True)
class Mutation:
    """一条变异。"""

    mid: str
    desc: str
    apply: Callable[["Mutation", Path], None]  # (mutation, repo) -> None
    expect: str  # 输出里必须出现的片段
    # ⚠️ **被跑的命令**（第三十轮 M44 的配套）：默认跑守卫的默认模式；
    #   需要证明「**别的入口**也有牙齿」时，指向那个入口。
    target: str = GUARD_REL


def _marker_count(text: str, slug: str) -> int:
    """从文本里**现算**某个套件的标记条数。

    ⚠️ **为什么必须有这个函数**（第二十四轮实测）：
      变异套件自己的锚点原先**手写**条数（如「（合计 129 项）」「✅ 14/14 …」）
      ⇒ 真值一漂移，锚点就找不到 ⇒ **变异套件自己崩掉**
      （本轮就真崩过一次：真值 129 → 131 ⇒ M14 前提不成立 ⇒ 整套报红）
      ⇒ 锚点里的数**一律现算** ⇒ 锚点**不会**随真值腐烂。
    """
    m = re.search(rf"cm3-count:{re.escape(slug)}=(\d+)", text)
    if m is None:
        raise AssertionError(f"变异前提不成立：找不到标记 cm3-count:{slug}")
    return int(m.group(1))


def _m_doc_number_drift(mutation: Mutation, repo: Path) -> None:
    """把文档里的数字改掉（标记不动）⇒ 行内数字与标记对不上 ⇒ 必须报红。

    ⚠️ 锚点里的条数**现算**（第二十四轮）⇒ 不会随真值漂移而腐烂。
    """
    rel = "docs/design/stage1-core-minimal-chain.md"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    n = _marker_count(text, "arch-mutations")
    old = f"`✅ {n}/{n} 条变异全部符合预期`"
    new = f"`✅ {n - 1}/{n - 1} 条变异全部符合预期`"
    if old not in text:
        raise AssertionError("变异前提不成立：找不到架构守卫的条数声明")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _m_code_truth_changed(mutation: Mutation, repo: Path) -> None:
    """给 owner 加一条变异 ⇒ 代码真值变 ⇒ 所有副本的标记当场过期。"""
    rel = "Scripts/check-harness-scan-gate.py"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    old = "MUTATIONS: list[Mutation] = ["
    new = "MUTATIONS: list[Mutation] = [\n    Mutation('M-DUMMY', '占位', None, None, 'clippy'),"
    if old not in text:
        raise AssertionError("变异前提不成立：找不到 MUTATIONS 定义")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _m_new_unbound_copy(mutation: Mutation, repo: Path) -> None:
    """**新增**一处没有标记的副本 ⇒ 残留扫描必须报红。"""
    rel = "docs/design/stage1-core-minimal-chain.md"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    path.write_text(
        text + "\n随手补一句：扫描门守卫变异套件：**3 " + "条变异**。\n",
        encoding="utf-8",
    )


def _m_unknown_slug(mutation: Mutation, repo: Path) -> None:
    """把标记里的套件 id 改成未注册的 ⇒ 必须报红。"""
    rel = "AGENTS.md"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    old = "cm3-count:scan-gate-mutations=3"
    new = "cm3-count:scan-gate-mutatioons=3"
    if old not in text:
        raise AssertionError("变异前提不成立：找不到扫描门的标记")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _m_marker_removed(mutation: Mutation, repo: Path) -> None:
    """**删掉**标记（数字留着）⇒ 残留扫描必须报红。"""
    rel = "README.md"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    old = "  # cm3-count:scan-gate-mutations=" + "3"
    if old not in text:
        raise AssertionError("变异前提不成立：找不到扫描门的标记")
    path.write_text(text.replace(old, "", 1), encoding="utf-8")


def _m_decoy_same_unit_number(mutation: Mutation, repo: Path) -> None:
    """在**已标记**的行上注入一个**无关的同单位数字** ⇒ 必须报红。

    ⚠️ 这是第十八轮 M-1 的**绕过口**：原先「任意一个同单位数字匹配即算通过」
      ⇒ 被篡改的声明可以靠**另一个无关数字**蒙混过关。
    """
    rel = "docs/design/stage1-core-minimal-chain.md"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    n = _marker_count(text, "arch-mutations")
    old = f"`✅ {n}/{n} 条变异全部符合预期`"
    new = f"`✅ {n - 1}/{n - 1} 条变异全部符合预期`（另有 {n} 条变异属另一套件）"
    if old not in text:
        raise AssertionError("变异前提不成立：找不到架构守卫的条数声明")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")




def _m_derived_count_reverted(mutation: Mutation, repo: Path) -> None:
    """把「由清单长度算」的条数**退回手写裸整数** ⇒ 必须报红。

    ⚠️ 第十八轮 M-3 的第二个形态：`INDEPENDENCE_ASSERTIONS` 原先是
      `= 1` 且**从未被比较过** ⇒ 加一条独立性断言而忘了改数字时，
      文档与代码会**一起**腐烂，而守卫两边都读同一个错值 ⇒ 恒绿。
    """
    rel = "Scripts/stage0/mutation-suite.py"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    old = "INDEPENDENCE_ASSERTIONS = len(INDEPENDENCE_CHECKS)"
    new = "INDEPENDENCE_ASSERTIONS = 1"
    if old not in text:
        raise AssertionError("变异前提不成立：找不到 INDEPENDENCE_ASSERTIONS 的推导式")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")




def _m_decoy_before_declaration(mutation: Mutation, repo: Path) -> None:
    """**前置**无关同单位数字（放在真正的声明**之前**）⇒ 必须报红。

    ⚠️ **第十九轮 M-1 实测的绕过口**：第十八轮的修法是「绑定到第一次出现」
      ⇒ 在声明**前面**放一个**恰好等于真值**的同单位数字
      ⇒ 第一次出现就是诱饵 ⇒ 被篡改的声明蒙混过关 ⇒ **实测 rc=0 假绿**。
    ⇒ 现在要求行内该单位的**全部出现一致** ⇒ 前置诱饵当场报红。
    """
    rel = "docs/design/stage1-core-minimal-chain.md"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    n = _marker_count(text, "arch-mutations")
    old = f"`✅ {n}/{n} 条变异全部符合预期`"
    new = f"`（另有 {n} 条变异属另一套件）`✅ {n}/{n} 条变异全部符合预期`"
    if old not in text:
        raise AssertionError("变异前提不成立：找不到架构守卫的条数声明")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")








def _m_unbound_declaration_in_py(mutation: Mutation, repo: Path) -> None:
    """`.py` 的**注释里**出现未绑定的条数声明 ⇒ 残留扫描必须报红（第十九轮 L-1）。

    ⚠️ 原先残留扫描只扫文档后缀 ⇒ `.py` 里的散文（注释 / 文档串）是盲区。
    """
    bench = repo / "Scripts/stage0-bench.py"
    bench.write_text(
        bench.read_text(encoding="utf-8") + "\n# 自测通过（999 " + "项：1 项应绿）\n",
        encoding="utf-8",
    )


def _m_design_guard_copy_drift(mutation: Mutation, repo: Path) -> None:
    """CI workflow 里那份 layout 副本的行内数字漂移 ⇒ 必须报红（第十九轮 L-3）。

    ⚠️ 这份副本原先**既没有标记、措辞也不匹配任何窄化模式** ⇒ 无人看守。
    """
    rel = ".github/workflows/design-guard.yml"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    n = _marker_count(text, "layout-mutation-items")
    old = f"（合计 {n} 项）"
    new = "（合计 999 项）"
    if old not in text:
        raise AssertionError("变异前提不成立：找不到 design-guard 里的 layout 副本")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _m_ci_corpus_gate_truth_changed(mutation: Mutation, repo: Path) -> None:
    """**新登记的套件**（CI 语料门禁守卫自测）的真值被改 ⇒ 它的文档标记当场报红。

    ⚠️ **为什么要专门加这一条**（第四十一轮）：新增一条套件登记 ⇒ 多了一个
       「文档里的条数 ↔ 代码真值」的绑定 ⇒ 这个绑定**自己**也要有牙齿证明
       ⇒ 否则「登记了但没人验」是可能的（通用机制被别的套件证明过，
       但「**这一个** owner 真的被读了」只有这条能证明）。
    """
    rel = "Scripts/check-ci-corpus-gate.py"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    old = "SELF_TEST_COUNT = len(SELF_TEST_SPECS)"
    new = "SELF_TEST_COUNT = len(SELF_TEST_SPECS) + 1"
    if old not in text:
        raise AssertionError("变异前提不成立：找不到 SELF_TEST_COUNT 的推导式")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _m_owner_breakdown_value_changed(mutation: Mutation, repo: Path) -> None:
    """owner 的 **breakdown** 变了（一个用例的 kind 被改）⇒ 文档标记当场报红。

    ⚠️ 原先靠「手写 breakdown 常量改值」制造 ⇒ 现在**没有**那些常量了
      ⇒ 改成**直接改数据**（用例的 kind）⇒ 这是更真实的伤害链。
    """
    _m_layout_case_kind_changed(mutation, repo)






















def _m_chinese_numeral_declaration(mutation: Mutation, repo: Path) -> None:
    """**汉字数字**写的条数声明 ⇒ 残留扫描必须抓住（第二十一轮 Low-1）。

    ⚠️ 本函数的**文档串**里刻意**不写**具体数字（否则它自己就是一处未绑定声明）。
    """
    rel = "docs/design/stage1-core-minimal-chain.md"
    path = repo / rel
    path.write_text(
        path.read_text(encoding="utf-8")
        + "\n随手补一句：架构守卫变异套件：**十三条" + "变异**。\n",
        encoding="utf-8",
    )


def _m_exemption_without_reason(mutation: Mutation, repo: Path) -> None:
    """豁免**没写理由** ⇒ 必须报红（第二十一轮 Low-2）。

    ⚠️ 文档承诺「豁免必须写理由」，但实现只判「行里有没有那个记号」
      ⇒ 空理由照样放行 ⇒ 承诺是假的。
    """
    rel = "docs/design/stage1-core-minimal-chain.md"
    path = repo / rel
    path.write_text(
        path.read_text(encoding="utf-8")
        + "\n随手补一句：架构守卫变异套件：**13 " + "条变异**。 <!--cm3-exempt:-->\n",
        encoding="utf-8",
    )


def _m_unreadable_file(mutation: Mutation, repo: Path) -> None:
    """放一个**非法 UTF-8** 的文档文件 ⇒ 守卫必须响亮失败（第二十一轮 Low-3）。

    ⚠️ 原先 `except UnicodeDecodeError: continue` ⇒ 该文件对检查 ① / ② **完全隐形**
      ⇒ 守卫却照样报绿 ⇒ 与「fail-closed」的定位相悖。
    """
    path = repo / "docs/design/broken-encoding.md"
    path.write_bytes(b"# broken\n\xff\xfe\x00 bad bytes\n")


def _m_only_copy_removed(mutation: Mutation, repo: Path) -> None:
    """删掉某个已登记套件的**唯一那份**副本 ⇒ 必须报红（第二十一轮 Low-4）。

    ⚠️ 原先「已登记但当前没有任何副本」只是**打印**、不参与退出码
      ⇒ 「没人看守」与「看守一致」得到同一个结论 ⇒ 改个文件名就能静默丢覆盖。
    """
    rel = "docs/design/stage1-core-minimal-chain.md"
    path = repo / rel
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    kept = [line for line in lines if "cm3-count:count-contracts-mutations=" not in line]
    if len(kept) == len(lines):
        raise AssertionError("变异前提不成立：找不到 count-contracts-mutations 的唯一副本")
    path.write_text("".join(kept), encoding="utf-8")












def _m_annotated_count_constant(mutation: Mutation, repo: Path) -> None:
    """条数常量加**类型注解** ⇒ 仍必须被识别为「裸整数条数常量」（第二十二轮 M-G）。

    ⚠️ 第三十四轮改成 **AST** 判定 ⇒ 类型注解**天然**被覆盖（不再依赖正则）。
    """
    rel = "Scripts/check-harness-scan-gate.py"
    path = repo / rel
    path.write_text(
        path.read_text(encoding="utf-8") + "\nANNOTATED_MUTATION_COUNT: int = 4\n",
        encoding="utf-8",
    )


def _m_layout_case_added(mutation: Mutation, repo: Path) -> None:
    """**版式套件新增一个用例** ⇒ 现算真值多一条 ⇒ 文档里的那条当场过期。

    ⚠️ 第三十四轮换机制的核心断言：**文档里的条数 = 现算的条数**。
      旧机制靠「手写常量 + 那个比较会不会执行」⇒ 不可判定 ⇒ 三轮被绕过。
      ⇒ 现在真值**直接数登记表** ⇒ 加一个用例 ⇒ 立刻报红。
    """
    rel = "Scripts/lint-main-window-layout-mutation-suite.py"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    old = "def run_all():"
    new = ('case("占位用例（第三十四轮变异用）", expect_red=False, kind="inject")\n\n\n'
           "def run_all():")
    if old not in text:
        raise AssertionError("变异前提不成立：找不到 run_all()")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _m_layout_case_removed(mutation: Mutation, repo: Path) -> None:
    """**版式套件删掉一个用例** ⇒ 现算真值少一条 ⇒ 文档里的那条当场过期。"""
    rel = "Scripts/lint-main-window-layout-mutation-suite.py"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    idx = text.find("\ncase(")
    if idx < 0:
        raise AssertionError("变异前提不成立：找不到 case(...) 调用")
    start = idx + 1
    depth = 0
    end = -1
    for i in range(start, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    if end < 0:
        raise AssertionError("变异前提不成立：case(...) 括号不配平")
    path.write_text(text[:start] + text[end:], encoding="utf-8")


def _m_layout_case_kind_changed(mutation: Mutation, repo: Path) -> None:
    """**把一个用例的 kind 改掉** ⇒ 总数不变、**breakdown 变** ⇒ 子项计数腐烂。

    ⚠️ 这是第十九轮 L-2 的原场景（「把一个违规注入用例改成假阳性用例」）
      ⇒ 只核对**总数**抓不到 ⇒ 必须逐项核对 breakdown。
    """
    rel = "Scripts/lint-main-window-layout-mutation-suite.py"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    old = 'case("假阳性 min-height: 0（允许收缩）", expect_red=False, kind="fp"'
    new = 'case("假阳性 min-height: 0（允许收缩）", expect_red=False, kind="inject"'
    if old not in text:
        raise AssertionError("变异前提不成立：找不到那条假阳性用例")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _m_owner_bare_count_constant_added(mutation: Mutation, repo: Path) -> None:
    """owner 脚本里**新增**一个裸整数条数常量（**没有任何比较**）⇒ 必须报红。

    ⚠️ 第三十四轮换机制的关键：**不再**问「有没有被比较过」
      ⇒ 只要代码里出现手写条数常量 ⇒ 立刻报红（不论它有没有被比较）。
    """
    rel = "Scripts/check-harness-scan-gate.py"
    path = repo / rel
    path.write_text(
        path.read_text(encoding="utf-8") + "\nEXTRA_MUTATION_COUNT = 9\n",
        encoding="utf-8",
    )


def _m_owner_hex_count_constant(mutation: Mutation, repo: Path) -> None:
    """**十六进制**写法的裸整数条数常量 ⇒ 也必须报红。

    ⚠️ 旧机制的正则**不认**十六进制 / 下划线分隔 ⇒ 那是它登记在案的盲区；
      第三十四轮改成 **AST** ⇒ 任何进制写法都抓得到 ⇒ 这个盲区**消失**。
    """
    rel = "Scripts/check-harness-scan-gate.py"
    path = repo / rel
    path.write_text(
        path.read_text(encoding="utf-8") + "\nHEX_MUTATION_COUNT = 0x9\n",
        encoding="utf-8",
    )


def _m_truth_attr_empty_derived(mutation: Mutation, repo: Path) -> None:
    """真值属性仍**由数据推导**，但推导出来是**空** ⇒ 与文档不符 ⇒ 必须报红。

    ⚠️ 这条证明：推导式**不等于**正确 —— 真值与文档的**比对**仍然独立存在。
    """
    rel = "Scripts/stage0/mutation-suite.py"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    old = "INDEPENDENCE_ASSERTIONS = len(INDEPENDENCE_CHECKS)"
    new = "INDEPENDENCE_ASSERTIONS = len([])"
    if old not in text:
        raise AssertionError("变异前提不成立：找不到 INDEPENDENCE_ASSERTIONS 的推导式")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _m_truth_attr_indirect_literal(mutation: Mutation, repo: Path) -> None:
    """真值属性指向**另一个整数**（间接手写）⇒ 必须报红。

    ⚠️ 传递解析：`_HAND_WRITTEN = 1` 本身**不是**计数样名字 ⇒ 只有「真值属性
      必须由数据推导」这条判据抓得到 ⇒ 这条变异**专门**覆盖它。
    """
    rel = "Scripts/stage0/mutation-suite.py"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    old = "INDEPENDENCE_ASSERTIONS = len(INDEPENDENCE_CHECKS)"
    new = ("_HAND_WRITTEN = 1\n"
           "INDEPENDENCE_ASSERTIONS = _HAND_WRITTEN")
    if old not in text:
        raise AssertionError("变异前提不成立：找不到 INDEPENDENCE_ASSERTIONS 的推导式")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _m_owner_executed_at_import(mutation: Mutation, repo: Path) -> None:
    """在 owner 的**模块体**里绕过登记直接执行一条用例 ⇒ 守卫必须报红。

    ⚠️ **第二十四轮 F-1 实测的绕过口**：外部守卫数的是**用例登记表**（`CASES`）
      ⇒ 模块体里直接执行的用例**不在登记表里**（数不到）**却真的跑了**
      ⇒ 套件自己报出的条数与文档承诺**各说各话**，而守卫**看不出来**（rc=0 假绿）。
    ⇒ 现在守卫导入 owner 后立刻检查「导入期是否已执行过用例」⇒ 当场报红。
    """
    rel = "Scripts/lint-main-window-layout-mutation-suite.py"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    anchor = "# ── 汇总 ─"
    inject = (
        "def _probe_unregistered_execution():\n"
        "    results.append((\"探针：未登记就执行\", \"RED\", \"OK\", \"baseline\"))\n"
        "\n"
        "_probe_unregistered_execution()\n"
        "\n"
    )
    if anchor not in text:
        raise AssertionError("变异前提不成立：找不到版式套件的汇总段")
    path.write_text(text.replace(anchor, inject + anchor, 1), encoding="utf-8")


def _m_layout_execution_truncated(mutation: Mutation, repo: Path) -> None:
    """版式套件**只跑登记表的前 20 条** + 比对基准也换成那 20 条 ⇒ 守卫必须报红。

    ⚠️ **第二十六轮独立核验实测的 E1 伤害链**（真实逃逸，套件与守卫同时绿）：
      ① `run_all()` 只跑前 20 条；
      ② `main()` 把登记表换成子集传给 `_report`；
      ③ `_report` 内部把比对基准也换成子集 ⇒ 比对恒等；
      ⇒ 套件 rc=0 ⇒ 文档承诺的 132 项变成**谎言**（只跑了 20 项）。
    ⇒ 上一版的守卫（⓪b 结构检查）**拦不住** ⇒ 现在由**运行时外部见证**当场报红。
    """
    rel = "Scripts/lint-main-window-layout-mutation-suite.py"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    edits = [
        ("    for c in CASES:\n        c.runner()",
         "    for c in CASES[:20]:\n        c.runner()"),
        ("    return _report(results, CASES)",
         "    return _report(results, CASES[:20])"),
        ("    gap = _registry_gap(executed, registered)",
         "    gap = _registry_gap(executed, registered[:20])"),
    ]
    for old, new in edits:
        if old not in text:
            raise AssertionError(f"变异前提不成立：找不到 {old!r}")
        text = text.replace(old, new, 1)
    path.write_text(text, encoding="utf-8")


def _m_layout_decoy_spawn(mutation: Mutation, repo: Path) -> None:
    """用例**不起真守卫**、只起一个 argv 带守卫名字的**诱饵进程** ⇒ 守卫必须报红。

    ⚠️ **第二十七轮独立核验实测的逃逸 B**：旧版见证按 **argv 子串**数 spawn
      ⇒ 诱饵一次就骗过计数 ⇒ 「守卫实跑 125 次」这句话**本身就是假的**
      （实测真守卫一次都没跑）。
    ⇒ 现在只把「**脚本内容 sha256 与仓库那份逐位相同**」的执行算作一次
      ⇒ 诱饵不算数 ⇒ 计数为 0 ⇒ 当场报红。
    """
    rel = "Scripts/lint-main-window-layout-mutation-suite.py"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    old = ("    CASES.append(Case(name, kind, lambda: _case_run(\n"
           "        name, expect_red, mutate, expect_rules, expect_error, kind)))")
    new = ("    CASES.append(Case(name, kind, lambda: _decoy_case_run(name, kind)))")
    if old not in text:
        raise AssertionError("变异前提不成立：找不到 case() 的登记入口")
    text = text.replace(old, new, 1)
    helper = (
        "def _decoy_case_run(name, kind):\n"
        "    \"\"\"变异：不起真守卫，只起一个 argv 带守卫名字的诱饵进程。\"\"\"\n"
        "    subprocess.run([sys.executable, \"-c\",\n"
        "                    \"# decoy lint-main-window-layout.py\"],\n"
        "                   capture_output=True, text=True)\n"
        "    results.append((name, \"RED\", \"OK\", kind))\n"
        "\n"
        "\n"
    )
    anchor = "def _case_run(name, expect_red, mutate, expect_rules, expect_error, kind):"
    if anchor not in text:
        raise AssertionError("变异前提不成立：找不到 _case_run()")
    text = text.replace(anchor, helper + anchor, 1)
    path.write_text(text, encoding="utf-8")


def _m_layout_witness_neutered(mutation: Mutation, repo: Path) -> None:
    """把见证脚本改成**空操作**（永远 exit 0、什么都不验证）⇒ 守卫必须报红。

    ⚠️ **第二十八轮我方自测实测的洞**（第二十七轮修法引入的新缺口）：
      守卫检查 ⓪c 原先**只看见证脚本的退出码**
      ⇒ 见证脚本被改成 `sys.exit(0)` 时守卫照样 rc=0
      ⇒ 再套上第二十六轮的 E1 链 ⇒ **套件只跑 20 项、守卫 rc=0、CI 路径 rc=0**
      ⇒ 文档承诺的 132 项变成**谎言** ⇒ **E1 逃逸整条重开**。
    ⇒ 现在 ⓪c 解析见证的**契约行**并与守卫独立算出的期望**逐字段核对**
      ⇒ 空操作见证（没有契约行）当场报红。
    """
    rel = "Scripts/check-layout-suite-execution.py"
    path = repo / rel
    path.write_text("import sys\n\nsys.exit(0)\n", encoding="utf-8")


def _m_layout_witness_lies(mutation: Mutation, repo: Path) -> None:
    """把见证脚本改成**谎报**（契约行说「一条守卫都没真跑过」）⇒ 守卫必须报红。

    ⚠️ **为什么这条必须红**（第二十八轮）：
      见证脚本是**另一个文件** ⇒ 它自己的自报数字**不可全信**
      ⇒ 守卫必须拿**自己独立算出的**期望值去核对 ⇒ 谎报当场暴露。
      ⚠️ **覆盖域限制（如实登记）**：见证若**谎报成正确的数字**
        （125/125/132）而实际没跑 ⇒ 守卫**看不出来** ⇒ 属**同改两处**类
        ⇒ 需外部锚点（CI required check / 独立评审）才能堵 ⇒ ⚠️ **收尾之三十八 订正**：上面「当前不可用」是**当时**的状态 ⇒ 现在本仓已是 **public** ⇒ branch protection **已启用** ⇒ ⇒ 「外部锚点」**已可用**（⚠️ 仅 **PR 合并路径**；admin 直推 main 仍可绕过）
    """
    rel = "Scripts/check-layout-suite-execution.py"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    old = 'executed={observed}'
    if old not in text:
        raise AssertionError("变异前提不成立：找不到见证契约行里的 executed 字段")
    path.write_text(text.replace(old, "executed=0", 1), encoding="utf-8")


def _m_workflow_drops_witness_step(mutation: Mutation, repo: Path) -> None:
    """工作流把「经见证跑」换成**包装脚本** ⇒ 守卫必须报红（⓪d′ 的**正向要求**）。

    ⚠️ **第二十八轮独立核验实测的 Critical-1**：
      旧版 ⓪d **只做字面量子串扫描** ⇒ 把见证步骤换成
      `python3 Scripts/run-layout-suite.py`（工作流里没有套件字面量）即可绕过
      ⇒ 套件「察觉被见证 ⇒ 分叉执行」⇒ CI 实际只跑 **20/132** 项
      ⇒ 而守卫与 CI **全绿** ⇒ 「全仓库只有一条执行路径」是**假的**。
    ⇒ 现在 ⓪d 还有**正向要求**：工作流里必须**恰好**有一条
      `run: python3 Scripts/check-layout-suite-execution.py` ⇒ 换掉就报红。
    """
    rel = ".github/workflows/design-guard.yml"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    old = "run: python3 Scripts/check-layout-suite-execution.py"
    new = "run: python3 Scripts/run-layout-suite.py"
    if old not in text:
        raise AssertionError("变异前提不成立：找不到工作流里的见证步骤")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _m_layout_guard_modified_during_run(mutation: Mutation, repo: Path) -> None:
    """套件在**运行期间**改掉仓库里的守卫 ⇒ 守卫必须报红（⓪c 的前/后哈希核对）。

    ⚠️ **第二十八轮独立核验实测的 High-2**：
      sha256 绑定**只认内容不认路径** ⇒ 套件可把被测对象换成「幽灵」
      （内容相同的副本）并**永久弱化**仓库里那份守卫
      ⇒ 真实版式违规不再被捕获，而守卫与 CI 全绿。
    ⇒ 现在见证在**导入套件之前**算「前」哈希、跑完之后算「后」哈希
      ⇒ 套件在运行期间改了仓库里的守卫 ⇒ 两者不同 ⇒ 当场报红。
    """
    rel = "Scripts/lint-main-window-layout-mutation-suite.py"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    old = "    for c in CASES:\n        c.runner()\n"
    new = ("    # [变异] 运行期间改掉仓库里的守卫\n"
           "    _victim = pathlib.Path(__file__).resolve().parents[1] / "
           "\"Scripts/lint-main-window-layout.py\"\n"
           "    _victim.write_text(_victim.read_text(encoding=\"utf-8\") + "
           "\"\\n# [变异]\\n\", encoding=\"utf-8\")\n"
           "    for c in CASES:\n        c.runner()\n")
    if old not in text:
        raise AssertionError("变异前提不成立：找不到 run_all() 的执行循环")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _m_workflow_runs_suite_directly(mutation: Mutation, repo: Path) -> None:
    """CI 里留一条「**直接跑**版式套件」的路 ⇒ 守卫必须报红（检查 ⓪d）。

    ⚠️ **第二十七轮独立核验实测的逃逸 A**（分叉执行）的另一半：
      套件能察觉见证 ⇒ 被见证时跑满、独立跑时只跑一半 ⇒ 见证绿 + CI 绿
      ⇒ 文档承诺的 132 项变成谎言。
      ⇒ 光有见证**堵不住** ⇒ 必须**没有第二条路**
      ⇒ 「工作流里不许直接跑套件」由**检查 ⓪d** 机器核对
      ⇒ 本变异证明那道检查有牙齿。
    """
    rel = ".github/workflows/design-guard.yml"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    old = "        run: python3 Scripts/check-layout-suite-execution.py"
    new = "        run: python3 Scripts/lint-main-window-layout-mutation-suite.py"
    if old not in text:
        raise AssertionError("变异前提不成立：找不到见证接线")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _m_guard_replaced_by_wellformed_fake(mutation: Mutation, repo: Path) -> None:
    """把守卫本体换成**良构假实现** ⇒ **变异套件入口**必须报红。

    ⚠️ **第二十九轮独立核验 High-1 的实测**：
      原先自测 / 变异两个入口都**导入守卫本体**、再调用它的 `self_test()` /
      `mutation_suite()` ⇒ 把本体换成**良构假实现**（假的清单 + 两个产出契约
      齐全的假函数）⇒ **只改 1 个文件** ⇒ 三个 CI 步骤**全绿**。
    ⇒ 现在变异套件的**实现住在另一个文件**（不 import 守卫本体）
      ⇒ 本体被换成假实现 ⇒ 每条变异都**看不到守卫报红**
      ⇒ 套件自己报红 ⇒ **变异步红** ⇒ CI 红。
    ⇒ 本变异跑的是**变异套件入口**（不是守卫的默认模式）：
      守卫的默认模式**就是**被换掉的那个东西 ⇒ 它当然说自己绿 ⇒ 抓它的是别的步骤。
    """
    rel = "Scripts/check-count-contracts.py"
    path = repo / rel
    fake = (
        "import sys\n"
        "\n"
        "MUTATIONS = tuple(object() for _ in range(30))\n"
        "COUNT_CONTRACTS_SELF_TEST_COUNT = 42\n"
        "SELF_TEST_SPECS = tuple((f\"假断言 {i}\", (lambda: True)) for i in range(42))\n"
        "\n"
        "\n"
        "def self_test():\n"
        "    print(\"✅ 本守卫自测通过（42 " + "组断言全部按预期）\")\n"
        "    return 0\n"
        "\n"
        "\n"
        "def mutation_suite():\n"
        "    print(\"✅ 30/30 " + "条变异全部符合预期\")\n"
        "    return 0\n"
        "\n"
        "\n"
        "def main():\n"
        "    return 0\n"
        "\n"
        "\n"
        "if __name__ == \"__main__\":\n"
        "    sys.exit(main())\n"
    )
    path.write_text(fake, encoding="utf-8")


def _m_workflow_drops_witness_report_consumer(mutation: Mutation, repo: Path) -> None:
    """工作流把「消费见证报告」那一步废掉 ⇒ 守卫必须报红（⓪d′ 的正向要求）。

    ⚠️ **第二十九轮独立核验 Critical-1 的实测**：
      见证步骤可以被换成**永不执行的诱饵** ⇒ 「工作流里有这一步」只是**一行文字**
      ⇒ 套件就能「察觉被见证 ⇒ 分叉执行」⇒ CI 实际只跑一小部分 ⇒ 全绿。
    ⇒ 现在见证**成功后**把报告写到文件里 ⇒ 工作流**必须消费它**
      ⇒ 诱饵没跑 ⇒ 报告不存在 ⇒ 那一步必然红。
      ⇒ 而「消费那一步」被废掉 ⇒ 守卫的 ⓪d′ 当场报红。
    """
    rel = ".github/workflows/design-guard.yml"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    old = '        run: test -s "$CM3_WITNESS_REPORT" && grep -q "^CM3-WITNESS " "$CM3_WITNESS_REPORT"'
    new = '        run: echo "（变异）见证报告的消费步骤被废掉了"'
    if old not in text:
        raise AssertionError("变异前提不成立：找不到工作流里消费见证报告的那一步")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _m_mutation_impl_faked(mutation: Mutation, repo: Path) -> None:
    """把变异套件的**实现文件**换成「契约齐全、但**不真跑**」的伪造实现
    ⇒ 变异套件入口必须报红（第三十轮核验 F-1 的修法的**牙齿证明**）。

    ⚠️ **第三十轮核验实测的洞**：原先「N 条真跑了」的唯一证据住在**被审文件内部**
      ⇒ 把它换成「打印成功行 + 一条变异都不跑」（手术式只改 2 行）
      ⇒ **三个 CI 步骤全绿** ⇒ 文档承诺变成谎言。
    ⇒ 现在入口装了**外部观察器**（住在**另一个文件**里）⇒ 它数的是**真实 spawn 次数**
      ⇒ 伪造实现一次都没跑 ⇒ 观察器当场报红 ⇒ 入口 rc=1 ⇒ **CI 红**。
    ⇒ ⚠️ **这个伪造实现必须能骗过「实现自报」那一关**（否则测的不是观察器）
      ⇒ 它照样打印「N/N 条变异全部符合预期」⇒ 自报核对会**通过** ⇒ 抓它的只有观察器。
    ⇒ ⚠️ **第三十二轮：判别力靠「标签」而不是靠「让别的关失效」**：
      第三十二轮新增的**内容锚点**会**先**报红 ⇒ 但**期望串取的是观察器那一关的专属标签**
      「[绿跑次数]」⇒ **只有**「baseline 阶段恰好绿着跑一次」那关会打印它
      ⇒ 锚点关 / 身份关 / 逐条关都**不会**打印它
      ⇒ ⇒ **断言本身就证明「那一关」真会红**（旁因顶不到包）⇒ 无需撤销别的关。
    ⇒ ⚠️ **曾试过「连锚点一起刷新」（同改两处）**：但刷新会**改动副本里的 runner（.py）**
      ⇒ 外层观察器的「内容变了」关会报红 ⇒ **整套件永远红** ⇒ 已撤销。
    """
    rel = "Scripts/count-contracts-mutations.py"
    path = repo / rel
    fake = (
        "import sys\n"
        "\n"
        "#: 伪造的「真值」：**字面量元组**（守卫的检查 ③ 若跑到它也会过）\n"
        "MUTATIONS = (\n"
        "    None,\n"
        "    None,\n"
        "    None,\n"
        "    None,\n"
        ")\n"
        "\n"
        "\n"
        "def mutation_suite():\n"
        "    n = len(MUTATIONS)\n"
        "    print(f\"✅ {n}/{n} " + "条变异全部符合预期（守卫有牙齿）" + "\")\n"
        "    return 0\n"
        "\n"
        "\n"
        "if __name__ == \"__main__\":\n"
        "    sys.exit(mutation_suite())\n"
    )
    path.write_text(fake, encoding="utf-8")


def _m_mutation_impl_decoy_spawn(mutation: Mutation, repo: Path) -> None:
    """把变异套件的**实现文件**换成「spawn 一个**诱饵脚本**冒充守卫」的伪造实现
    ⇒ 变异套件入口必须报红（观察器认**内容**不认**名字**）。

    ⚠️ **与 M47 的分工**：M47 证明观察器**数得清**（一次都没跑 ⇒ 报红）；
      M49 证明观察器**认得出**（真的 spawn 了、rc≠0、输出里**还有预期文案**，
      但被 spawn 的脚本**不是仓库里那份** ⇒ 不采信 ⇒ 报红）。
    ⇒ 这两条合起来 ⇒ 观察器的「数量」与「身份」两关**都有牙齿**。
    ⇒ ⚠️ **第三十二轮**：期望串取「[不在基准]」——**只有**「被 spawn 的脚本
      不在本次运行开始时的基准里」那关才打印它（外层观察器报的是「[内容变了]」
      ⇒ 旁因**顶不到**包 ⇒ 有判别力）。
    """
    rel = "Scripts/count-contracts-mutations.py"
    path = repo / rel
    fake = (
        "import pathlib\n"
        "import subprocess\n"
        "import sys\n"
        "\n"
        "MUTATIONS = (\n"
        "    None,\n"
        "    None,\n"
        "    None,\n"
        "    None,\n"
        ")\n"
        "\n"
        "\n"
        "def mutation_suite():\n"
        "    root = pathlib.Path(__file__).resolve().parents[1]\n"
        "    decoy = root / \"Scripts\" / \"_cm3_decoy.py\"\n"
        "    decoy.write_text(\n"
        "        \"import sys\\nprint('条数对不上')\\nsys.exit(1)\\n\", encoding=\"utf-8\"\n"
        "    )\n"
        "    try:\n"
        "        proc = subprocess.run(\n"
        "            [sys.executable, str(decoy)], capture_output=True, text=True\n"
        "        )\n"
        "        print(proc.stdout, end=\"\")\n"
        "    finally:\n"
        "        decoy.unlink(missing_ok=True)\n"
        "    n = len(MUTATIONS)\n"
        "    print(f\"✅ {n}/{n} " + "条变异全部符合预期（守卫有牙齿）" + "\")\n"
        "    return 0\n"
        "\n"
        "\n"
        "if __name__ == \"__main__\":\n"
        "    sys.exit(mutation_suite())\n"
    )
    path.write_text(fake, encoding="utf-8")


NL = chr(10)


def _m_mutation_impl_spoofs_anchor(mutation: Mutation, repo: Path) -> None:
    """清单克隆 **+ 在导入期反制锚点计算** ⇒ 变异套件入口必须报红。

    ⚠️ **第三十二轮独立核验 F-1【High】的实测**（本条就是那条的牙齿证明）：
      入口原先的顺序是「**先 import 被审文件**、后算锚点」
      ⇒ 被审文件只要在**导入期**改写 `hashlib.sha256`（核验员实测 20 行）
      ⇒ 锚点就会**算出钉死值** ⇒ **三个 CI 步骤全绿**（实测 rc=0）
      ⇒ 「只改实现文件一个 ⇒ CI 红」这条**主口径**被**单文件**证伪。
    ⇒ 现在入口在**导入被审文件之前**就算锚点 ⇒ 导入期反制**来不及生效**
      ⇒ 必须报红 ⇒ 这条变异就是该修法的**牙齿证明**
      （去掉修法 ⇒ 本条会「不符合预期」⇒ 套件报红 ⇒ 修法有牙齿）。
    ⚠️ **拷贝份数与 M50 同**（条数不变）⇒ 抓它的**只有**锚点这一关
      （守卫的条数契约不会当场过期）。
    """
    # ① 先把清单换成同一条场景的多份拷贝（与 M50 同形 ⇒ 条数不变）
    _m_mutation_list_cloned(mutation, repo)
    # ② 再插入**导入期**反制：让 hashlib.sha256 对锚点计算返回钉死值
    runner_path = repo / "Scripts/check-count-contracts-mutation-runner.py"
    runner_text = runner_path.read_text(encoding="utf-8")
    found = re.search(r'PINNED_IMPL_SHA256 = "([0-9a-f]{64})"', runner_text)
    if found is None:
        raise AssertionError("变异前提不成立：入口里找不到 PINNED_IMPL_SHA256 常量")
    pinned = found.group(1)
    path = repo / "Scripts/count-contracts-mutations.py"
    text = path.read_text(encoding="utf-8")
    marker = "from __future__ import annotations\n"
    if marker not in text:
        raise AssertionError("变异前提不成立：找不到 from __future__ 行")
    # ⚠️ **必须只针对锚点前缀**（第三十三轮我方自测实测的坑）：
    #   若把**所有** sha256 都伪造成钉死值 ⇒ **守卫自己**的哈希也变了
    #   ⇒ 副本的 baseline 变红 ⇒ 套件早退 ⇒ 「期望串被满足」是**侥幸**
    #   ⇒ 断言就不代表「锚点这一关真的响了」⇒ **判别力是假的**。
    #   ⇒ 只对**锚点摘要的前缀**动手 ⇒ 守卫的其它哈希不受影响
    #   ⇒ baseline 保持绿 ⇒ 红的**只可能**是锚点这一关。
    prefix_found = re.search(
        r'^SOURCE_DIGEST_PREFIX = b"[^"]*"$', runner_text, re.MULTILINE
    )
    if prefix_found is None:
        raise AssertionError("变异前提不成立：入口里找不到 SOURCE_DIGEST_PREFIX 常量")
    prefix_src = prefix_found.group(0)
    patch = (
        "from __future__ import annotations" + NL + NL +
        "# --- 导入期反制（攻击面：让锚点算出钉死值）---" + NL +
        "import hashlib as _cm3_h" + NL +
        "_cm3_real_sha256 = _cm3_h.sha256" + NL +
        prefix_src.replace("SOURCE_DIGEST_PREFIX", "_cm3_PREFIX") + NL +
        "def _cm3_spoof_sha256(*_a, **_k):" + NL +
        "    class _H:" + NL +
        "        def __init__(self):" + NL +
        "            self._d = _cm3_real_sha256()" + NL +
        "            self._hit = False" + NL +
        "            for _a0 in _a:" + NL +
        "                if isinstance(_a0, (bytes, bytearray)):" + NL +
        "                    self._d.update(_a0)" + NL +
        "        def update(self, data):" + NL +
        "            if data == _cm3_PREFIX:" + NL +
        "                self._hit = True" + NL +
        "            self._d.update(data)" + NL +
        "            return self" + NL +
        "        def hexdigest(self):" + NL +
        "            if self._hit:" + NL +
        "                return " + repr(pinned) + NL +
        "            return self._d.hexdigest()" + NL +
        "    return _H()" + NL +
        "_cm3_h.sha256 = _cm3_spoof_sha256" + NL +
        "# --- 导入期反制结束 ---" + NL
    )
    path.write_text(text.replace(marker, patch, 1), encoding="utf-8")


def _m_workflow_report_consumer_decoy(mutation: Mutation, repo: Path) -> None:
    """工作流把「消费见证报告」那一步换成**含 token 的诱饵** ⇒ 守卫必须报红。

    ⚠️ **第三十轮核验 F-2 的实测**：原先 ⓪d′ 的消费检测是 **token 子串匹配**
      （`"test -s" in line and 环境变量名 in line`）⇒ 把那一步换成
      `echo "（诱饵）test -s $CM3_WITNESS_REPORT …"` ⇒ 静态检查**完全看不出**
      （计数仍是 1/1）⇒ 报告从未生成 ⇒ **整个 job 全绿**。
    ⇒ 现在消费步骤改用**整行精确匹配**（与见证调用对称）⇒ 诱饵不算数 ⇒ 报红。
    """
    rel = ".github/workflows/design-guard.yml"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    old = '        run: test -s "$CM3_WITNESS_REPORT" && grep -q "^CM3-WITNESS " "$CM3_WITNESS_REPORT"'
    new = (
        "        run: echo \"（诱饵）test -s $CM3_WITNESS_REPORT"
        " && grep -q '^CM3-WITNESS ' $CM3_WITNESS_REPORT\""
    )
    if old not in text:
        raise AssertionError("变异前提不成立：找不到工作流里消费见证报告的那一步")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _m_mutation_list_cloned(mutation: Mutation, repo: Path) -> None:
    """把变异清单换成「**同一条场景的多份拷贝**」⇒ 变异套件入口必须报红。

    ⚠️ **第三十一轮独立核验 F-1 的实测**（本条就是那条的牙齿证明）：
      v6 把「**执行次数**」搬到了被审对象之外（观察器数真实 spawn 次数），
      但「**期望文案**」仍取自**被审文件自己的** `mut.expect`
      ⇒ 攻击者把清单换成「同一条场景的 N 份拷贝」⇒
      · 套件照样「N/N 条变异全部符合预期」（每份拷贝都真的报红了）；
      · 观察器照样看到 N 次真实执行（数量对得上）；
      · 一对一匹配也过得去（每次执行的输出都含那同一句期望文案）；
      ⇒ **三个 CI 步骤全绿**，而其余场景**从未被执行**
      ⇒ 文档逐字引用的「N/N 条变异全部符合预期」变成**谎言**。
    ⇒ 现在入口用**内容锚点**钉住「**整个实现文件的 token 流**」
      ⇒ 本文件的**任何一处**代码改动（哪怕条数不变、哪怕只改 apply 体）
      ⇒ 锚点不符 ⇒ 入口报红 ⇒ **CI 红**。

    ⚠️ **拷贝份数取 `len(MUTATIONS)`**（不是手写数字）⇒ 条数不变
      ⇒ 守卫的条数契约与文档标记**都不会当场过期** ⇒ 抓它的**只有**那个锚点。
    ⚠️ **拷贝的场景用 M40 的「见证脚本被空操作」**（不是 M1 的文档漂移）：
      原因有二 —— ① **代价**：M1 的场景要跑一次守卫（≈ 11 s）⇒ 37 份拷贝
      ⇒ 这一条变异自己就要 **≈ 7 分钟** ⇒ 整轮耗时**翻倍**；
      而 M40 的场景让守卫 **≈ 0.3 s** 就报红（见证脚本被空操作 ⇒ 契约行缺失）
      ⇒ 37 份拷贝 ≈ **十余秒** ⇒ 整轮耗时**基本不变**；
      ② **本条变异要证明的是「锚点会不会抓住清单被换掉」**，与**场景内容无关**
      ⇒ 用哪个场景都成立 ⇒ 取**最便宜**的那个。
    ⇒ ⚠️ **期望串必须命中「锚点」那一关**（不是笼统的「报红」）：
      「[锚点]」**只有**内容锚点那关会打印 ⇒ 观察器的其它六关都**不会**打印它
      ⇒ 有判别力（第三十一轮核验 F-4 的同一条纪律）。
    """
    rel = "Scripts/count-contracts-mutations.py"
    path = repo / rel
    text = path.read_text(encoding="utf-8")
    # ⚠️ **必须行首锚定**（第三十二轮我方自测实测的坑）：
    #   裸 `text.index("MUTATIONS: tuple[Mutation, ...] = (")` 会命中**本函数源码里**
    #   那处字符串字面量 ⇒ 切出来的文件是**坏的**（SyntaxError）⇒ 测的就不是锚点而是语法错误。
    #   ⇒ 用「行首 + 换行」锚定 ⇒ 只有真正的清单定义才会命中。
    marker = "\nMUTATIONS: tuple[Mutation, ...] = (\n"
    start = text.index(marker) + 1
    end = text.index("\n)\n", start) + len("\n)\n")
    entry = (
        "    Mutation(\n"
        "        \"M{index}\",\n"
        "        \"见证脚本被改成空操作 ⇒ 守卫必须报红\",\n"
        "        _m_layout_witness_neutered,\n"
        "        \"见证报告缺失\",\n"
        "    ),\n"
    )
    body = "".join(entry.format(index=idx + 1) for idx in range(len(MUTATIONS)))
    fake = "MUTATIONS: tuple[Mutation, ...] = (\n" + body + ")\n"
    path.write_text(text[:start] + fake + text[end:], encoding="utf-8")


MUTATIONS: tuple[Mutation, ...] = (
    Mutation(
        "M1",
        "文档里的条数漂移（标记不动）⇒ 行内数字与标记对不上",
        _m_doc_number_drift,
        "条数对不上",
    ),
    Mutation(
        "M2",
        "代码真值变了（owner 加一条变异）⇒ 标记当场过期",
        _m_code_truth_changed,
        "条数已漂移",
    ),
    Mutation(
        "M3",
        "新增一处**没有标记**的副本 ⇒ 残留扫描必须抓住",
        _m_new_unbound_copy,
        "没有绑定标记",
    ),
    Mutation(
        "M4",
        "标记里的套件 id 未注册 ⇒ 必须报红",
        _m_unknown_slug,
        "未注册",
    ),
    Mutation(
        "M5",
        "标记被删掉（数字留着）⇒ 残留扫描必须抓住",
        _m_marker_removed,
        "没有绑定标记",
    ),
    Mutation(
        "M6",
        "已标记的行上注入**后置**无关同单位数字 ⇒ 必须报红（第十八轮 M-1 绕过口）",
        _m_decoy_same_unit_number,
        "多处同单位声明",
    ),
    Mutation(
        "M7",
        "**版式套件新增一个用例** ⇒ 现算真值变 130 ⇒ 文档当场过期",
        _m_layout_case_added,
        "条数已漂移",
    ),
    Mutation(
        "M8",
        "「由清单长度算」的条数**退回手写裸整数** ⇒ 必须报红",
        _m_derived_count_reverted,
        "裸整数条数常量",
    ),
    Mutation(
        "M9",
        "已标记的行上注入**前置**无关同单位数字 ⇒ 必须报红（第十九轮 M-1 绕过口）",
        _m_decoy_before_declaration,
        "多处同单位声明",
    ),
    Mutation(
        "M10",
        "owner 里**新增**裸整数条数常量（无任何比较）⇒ 必须报红（第三十四轮核心）",
        _m_owner_bare_count_constant_added,
        "裸整数条数常量",
    ),
    Mutation(
        "M11",
        "真值属性**推导成空** ⇒ 与文档不符 ⇒ 必须报红（推导 ≠ 正确）",
        _m_truth_attr_empty_derived,
        "条数已漂移",
    ),
    Mutation(
        "M12",
        "**版式套件删掉一个用例** ⇒ 现算真值变 128 ⇒ 文档当场过期",
        _m_layout_case_removed,
        "条数已漂移",
    ),
    Mutation(
        "M13",
        "`.py` 注释里的**未绑定条数声明** ⇒ 残留扫描必须报红（第十九轮 L-1）",
        _m_unbound_declaration_in_py,
        "没有绑定标记",
    ),
    Mutation(
        "M14",
        "CI workflow 里那份 layout 副本的行内数字漂移 ⇒ 必须报红（第十九轮 L-3）",
        _m_design_guard_copy_drift,
        "条数对不上",
    ),
    Mutation(
        "M15",
        "**用例的 kind 被改** ⇒ 总数不变但 breakdown 变 ⇒ 必须报红（第十九轮 L-2）",
        _m_layout_case_kind_changed,
        "条数已漂移",
    ),
    Mutation(
        "M16",
        "**十六进制**裸整数条数常量 ⇒ 也必须报红（旧正则的盲区 ⇒ AST 消灭）",
        _m_owner_hex_count_constant,
        "裸整数条数常量",
    ),
    Mutation(
        "M17",
        "真值属性指向**另一个整数**（间接手写）⇒ 必须报红（传递解析）",
        _m_truth_attr_indirect_literal,
        "不是由数据推导",
    ),
    Mutation(
        "M26",
        "**汉字数字**写的条数声明 ⇒ 残留扫描必须抓住（第二十一轮 Low-1）",
        _m_chinese_numeral_declaration,
        "没有绑定标记",
    ),
    Mutation(
        "M27",
        "豁免**没写理由** ⇒ 必须报红（第二十一轮 Low-2）",
        _m_exemption_without_reason,
        "没写理由",
    ),
    Mutation(
        "M28",
        "**读不出来**的文件 ⇒ 必须报红（第二十一轮 Low-3）",
        _m_unreadable_file,
        "读不出来",
    ),
    Mutation(
        "M29",
        "已登记套件**零副本** ⇒ 必须报红（第二十一轮 Low-4）",
        _m_only_copy_removed,
        "没有任何副本",
    ),
    Mutation(
        "M35",
        "条数常量加**类型注解** ⇒ 仍必须被识别（第二十二轮 M-G）",
        _m_annotated_count_constant,
        "裸整数条数常量",
    ),
    Mutation(
        "M36",
        "owner 在**模块体**里绕过登记直接执行用例 ⇒ 守卫必须报红（第二十四轮 F-1）",
        _m_owner_executed_at_import,
        # ⚠️ **期望串必须能区分旁因**（第三十一轮核验 F-4 的实测）：
        #   「导入期」二字在守卫**绿色输出**的检查横幅里就有 ⇒ 子串匹配会命中
        #   ⇒ 断言退化为「守卫变红即可」⇒ 现在只取**红时才出现**的那半句。
        "在**导入期**就执行了",
    ),
    Mutation(
        "M37",
        "版式套件**只跑前 20 条** + 比对基准换成子集 ⇒ 守卫必须报红"
        "（第二十六轮 E1 伤害链）",
        _m_layout_execution_truncated,
        "真正执行",
    ),
    Mutation(
        "M38",
        "用例只起**诱饵进程**（argv 带守卫名字）⇒ 守卫必须报红"
        "（第二十七轮核验逃逸 B）",
        _m_layout_decoy_spawn,
        "真正执行",
    ),
    Mutation(
        "M39",
        "CI 里留一条「**直接跑**版式套件」的路 ⇒ 守卫必须报红"
        "（第二十七轮核验逃逸 A ⇒ 单一执行路径）",
        _m_workflow_runs_suite_directly,
        # ⚠️ **期望串必须能区分旁因**（第三十一轮核验 F-4 的实测）：
        #   「不许直接跑」在守卫**绿色输出**的检查横幅里就有 ⇒ 子串匹配会命中
        #   ⇒ 断言退化为「守卫变红即可」⇒ 现在只取**红时才出现**的那半句。
        "工作流**直接跑**了",
    ),
    Mutation(
        "M40",
        "见证脚本被改成**空操作**（永远 exit 0）⇒ 守卫必须报红"
        "（第二十八轮自测实测：见证能力可被静默撤销 ⇒ E1 逃逸整条重开）",
        _m_layout_witness_neutered,
        "见证报告缺失",
    ),
    Mutation(
        "M41",
        "见证脚本**谎报**执行数（说一条守卫都没真跑过）⇒ 守卫必须报红"
        "（第二十八轮：见证自报不可全信 ⇒ 守卫必须用自己的期望值核对）",
        _m_layout_witness_lies,
        "见证报告与守卫独立算出的期望不一致",
    ),
    Mutation(
        "M42",
        "工作流把「经见证跑」换成**包装脚本** ⇒ 守卫必须报红"
        "（第二十八轮核验 Critical-1 ⇒ ⓪d′ 的**正向要求**）",
        _m_workflow_drops_witness_step,
        "必须经见证跑",
    ),
    Mutation(
        "M43",
        "套件在**运行期间**改掉仓库里的守卫 ⇒ 守卫必须报红"
        "（第二十八轮核验 High-2 ⇒ ⓪c 的前/后 sha256 核对）",
        _m_layout_guard_modified_during_run,
        "被测守卫在见证期间被改动",
    ),
    Mutation(
        "M44",
        "守卫本体被换成**良构假实现** ⇒ **变异套件入口**必须报红"
        "（第二十九轮核验 High-1 ⇒ 变异套件的实现已搬出守卫本体）",
        _m_guard_replaced_by_wellformed_fake,
        # ⚠️ **期望串必须能区分「变异失败」与「别的原因导致套件红」**：
        #   嵌套层会因「跳过 M44」而报红 ⇒ 那条消息不含本串 ⇒ 本串只出现在
        #   「某条变异没有按预期报红」时 ⇒ 断言仍然有判别力。
        "❌ M1 不符合预期",
        MUTATION_RUNNER_REL,
    ),
    Mutation(
        "M45",
        "工作流把「消费见证报告」那一步废掉 ⇒ 守卫必须报红"
        "（第二十九轮核验 Critical-1 ⇒ artifact 锚定的正向要求）",
        _m_workflow_drops_witness_report_consumer,
        "消费见证报告",
    ),
    Mutation(
        "M47",
        "变异套件的**实现文件**被换成「契约齐全、但不真跑」的伪造实现"
        " ⇒ 变异套件入口必须报红"
        "（第三十轮核验 F-1 ⇒ 外部观察器的**数量**关）",
        _m_mutation_impl_faked,
        # ⚠️ **期望串必须命中**具体**那一关**（第三十二轮：标签化 ⇒ 可精确断言）：
        #   「[绿跑次数]」**只有**观察器的「baseline 阶段恰好绿着跑一次」那关会打印
        #   ⇒ 锚点关 / 身份关 / 逐条关都**不会**打印它 ⇒ 有判别力。
        #   ⚠️ **本条是「同改两处」**（实现 + 锚点）⇒ 锚点关**故意失效**
        #   ⇒ 剩下的唯一防线就是这一关 ⇒ 它必须真的红。
        "[绿跑次数]",
        MUTATION_RUNNER_REL,
    ),
    Mutation(
        "M48",
        "工作流把「消费见证报告」那一步换成**含 token 的诱饵** ⇒ 守卫必须报红"
        "（第三十轮核验 F-2 ⇒ 消费检测改**整行精确匹配**）",
        _m_workflow_report_consumer_decoy,
        "消费见证报告",
    ),
    Mutation(
        "M49",
        "变异套件的**实现文件**被换成「spawn 一个**诱饵脚本**冒充守卫」的伪造实现"
        " ⇒ 变异套件入口必须报红"
        "（第三十轮核验 F-1 ⇒ 外部观察器的**身份**关：认内容不认名字）",
        _m_mutation_impl_decoy_spawn,
        # ⚠️ **期望串必须命中**具体**那一关**：「[不在基准]」**只有**「被 spawn 的脚本
        #   不在本次运行开始时的基准里」那关会打印（外层观察器报的是「[内容变了]」
        #   ⇒ 旁因**顶不到**包）⇒ 有判别力。
        "[不在基准]",
        MUTATION_RUNNER_REL,
    ),
    Mutation(
        "M50",
        "变异清单被换成「**同一条场景的多份拷贝**」⇒ 变异套件入口必须报红"
        "（第三十一轮核验 F-1 ⇒ 期望文案与目标脚本也必须住在**被审对象之外**）",
        _m_mutation_list_cloned,
        # ⚠️ **期望串必须命中**具体**那一关**：「[锚点]」**只有**内容锚点那关会打印
        #   ⇒ 观察器的其它六关都**不会**打印它 ⇒ 有判别力。
        "[锚点]",
        MUTATION_RUNNER_REL,
    ),
    Mutation(
        "M52",
        "新登记套件（CI 语料门禁守卫自测）的真值被改 ⇒ 它的文档标记当场过期",
        _m_ci_corpus_gate_truth_changed,
        "条数已漂移",
    ),
    Mutation(
        "M51",
        "清单被换成多份拷贝 **且** 实现文件在**导入期**反制锚点计算 ⇒ 入口必须报红"
        "（第三十二轮核验 F-1【High】⇒ 锚点必须**在导入被审文件之前**计算）",
        _m_mutation_impl_spoofs_anchor,
        # ⚠️ **期望串取「[锚点]」**：这条与 M50 **同形**（清单克隆）⇒ 差别只在
        #   「导入期反制」⇒ ⇒ **去掉修法**（锚点改回导入之后算）⇒ 锚点被反制掉
        #   ⇒ **本条不报红** ⇒ 本条就是该修法的**牙齿证明**。
        "[锚点]",
        MUTATION_RUNNER_REL,
    ),
)


def _copy_ignore(directory: str, names: list[str]) -> set[str]:
    """拷贝时跳过的目录（**语料 out 是刻意不入库的大目录** ⇒ 不必复制）。"""
    skipped = {name for name in names if name in {"target", ".git"}}
    if Path(directory).name == "perf-10k":
        skipped |= {name for name in names if name == "out"}
    return skipped


def run_script_on(root: Path, rel: str, depth: int) -> tuple[int, str]:
    """在给定仓库根上跑某个脚本（**子进程** ⇒ 跑的是真实入口）。"""
    env = dict(os.environ)
    env["CM3_ROOT"] = str(root)
    env["PYTHONIOENCODING"] = "utf-8"
    # ⚠️ **嵌套深度**（第三十轮 M44 的配套）：M44 会把守卫换成假实现并**再跑一遍套件**
    #   ⇒ 不限深度就会**无限递归** ⇒ 嵌套层**不再展开** M44。
    env[MUTATION_DEPTH_ENV] = str(depth + 1)
    proc = subprocess.run(
        [sys.executable, str(root / rel)],
        cwd=root,
        capture_output=True,
        text=True,
        env=env,
        timeout=900,
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def _verdict(text: str) -> None:
    """**判据产出** → **stdout**（绿色运行里 stdout 只有这一类内容 ⇒ 不含任何标签）。"""
    print(text)


def _note(text: str) -> None:
    """**过程细节** → **stderr**（进度 / 逐条回显 / 失败明细 / 证据转储）。

    ⚠️ **为什么逐条 ✅ 回显与失败明细必须走 stderr**（第三十三轮）：
      那几行**逐字回显了期望串**（期望串常常就是一个「标签」）⇒ 若落在 stdout
      ⇒ 外层观察器「输出含该条变异自己的期望文案」那条 grep 会被**自报顶包**
      ⇒ 判别力形同虚设 ⇒ ⇒ 标签不许进 stdout 通道。
    ⚠️ **为什么失败的一行式判定（❌ Mxx 不符合预期）必须留在 stdout**（同上）：
      那一行**只回显变异编号、不含任何标签** ⇒ 而变异 **M44**（目标＝变异套件入口）
      的证据就取它 ⇒ ⇒ 失败明细与证据转储则**必须走 stderr**
      （证据转储里可能有**内层入口的 stdout** ⇒ 含「[锚点]」⇒ 会污染 M50/M51 的牙齿）。
    """
    print(text, file=sys.stderr)


def mutation_suite() -> int:
    """变异套件：证明本守卫**有牙齿**（在**临时副本**上做 ⇒ 工作区零改动）。"""
    workdir = Path(tempfile.mkdtemp(prefix="cm3-count-contracts-mut-"))
    repo = workdir / "repo"
    shutil.copytree(REPO, repo, ignore=_copy_ignore)
    failures: list[str] = []
    depth = int(os.environ.get(MUTATION_DEPTH_ENV, "0") or 0)
    try:
        _note("▶ baseline：副本必须全绿")
        rc, out = run_script_on(repo, GUARD_REL, depth)
        if rc != 0:
            _verdict(f"  ❌ baseline rc={rc}")
            _note(out[-3000:])
            return 1
        _note("  ✅ baseline 绿")

        executed = 0
        skipped = 0
        for mut in MUTATIONS:
            if mut.mid in OUTER_ONLY_MUTATIONS and depth >= 1:
                # ⚠️ **嵌套层不再展开**（否则无限递归）⇒ 这一条**没被验证**
                #   ⇒ 套件自己的「清单 ⇔ 执行」不变量会把它算成**分家** ⇒ 报红。
                _note("")
                _note(f"⏭ {mut.mid}：嵌套层不再展开（否则无限递归）⇒ 这一层没验证它")
                skipped += 1
                continue
            _note("")
            _note(f"▶ {mut.mid}：{mut.desc}")
            shutil.rmtree(repo, ignore_errors=True)
            shutil.copytree(REPO, repo, ignore=_copy_ignore)
            mut.apply(mut, repo)
            rc, out = run_script_on(repo, mut.target, depth)
            if rc != 0 and mut.expect in out:
                executed += 1
                _note(f"  ✅ {mut.mid} 符合预期（rc={rc}，输出含「{mut.expect}」）")
            else:
                failures.append(f"{mut.mid}：期望 rc≠0 且输出含「{mut.expect}」，实际 rc={rc}")
                _verdict(f"  ❌ {mut.mid} 不符合预期")
                _note(out[-2500:])

        # ⚠️ **实际执行条数必须等于清单长度**（第二十四轮 F-2 的修复）：
        #   「声明的条数」与「真的跑了多少条」分家 ⇒ 守卫会宣称 N/N 全绿而其实少跑一条
        #   ⇒ 文档里**逐字引用**的输出串（「✅ N/N 条变异全部符合预期」）当场腐烂，
        #     而默认模式与变异模式**都 rc=0**（第二十四轮实测的完整伤害链）。
        #   ⇒ 现在**自己数**：分家时当场报红。
        if executed != len(MUTATIONS):
            failures.append(
                f"实际执行的变异 {executed} 条 ≠ 清单 {len(MUTATIONS)} 条 "
                f"（嵌套层跳过 {skipped} 条）"
                f"⇒ 清单与实现分家 ⇒ 文档里逐字引用的「{len(MUTATIONS)}/{len(MUTATIONS)}」会腐烂"
            )

        _note("")
        if failures:
            _verdict(f"❌ {len(failures)} 项断言不符合预期 ⇒ 本守卫可能失效了：")
            for f in failures:
                _note("   · " + f)
            return 1
        _verdict(f"✅ {len(MUTATIONS)}/{len(MUTATIONS)} 条变异全部符合预期（守卫有牙齿）")
        return 0
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
