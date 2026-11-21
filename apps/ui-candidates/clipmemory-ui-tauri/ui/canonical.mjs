// 把「视图 JSON」变成「本候选的规范化文本」。
//
// ⚠️ **这条命令是候选的一部分**：它在 **node** 里跑本候选自己的渲染层
//   （ui/render.js）⇒ 不需要显示器 ⇒ CI 可跑。
//
// 用法：clipmem-tauri --dump-json | node ui/canonical.mjs

import { buildTree, canonicalTextFromTree } from "./render.js";

const chunks = [];
for await (const chunk of process.stdin) {
    chunks.push(chunk);
}
const raw = Buffer.concat(chunks).toString("utf8").trim();
if (!raw) {
    console.error("canonical: 输入为空（没拿到视图 JSON）");
    process.exit(2);
}
let view;
try {
    view = JSON.parse(raw);
} catch (err) {
    console.error("canonical: 视图 JSON 解析失败：" + err.message);
    process.exit(2);
}
process.stdout.write(canonicalTextFromTree(buildTree(view)));
