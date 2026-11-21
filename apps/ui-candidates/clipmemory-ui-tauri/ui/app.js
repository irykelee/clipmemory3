// Tauri 候选的浏览器侧接线。
//
// ⚠️ **渲染逻辑不在这里**（在 render.js）⇒ 本文件只负责「取视图 / 送事件 / 挂载」。

import { buildTree, treeToHtml } from "./render.js";

const root = document.getElementById("root");

function invoke(command, args) {
    return window.__TAURI__.core.invoke(command, args);
}

async function refresh() {
    const json = await invoke("get_view");
    const view = JSON.parse(json);
    root.innerHTML = treeToHtml(buildTree(view));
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

    await refresh();

    document.addEventListener("keydown", (event) => {
        const name = keyName(event);
        if (!name) {
            return;
        }
        event.preventDefault();
        applyEvent(name);
    });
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
    if (event.key.length === 1) {
        return "Char:" + event.key;
    }
    return null;
}

boot();
