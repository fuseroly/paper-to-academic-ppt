# paper-to-academic-ppt

把一篇论文转成**可讲、可核验、可编辑**的学术 PPT：主线重组、页级主张、图表证据锚点、模板约束排版、讲解备注、渲染校验。这不只是"生成幻灯片"，而是把论文的连续叙述重写为页级离散表达，并让每页内容可回溯到原文。

## 何时用 / 不用

- **用**：输入一篇论文（PDF 优先）+ 汇报约束（听众/时长/页数/模板），要产出可编辑 PPTX + 证据映射 + 渲染预览。
- **不用**：凭空创作（无可定位来源）；纯图形美化；论文精读结论生成；学术写作润色。

## 依赖与安装

| 依赖 | 用途 | 缺失时 |
|---|---|---|
| Python ≥3.8 | 运行脚本 | 必需 |
| python-pptx | 构建/校验 PPTX | 自动降级到零依赖 OOXML 写入器（仅 default 主题） |
| PyMuPDF (fitz) | PDF 文本/图表裁剪 | 降级到 pdftotext/pdftoppm（文本+整页渲染） |
| Pillow | 示意图预览、图片尺寸 | 示意预览降级 |
| LibreOffice (soffice) | 真实渲染 PPTX→PDF | 降级为**明确标注的示意预览** |
| pdftotext/pdftoppm | PDF 回退解析/栅格化 | 可选 |
| matplotlib | 字体度量/中文字体发现 | 用字符宽度启发式 |

```bash
python3 -m pip install python-pptx pymupdf pillow matplotlib
# LibreOffice 按平台安装（运行时通常已预装 office-renderer）
python3 scripts/check_env.py --work /app/work   # 打印依赖与降级路径
```

## 调用方式（六阶段）

脚本路径相对本 Skill 目录。Playground 运行时输入在 `/input`，工作区 `/app/work`，产物在 `/app/output`。

```bash
# 0 环境与案例准备
python3 scripts/check_env.py --work /app/work
python3 scripts/prepare_case.py --input /input --work /app/work
# 1 源解析（每份 PDF）
python3 scripts/extract_pdf.py --pdf /input/paper.pdf --work /app/work
# 2 模型写 /app/work/page_plan.json（见 references/storyline.md 等），随后存部分结果
python3 scripts/assemble_result.py --manifest /app/work/case_manifest.json --work /app/work --output /app/output --status partial
# 3 构建可编辑 deck
python3 scripts/build_deck.py --plan /app/work/page_plan.json --manifest /app/work/case_manifest.json --out /app/output/presentation.pptx
# 4 校验（失败→改 plan→重建，最多2轮）
python3 scripts/validate_deck.py --pptx /app/output/presentation.pptx --plan /app/work/page_plan.json --work /app/work --manifest /app/work/case_manifest.json
# 5 渲染 + 组装结果
python3 scripts/render_preview.py --pptx /app/output/presentation.pptx --out /app/output
python3 scripts/assemble_result.py --manifest /app/work/case_manifest.json --work /app/work --output /app/output --status success
# 模型补写 result.json 中 needs_model_fields 列出的语义字段
```

非 Playground 场景：`prepare_case.py --input <材料目录>`，把论文与约束放进该目录的 `case.json`（见 examples/mini_case/case.json）。

## 输入 / 输出

**输入**：论文 PDF（或研究材料）、可选模板 pptx / 起始 deck、约束（audience/time_minutes/max_slides/language）、`output_contract`。

**输出**（`/app/output`）：
- `presentation.pptx` — 可编辑演示（页级结构、主张、图表、备注、模板版式）
- `preview.pdf` + `previews/slide-NN.png` — 真实渲染预览（或标注的示意预览）
- `evidence_map.json` — 每页→图/表/章节/页码 + 原句 + 置信度
- `page_plan.json` — 页级大纲
- `result.json` — case_id + output_contract 全字段覆盖 + status/sources/uncertainty/changes
- `validation_report.json` / `render_report.json` / `build_log.json` / `speaker_notes.md`

## 关键方法

1. **主线提取**（references/storyline.md）：问题→方法→关键证据（按论证强度）→结论→限制；区分主结论与支撑细节。
2. **页结构与密度**（page-design.md）：一页一主张，bullets≤5、字号下限、页数预算分配。
3. **证据映射**（evidence-mapping.md）：图表编号/数值/单位逐字对齐原文；只引用存在的图；示意图≠数据；他人结果≠本文结果。
4. **备注分离生成**（notes-writing.md）：过渡/强调/条件/Q&A 补充，不复述页面（重叠率校验）。
5. **模板约束**（template-rules.md）：占位符内省、母版 SHA-256 完整性校验、字体跨机一致性。
6. **渲染与可编辑性**：LibreOffice 真实导出；无渲染器时诚实示意预览。

## 适用场景与限制

- 适用：有明确图/表/章节的实证或方法论文；中英皆可。
- 限制：扫描件/公式图片只能引用编号+页码，不转录数值；无模板时用 default 主题；不嵌入字体；示意预览非渲染导出。所有降级如实记录。

## 失败处理与自查

- 见 references/exceptions.md（加密/扫描/图表提取失败/占位符不足/字体缺失/页数超限/无模板/无渲染器/pip 失败）。
- 自查：`validate_deck.py` 退出码非零=有硬失败；`result.json.needs_model_fields` 非空=语义字段待补；`evidence_map.json` 有 `resolved:false`=引用了不存在的图。

## 维护

脚本均为独立 CLI，返回非零表示失败并打印原因。修改后跑 examples/mini_case 的冒烟流程回归。版本见 SKILL.md frontmatter 与提交记录。

## 仓库结构

```
SKILL.md            技能编排（六阶段管线）
README.md           本文档
SUBMISSION.md       提交说明（好任务/好作品/好效果）
scripts/            9 个确定性脚本
references/         6 篇方法参考（主线/页结构/证据/备注/模板/异常）
assets/             主题 + JSON Schema + result 骨架
examples/mini_case/ 最小调用示例（合成材料，标注为示意）
demo/               真实论文端到端验证产物（非正式案例答案）
tests/              可复现测试脚本（回退/模板/异常/取论文）
```

## 本地验证结论

在真实论文 arXiv:1706.03762 上：抽取 5 图 4 表（图注/页码/裁剪正确）；10 页 deck 通过全部 9 项校验（0 硬失败）；模板模式母版 SHA-256 字节一致；零依赖回退 round-trip 成功；加密 PDF 明确报错；CJK 字体自动发现。详见 demo/ 与 SUBMISSION.md。