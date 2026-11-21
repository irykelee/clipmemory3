// Tauri 候选的**渲染层**（纯函数：视图 → DOM 树）。
//
// ⚠️ **本文件是「候选自己的实现」** ⇒ 两个候选的渲染差异就在这里
//   ⇒ 规范化文本从**这棵树**里导出（不是从视图直接抄）⇒ 比对才有判别力。
//
// ⚠️ **零依赖、零 npm**：Tauri 2 的 webview 直接吃静态文件。

export function buildTree(view) {
    const rows = view.rows.map((row) => ({
        tag: "button",
        attrs: {
            class: "memory-tile",
            "data-role": "row",
            "data-id": row.id,
            "data-kind": row.kind,
            "data-selected": row.selected ? "1" : "0",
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
        },
        children: [
            {
                tag: "div",
                attrs: { class: "query-row" },
                children: [
                    { tag: "span", attrs: { class: "query-prompt" }, text: "›" },
                    {
                        tag: "span",
                        attrs: { class: "query-text", "data-role": "query" },
                        text: view.query,
                    },
                ],
            },
            {
                tag: "div",
                attrs: { class: "memory-strip", "data-role": "strip" },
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

    lines.push("query=" + escapeText(textOf(query)));
    lines.push("actions=" + (actions && actions.attrs["data-open"] === "1" ? "open" : "closed"));
    lines.push("preview=" + (preview && preview.attrs["data-open"] === "1" ? "open" : "closed"));
    lines.push("focus=" + (tree.attrs["data-focus"] || "search"));
    lines.push("count=" + rows.length);
    rows.forEach((row, index) => {
        const content = (row.children || []).find(
            (child) => child.attrs && child.attrs.class === "tile-content",
        );
        lines.push(
            "row " +
                index +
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
    if (preview && preview.attrs["data-open"] === "1" && preview.attrs["data-id"] !== "-") {
        lines.push("preview_id=" + escapeText(preview.attrs["data-id"]));
        lines.push("preview_title=" + escapeText(textOf(previewTitle)));
    } else {
        lines.push("preview_id=-");
        lines.push("preview_title=-");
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
    return "<" + node.tag + attrText + ">" + inner + "</" + node.tag + ">";
}

function escapeAttr(value) {
    return value.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
}
