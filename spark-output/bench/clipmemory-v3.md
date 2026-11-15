# Bench — ClipMemory 3.0

- 生成时间：2026-11-13T03:26:36Z
- 目的：全面对标；维度：信息架构、交互模式、视觉语言
- 竞品：Paste（直接）、Maccy（直接）、Raycast（间接）

## 核心发现

### Paste：内容即界面
[内容架](../..//docs/design/v3-research/paste-content-shelf.png)直接呈现文本、代码、链接与图片；双击、Return 或拖放都可完成粘贴。[搜索筛选](../..//docs/design/v3-research/paste-search-tokens.png)以可删除令牌留在输入框中，不跳转过滤器页面。借鉴内容识别与直接操作，不复制磨砂材质、橙色壁纸、Pinboard 品牌或云能力。

### Maccy：轻量来自短路径
[官方操作图](../..//docs/design/v3-research/maccy-instructions.png)只有单浮层、搜索、历史行和底部出口。打开即输入，Enter 粘贴，预览按需出现。借鉴单一任务闭环与渐进披露，不照搬 macOS 菜单材质、隐藏修饰键或平台专用语义。

### Raycast：主任务唯一，动作可搜索
[官方界面](../..//docs/design/v3-research/raycast-clipboard-history.png)将 Enter 保留给粘贴，次操作进入动作面板；Pinned 与 Recent 同层，元数据随预览出现。借鉴动作收束与键盘闭环，不复制暗色启动器、扩展生态或 AI 能力。

## Castle vs Shack

- Castle：Paste 的跨端生态，Maccy 的原生积累，Raycast 的启动器生态；这些不是三轮 UI 迭代能复制的优势。
- Shack：内容架、筛选令牌、按需预览、动作面板、钉项与历史同层；这些可以经过隐私和跨平台改造后借鉴。
- 注意：公开界面只是冰山一角，不能假定竞品每个已发布决策都有充分依据。

## 视觉策略：diverge

不进入 Paste 的玻璃内容架、Maccy 的系统菜单或 Raycast 的暗色启动器。ClipMemory 采用“本地取样槽＋摄影接触印样”：冷调矿物灰、墨色、仅用于定位的信号橙；细边界、小圆角、真实内容排版，无渐变、无装饰玻璃、无常驻详情。

## Takeaways

### Borrow
1. 横向记忆带：利用内容本身加速识别；需提供轻量文本模式，控制图片成本。
2. 搜索内筛选令牌：保持上下文；窄屏折叠为单入口。
3. 按需就地展开：减少常驻元数据；必须管理焦点与锁定状态。
4. 动作面板：Enter 只做粘贴；必须保留鼠标入口和快捷键帮助。

### Avoid
- 不复制竞品品牌皮肤，不引入联网预览、云同步或通用 AI 动作。
- 不让危险操作只依赖隐藏快捷键。

### Match
- 打开即聚焦、方向键选择、Enter 粘贴、Esc 退出。
- 收藏与历史同层，暂停、锁定和排除规则可达。

## Handoff

新版原型以“记忆带、接触表、就地展开、动作面板”为交互骨架；Logo 使用同一个“内容进入本地槽位”的几何概念，不再沿用 C＋列表或盾牌。

## 官方资料

- Paste：https://pasteapp.io/ ，https://pasteapp.io/help/paste-on-mac ，https://pasteapp.io/help/search-and-filters
- Maccy：https://maccy.app/ ，https://github.com/p0deje/Maccy#usage
- Raycast：https://manual.raycast.com/clipboard-history ，https://manual.raycast.com/action-panel
