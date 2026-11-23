// Tauri 候选的**渲染层**（纯函数：视图 → DOM 树）。
//
// ⚠️ **本文件是「候选自己的实现」** ⇒ 两个候选的渲染差异就在这里
//   ⇒ 规范化文本从**这棵树**里导出（不是从视图直接抄）⇒ 比对才有判别力。
//
// ⚠️ **零依赖、零 npm**：Tauri 2 的 webview 直接吃静态文件。
//
// ⚠️ **第三十六轮起：窗口化 + 可访问性语义**
//   · 行只渲染**窗口内**的条目（视图里就只给了窗口内的行）
//   · 每行带 `data-index`（**全量可见列表里的下标**）⇒ 窗口位置一眼可见
//   · 列表容器 `role="listbox"` / 每行 `role="option"` + `aria-selected`
//     ⇒ **屏幕阅读器的基础路径**（硬门 3）

export function buildTree(view) {
    const locked = view.locked === true;
    const rows = view.rows.map((row) => ({
        tag: "button",
        attrs: {
            class: "memory-tile",
            "data-role": "row",
            "data-index": String(row.index),
            "data-id": row.id,
            "data-kind": row.kind,
            "data-selected": row.selected ? "1" : "0",
            role: "option",
            "aria-selected": row.selected ? "true" : "false",
            "aria-label": row.kind + " " + row.title,
        },
        children: [
            {
                tag: "span",
                attrs: { class: "tile-meta" },
                children: [
                    { tag: "span", attrs: { class: "tile-kind" }, text: row.kind },
                    { tag: "span", attrs: { class: "tile-source" }, text: row.source },
                ],
            },
            {
                tag: "span",
                attrs: { class: "tile-content" },
                text: row.title,
            },
        ],
    }));

    const previewItem = view.previewItem;

    return {
        tag: "div",
        attrs: {
            class: "recall-panel",
            "data-role": "panel",
            "data-focus": view.focus,
            "data-locked": locked ? "1" : "0",
            // ⚠️ **锁定态没有总数**（应用锁契约 L-2 ⇒ 不显示任何派生计数）
            "data-total-visible": locked ? "" : String(view.totalVisible),
            "data-window-offset": String(view.windowOffset),
            "data-window-len": String(view.windowLen),
        },
        children: [
            {
                tag: "div",
                attrs: { class: "query-row" },
                children: [
                    { tag: "span", attrs: { class: "query-prompt" }, text: "›" },
                    {
                        // ⚠️ **真 input**（不是 span）⇒ 中文 / 日文 IME 的组合态才进得来
                        tag: "input",
                        attrs: {
                            class: "query-input",
                            "data-role": "query",
                            type: "text",
                            value: view.query,
                            "aria-label": "搜索",
                        },
                    },
                ],
            },
            {
                tag: "div",
                attrs: {
                    class: "memory-strip",
                    "data-role": "strip",
                    role: "listbox",
                    "aria-label": "召回结果",
                },
                children: rows,
            },
            {
                tag: "div",
                attrs: {
                    class: "preview",
                    "data-role": "preview",
                    "data-open": view.previewOpen ? "1" : "0",
                    "data-id": previewItem ? previewItem.id : "-",
                },
                children: [
                    {
                        tag: "span",
                        attrs: { class: "preview-title", "data-role": "preview-title" },
                        text: previewItem ? previewItem.title : "",
                    },
                    {
                        // ⚠️ **第三十八轮（A 项）**：就地预览面板显示**选中项的内容预览**
                        tag: "span",
                        attrs: { class: "preview-content", "data-role": "preview-content" },
                        text: previewItem ? previewItem.preview : "",
                    },
                ],
            },
            {
                tag: "div",
                attrs: { class: "recall-footer" },
                children: [
                    {
                        tag: "span",
                        attrs: { class: "status", "data-role": "status" },
                        text: view.status,
                    },
                    {
                        tag: "span",
                        attrs: {
                            class: "actions-toggle",
                            "data-role": "actions",
                            "data-open": view.actionsOpen ? "1" : "0",
                        },
                        text: "动作",
                    },
                ],
            },
        ],
    };
}

// —— 从 DOM 树导出规范化文本（**对比契约**）——

function findAll(node, role, acc) {
    const out = acc || [];
    if (node.attrs && node.attrs["data-role"] === role) {
        out.push(node);
    }
    (node.children || []).forEach((child) => findAll(child, role, out));
    return out;
}

function findOne(node, role) {
    const hits = findAll(node, role, []);
    return hits.length > 0 ? hits[0] : null;
}

function textOf(node) {
    if (!node) {
        return "";
    }
    if (typeof node.text === "string") {
        return node.text;
    }
    return (node.children || []).map(textOf).join("");
}

// ⚠️ **查询词在 input 里**（value 属性）⇒ 与 Slint 候选的 TextInput.text 对齐
function queryTextOf(node) {
    if (!node) {
        return "";
    }
    if (node.attrs && typeof node.attrs.value === "string") {
        return node.attrs.value;
    }
    return textOf(node);
}

// ⚠️ 转义**本候选自己实现**（与 Slint 候选各写一份）
//   ⇒ 转义若不一致，比对会当场报红（这是特性，不是缺陷）。
export function escapeText(input) {
    return String(input)
        .replace(/\\/g, "\\\\")
        .replace(/\n/g, "\\n")
        .replace(/\r/g, "\\r")
        .replace(/\t/g, "\\t");
}

export function canonicalTextFromTree(tree) {
    const lines = [];
    const query = findOne(tree, "query");
    const actions = findOne(tree, "actions");
    const preview = findOne(tree, "preview");
    const status = findOne(tree, "status");
    const rows = findAll(tree, "row", []);
    const locked = tree.attrs["data-locked"] === "1";

    lines.push("query=" + escapeText(queryTextOf(query)));
    lines.push("actions=" + (actions && actions.attrs["data-open"] === "1" ? "open" : "closed"));
    lines.push("preview=" + (preview && preview.attrs["data-open"] === "1" ? "open" : "closed"));
    lines.push("focus=" + (tree.attrs["data-focus"] || "search"));
    // ⚠️ **count 是全量可见数**（不是窗口大小）；锁定态是 `-`（不泄露任何计数）
    lines.push("count=" + (locked ? "-" : escapeText(tree.attrs["data-total-visible"])));
    lines.push(
        "window=" +
            escapeText(tree.attrs["data-window-offset"]) +
            ":" +
            escapeText(tree.attrs["data-window-len"]),
    );
    lines.push("locked=" + (locked ? "1" : "0"));
    rows.forEach((row) => {
        const content = (row.children || []).find(
            (child) => child.attrs && child.attrs.class === "tile-content",
        );
        lines.push(
            "row " +
                escapeText(row.attrs["data-index"]) +
                " id=" +
                escapeText(row.attrs["data-id"]) +
                " kind=" +
                escapeText(row.attrs["data-kind"]) +
                " selected=" +
                escapeText(row.attrs["data-selected"]) +
                " title=" +
                escapeText(textOf(content)),
        );
    });
    const previewTitle = findOne(tree, "preview-title");
    const previewContent = findOne(tree, "preview-content");
    if (preview && preview.attrs["data-open"] === "1" && preview.attrs["data-id"] !== "-") {
        lines.push("preview_id=" + escapeText(preview.attrs["data-id"]));
        lines.push("preview_title=" + escapeText(textOf(previewTitle)));
        // ⚠️ **第三十八轮（A 项）**：面板内容（选中项的内容预览）
        //   ⇒ 与 bridge 契约**逐字同序**（id → title → preview）
        lines.push("preview_preview=" + escapeText(textOf(previewContent)));
    } else {
        lines.push("preview_id=-");
        lines.push("preview_title=-");
        lines.push("preview_preview=-");
    }
    lines.push("status=" + escapeText(textOf(status)));
    return lines.join("\n") + "\n";
}

// —— 树 → HTML（浏览器挂载用）——

export function treeToHtml(node) {
    const attrs = node.attrs || {};
    const attrText = Object.keys(attrs)
        .map((key) => " " + key + "=\"" + escapeAttr(String(attrs[key])) + "\"")
        .join("");
    const inner =
        typeof node.text === "string"
            ? escapeText(node.text)
            : (node.children || []).map(treeToHtml).join("");
    if (node.tag === "input") {
        return "<" + node.tag + attrText + " value=\"" + escapeAttr(String(attrs.value || "")) + "\">";
    }
    return "<" + node.tag + attrText + ">" + inner + "</" + node.tag + ">";
}

function escapeAttr(value) {
    return value.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
}
