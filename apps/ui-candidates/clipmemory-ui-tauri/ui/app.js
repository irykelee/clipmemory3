// Tauri 候选的浏览器侧接线。
//
// ⚠️ **渲染逻辑不在这里**（在 render.js）⇒ 本文件只负责「取视图 / 送事件 / 挂载」。
//
// ⚠️ **第三十六轮新增**：
//   · **IME**：`compositionstart` / `compositionend` ⇒ 组合中的文字**不进搜索**
//     （组合态期间 keydown 会被 IME 吃掉 ⇒ 只有 compositionend 才是定稿）
//   · **窗口化**：滚动条位置 → `set_window_offset` ⇒ 10K 语料下 DOM 里只有窗口大小的行
//   · **减少动态效果**：`data-reduce-motion` ⇒ CSS 关掉所有过渡

import { buildTree, treeToHtml } from "./render.js";

const root = document.getElementById("root");
// ⚠️ **第三十八轮（C 项）**：卡片**步距**（卡宽 200 + flex gap 8）
//   ⇒ 滚动换算必须用**步距**：用卡宽会每张卡差 8px（两个候选同口径 ⇒ 与 Slint 候选一致）
// ⚠️ **这个前提是实测出来的，不是想当然**（第三十八轮 F-1）：
//   `<button>` 的 min-width 默认是 auto ⇒ used width 被 **min-content** 顶起
//   ⇒ 实测卡宽 284.67px、步距不均匀 ⇒ flex-basis: 200px **根本没生效**
//   ⇒ 已由 app.css 的 `.memory-tile { min-width: 0 }` 修掉
//   ⇒ 修后实测：卡宽 200px、步距 208px 均匀 ⇒ 本常量才与实测一致
const ITEM_PITCH = 208;

function invoke(command, args) {
    return window.__TAURI__.core.invoke(command, args);
}

let currentView = null;

async function refresh() {
    const json = await invoke("get_view");
    const view = JSON.parse(json);
    currentView = view;
    root.innerHTML = treeToHtml(buildTree(view));
    const input = root.querySelector('[data-role="query"]');
    if (input && document.activeElement !== input) {
        input.value = view.query;
    }
    const strip = root.querySelector('[data-role="strip"]');
    if (strip) {
        strip.scrollLeft = view.windowOffset * ITEM_PITCH;
    }
}

async function applyEvent(name) {
    await invoke("apply_event", { name });
    await refresh();
}

async function boot() {
    // ⚠️ 令牌由 Rust 侧从 design/tokens.css 解析后注入
    //   ⇒ 前端**不需要**自带任何颜色。
    const css = await invoke("tokens_css");
    const style = document.createElement("style");
    style.id = "cm3-tokens";
    style.textContent = css;
    document.head.appendChild(style);

    const meta = await invoke("render_meta");
    document.documentElement.dataset.theme = meta.theme;
    document.documentElement.dataset.reduceMotion = meta.reduceMotion ? "1" : "0";
    document.documentElement.style.setProperty("--cm3-font-scale", String(meta.fontScale));

    // ⚠️ **监听必须先挂上，再首次渲染**
    //   （第一版是先 §await refresh()§ 再挂监听 ⇒ 首次渲染到监听就绪之间
    //     **有一段输入被吞掉的窗口** ⇒ 自动化测试恰好撞上 ⇒ IME 事件没人接）
    // ⇒ 现在：先挂监听，后渲染 ⇒ 没有任何「输入丢失窗口」。

    // —— IME：组合态期间**不把文字当定稿** ——
    // ⚠️ **必须用捕获阶段**（§capture: true§）：
    //   CompositionEvent **默认不冒泡** ⇒ 只挂在 §document§ 的冒泡监听会漏掉
    //   ⇒ 而 §compositionend§ 才是「定稿」的那一下（漏了 = 组合态文字永远进不了搜索）
    let composing = false;
    document.addEventListener(
        "compositionstart",
        () => {
            composing = true;
        },
        true,
    );
    document.addEventListener(
        "compositionend",
        async (event) => {
            composing = false;
            await invoke("set_query", { text: String(event.data || "") });
            await refresh();
        },
        true,
    );

    document.addEventListener("input", async (event) => {
        if (composing) {
            return;
        }
        if (event.target && event.target.matches('[data-role="query"]')) {
            await invoke("set_query", { text: String(event.target.value || "") });
            await refresh();
        }
    });

    document.addEventListener("keydown", async (event) => {
        if (composing) {
            return;
        }
        const name = keyName(event);
        if (!name) {
            return;
        }
        event.preventDefault();
        await applyEvent(name);
    });

    // —— 滚动 → 改窗口起点（**虚拟化的驱动**）——
    document.addEventListener("scroll", async (event) => {
        const strip = event.target;
        if (!strip || !strip.matches || !strip.matches('[data-role="strip"]')) {
            return;
        }
        const offset = Math.round(strip.scrollLeft / ITEM_PITCH);
        if (!currentView || offset === currentView.windowOffset) {
            return;
        }
        await invoke("set_window_offset", { offset });
        await refresh();
    }, { passive: true });

    // —— 最后才做首次渲染（**监听已就绪**）——
    await refresh();
}

function keyName(event) {
    if (event.key === "ArrowLeft") {
        return "Left";
    }
    if (event.key === "ArrowRight") {
        return "Right";
    }
    if (event.key === "ArrowUp") {
        return "Up";
    }
    if (event.key === "ArrowDown") {
        return "Down";
    }
    if (event.key === "Enter") {
        return "Enter";
    }
    if (event.key === " ") {
        return "Space";
    }
    if (event.key === "Escape") {
        return "Escape";
    }
    if (event.key === "Backspace") {
        return "Backspace";
    }
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        return "CmdK";
    }
    // ⚠️ **可打印字符不拦**（交给原生 input）
    //   ⇒ 否则「键入」与「输入框变化」会各走一遍 ⇒ 搜索词会重复。
    return null;
}

boot();
