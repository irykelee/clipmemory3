#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cap_test —— 2.x 捕获路径实测：密文长度是否随明文长度等比增长
#
# 用途（G0-1 第 6 项 / 捕获路径）：
#   写入两段**已知 UTF-8 字节长度**的内容 ⇒ 看 2.x 是否捕获（条目数 +1）、
#   密文（base64）长度是否随明文长度**等比增长** ⇒ 证明「没吞字、没截断」。
# 用法：python3 cap_test.py
# 依赖：macOS；2.x（ClipMemory.app）**正在运行**；读 ~/Library/Preferences/com.clipmemory.app.plist
# 副作用：⚠️ **会写剪贴板**（pbcopy 两次）⇒ 会短暂覆盖用户剪贴板。
#   ⇒ 跑之前先记下用户剪贴板内容，跑完再恢复。
#   ⇒ 只**读**2.x 的偏好文件，不写。
# ⚠️ 读出来的条目内容是**用户数据** ⇒ 只在本地终端看，不要入库、不要贴进 issue。
"""
import base64, json, plistlib, subprocess, sys, time, os

PREFS = os.path.expanduser("~/Library/Preferences/com.clipmemory.app.plist")

def read_items():
    with open(PREFS, "rb") as f:
        pl = plistlib.load(f)
    raw = pl.get("ClipboardItems")
    if raw is None: return []
    if isinstance(raw, str): raw = raw.encode()
    return json.loads(raw.decode("utf-8"))

def set_clip(s):
    p = subprocess.run(["pbcopy"], input=s.encode("utf-8"), capture_output=True)
    return p.returncode == 0

CASES = [
    ("A", "G0-1-CAP-A-" + "中" * 3 + "-测试"),
    ("B", "G0-1-CAP-B-" + "文" * 11 + "-測試"),
]
print(f"{'用例':4s} {'明文字节':>8s} {'密文b64长':>9s} {'条目数':>6s} {'Δ条目':>5s} {'Δ密文':>7s} {'理论Δ':>7s}  判定")
before = read_items()
n0 = len(before)
print(f"（起始条目数 = {n0}）")
last_b64 = None
for name, text in CASES:
    ok = set_clip(text)
    # ⚠️⚠️ **写入失败必须立刻停**（2026-11-16 第九轮核验 Low-4）：
    #   原先 `ok = set_clip(text)` 的返回值**被丢弃** ⇒ `pbcopy` 失败时脚本继续跑，
    #   判据打出「未捕获」而**全程退出码 0** ⇒ 调用方分不清
    #   「App 真的没捕获」与「**根本没写上剪贴板**」⇒ 判据**不可证伪**。
    if not ok:
        print(f"{name}: ❌ pbcopy 写入剪贴板失败 ⇒ 本项不可判定（没写进去，不是 App 没捕获）",
              file=sys.stderr)
        sys.exit(1)
    time.sleep(3.0)          # 等 App 的 pasteboard 轮询捕获
    items = read_items()
    n = len(items)
    newest = items[0] if items else {}
    content = newest.get("content", "") or ""
    b64len = len(content)
    d_items = n - n0
    d_b64 = (b64len - last_b64) if last_b64 is not None else None
    # 理论增量：AES-GCM 无 padding ⇒ 密文字节 = 明文字节；base64 长度按 3 字节一组
    plain_bytes = len(text.encode("utf-8"))
    if d_b64 is not None:
        exp = (base64.b64encode(b"x"*plain_bytes).__len__() - base64.b64encode(b"").__len__())
        verdict = "OK" if d_items == 1 and d_b64 == exp else ("条目+1 但密文Δ不符" if d_items==1 else "未捕获")
    else:
        exp = "-"
        verdict = "OK" if d_items == 1 else "未捕获"
    print(f"{name:4s} {plain_bytes:8d} {b64len:9d} {n:6d} {d_items:5d} {str(d_b64):>7s} {str(exp):>7s}  {verdict}")
    print(f"      type={newest.get('type')}  ts={newest.get('timestamp')}  app={newest.get('appBundleID')}  hash={'有' if newest.get('contentHash') else '无'}")
    n0 = n
    last_b64 = b64len
