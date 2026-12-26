# 模板约束与版面适配（Template Rules）

评分关注"在给定模板的占位符、字号层级、配色、页脚规则内排布内容"，且"模板的标题、页脚、配色被覆盖"是典型失败。

## 三种模式（build_deck.py 自动选择）

1. **adapt**：case 提供起始 deck 且 plan.mode=adapt。按 `slides[].adapt.slide_index` + `shapes{name:new_text}` 改写指定形状文本，**保留原格式**（只改第一个 run 的文字，清空其余 run）。不新增/删除版式。
2. **template**：case 提供模板 pptx。内省每个 layout 的 placeholder（idx/type/name），按 role 与 layout_hint 选 layout，**只填占位符**：标题→TITLE，要点→BODY/OBJECT，图→PICTURE。母版、版式、页脚、配色一律不动。
3. **default**：无模板。用 assets/default_theme.json 画一套干净的学术版式（16:9，标题带、要点、图区、来源行、页脚、页码）。

## 占位符不足时

- 模板 layout 没有 BODY/PICTURE 占位符 → 在内容区按几何补文本框/图片（content_rect 从 BODY 占位符或页边距推得），并记入 build_log。
- 模板字号层级与密度上限冲突（如模板正文 14pt < 下限 18pt）→ 记录冲突，优先保证不溢出与可读，不静默覆盖母版。

## 长标题 / 多图 / 大表格

- 长标题：textfit 在字号下限内换行；仍溢出则改写标题（claim 保持一句话），原长标题移备注。
- 多图并列：≤2 张，各自独立编号与来源行；`figure_layout: pair`。
- 大表格：≤8 行，超出截断并在图注注明"完整表见原文 p.X"；能抽到 rows 用原生表格，否则用表格截图。

## 字体与跨机一致性

- 模板模式沿用模板字体；default 模式用 Calibri（跨平台度量兼容 Carlito）。
- 含中文时自动从候选（Microsoft YaHei / Noto Sans CJK SC / …）挑本机可用者；都没有则记 warning（渲染器可能替换字体）。
- 不嵌入字体（python-pptx 不支持）；选常见字体降低换机替换风险。render_report 记录渲染方法，validate 的 fonts-used 列出实际字体。

## 母版完整性校验

validate 的 template-integrity 对模板与产物的 slideMaster 部件做 SHA-256 比对，任何改动/丢失 = 硬失败。这保证"套用单位/会议统一版式"不被破坏。