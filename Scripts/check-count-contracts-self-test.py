#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""条数契约守卫的**自测**入口（**独立文件** ⇒ 守卫本体被改坏时本步仍会报红）。

⚠️ **第三十轮（第二十九轮独立核验 High-1 的修法）**：本入口**不再调用守卫本体的
  `self_test()`** ⇒ 把守卫本体换成**良构假实现**（一份假的断言清单 + 一个假的
  `self_test()`）⇒ **只改 1 个文件** ⇒ 本步**照样报红**：
  ① 守卫本体里**没有断言清单** ⇒ 本步响亮失败；
  ② 断言清单里塞的是**不可调用**的占位对象 ⇒ 执行时抛异常 ⇒ 本步响亮失败。
⇒ 换句话说：**判定逻辑住在入口这一侧**，守卫本体只提供「被测的解析与判定函数」
  ⇒ 守卫本体的**自报**（它说自己过了多少）**不被采信**。

⚠️ **为什么必须独立成一个文件**（第二十八轮独立核验 High-3）：
  原先守卫的「默认模式 / 自测 / 变异套件」三种入口**在同一个文件里**
  ⇒ 把那个文件替换成 `sys.exit(0)` ⇒ **三个 CI 步骤一起变成空操作**，
  而**没有任何其它门禁发现**（实测：全仓只有它自己引用 `cm3-count` 标记）。
  ⇒ 现在自测与变异套件各住在**自己的文件**里 ⇒
  本步**导入守卫本体**并**自己执行它的断言清单** ⇒ 本体被改坏时：
  ① **导入失败**（含 `SystemExit`）⇒ 本步**响亮失败**；
  ② 断言清单缺失 / 不可调用 / 断言不成立 ⇒ 本步**响亮失败**。

用法：
    python3 Scripts/check-count-contracts-self-test.py

退出码：0 = 自测全过；非 0 = 自测失败，或**守卫本体不可用**（一律响亮失败）。
"""
from __future__ import annotations

import importlib.util
import pathlib
import sys

GUARD_REL = "Scripts/check-count-contracts.py"


def load_guard():
    """导入守卫本体（**失败一律响亮** ⇒ 绝不允许「静默跳过」）。"""
    path = pathlib.Path(__file__).resolve().parents[1] / GUARD_REL
    spec = importlib.util.spec_from_file_location("cm3_count_contracts", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载：{GUARD_REL}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["cm3_count_contracts"] = module
    # ⚠️ **必须连 `SystemExit` 一起抓**：守卫本体被换成 `sys.exit(0)` 时，
    #   导入期就会抛 `SystemExit` ⇒ 若不抓，本步会「看起来成功」。
    spec.loader.exec_module(module)
    return module


def run_self_test(guard) -> tuple[int, str]:
    """执行守卫本体的断言清单（**判定逻辑住在本入口** ⇒ 不采信守卫的自报）。"""
    specs = getattr(guard, "SELF_TEST_SPECS", None)
    if not isinstance(specs, (list, tuple)) or len(specs) == 0:
        return 1, (
            "❌ 守卫本体里读不到断言清单（SELF_TEST_SPECS）⇒ 自测无法执行 ⇒ 报红\n"
            "   ⇒ 守卫本体被换成**良构假实现**时，这里必须当场报红\n"
            "   ⇒ 这一步**不能**被跳过\n"
        )
    failures: list[str] = []
    for index, spec in enumerate(specs):
        try:
            label, cond = spec
        except (TypeError, ValueError) as exc:  # noqa: BLE001 —— 清单格式不对 ⇒ 失败
            failures.append(f"第 {index + 1} 条断言清单格式不对（{exc!r}）")
            continue
        try:
            ok = bool(cond())
        except Exception as exc:  # noqa: BLE001 —— 自测里任何异常都算失败
            ok = False
            failures.append(f"{label}：断言执行抛异常 ⇒ {exc!r}")
            continue
        if not ok:
            failures.append(str(label))
    checked = len(specs)
    expected = getattr(guard, "COUNT_CONTRACTS_SELF_TEST_COUNT", None)
    if expected != checked:
        failures.append(
            f"断言条数（{checked}）与守卫本体的真值常量"
            f"（{expected}）不符 ⇒ 请同步更新"
        )
    if failures:
        lines = ["❌ 本守卫自测失败 —— 不得给出「通过」结论："]
        lines.extend("   · " + item for item in failures)
        return 1, "\n".join(lines) + "\n"
    return 0, f"✅ 本守卫自测通过（{checked} 组断言全部按预期）\n"


def main() -> int:
    try:
        guard = load_guard()
    except (Exception, SystemExit) as exc:  # noqa: BLE001 —— 本体不可用 ⇒ 响亮失败
        print(f"❌ 守卫本体不可用（{GUARD_REL}）：{exc!r}")
        print("   ⇒ 这一步**不能**被跳过：守卫本体被改坏时必须当场报红")
        return 1

    rc, output = run_self_test(guard)
    print(output, end="" if output.endswith("\n") else "\n")
    return rc


if __name__ == "__main__":
    sys.exit(main())
