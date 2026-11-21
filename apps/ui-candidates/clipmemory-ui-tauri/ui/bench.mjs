// 候选自己的渲染层耗时（**node 跑** ⇒ 与浏览器同一个 JS 运行时）。
//
// 用法：echo '{"view": {...}, "iterations": 200, "bridge": {...}}' | node ui/bench.mjs
// 输出：与 Slint 候选**同形状**的完整 JSON（证据脚本按同一套键读两个候选）。

import { buildTree } from "./render.js";

const chunks = [];
for await (const chunk of process.stdin) {
    chunks.push(chunk);
}
const raw = Buffer.concat(chunks).toString("utf8").trim();
if (!raw) {
    console.error("bench: 输入为空");
    process.exit(2);
}
const payload = JSON.parse(raw);
const iterations = Number(payload.iterations || 100);
const samples = [];
let materialized = 0;
for (let i = 0; i < iterations; i += 1) {
    const started = process.hrtime.bigint();
    const tree = buildTree(payload.view);
    const elapsed = Number(process.hrtime.bigint() - started) / 1e6;
    samples.push(elapsed);
    if (i === 0) {
        materialized = (tree.children || [])
            .flatMap(function (c) {
                return c.children || [];
            })
            .filter(function (c) {
                return c.attrs && c.attrs["data-role"] === "row";
            }).length;
    }
}
samples.sort(function (a, b) {
    return a - b;
});
const p95 = samples[Math.min(samples.length - 1, Math.ceil(0.95 * samples.length) - 1)];
const bridge = payload.bridge || {};
process.stdout.write(
    JSON.stringify({
        candidate: "tauri",
        corpus_size: bridge.corpus_size,
        window_limit: bridge.window_limit,
        iterations: bridge.iterations,
        search_p95_ms: bridge.search_p95_ms,
        selection_p95_ms: bridge.selection_p95_ms,
        view_build_p95_ms: bridge.view_build_p95_ms,
        render_build_p95_ms: p95,
        materialized_rows: materialized,
        total_visible: bridge.total_visible,
    }),
);
