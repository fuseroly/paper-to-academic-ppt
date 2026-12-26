---
name: paper-to-academic-ppt
description: "Convert a research paper into an editable academic presentation with a reconstructed storyline, page-level evidence mapping, template-compliant layout, non-duplicating speaker notes, and rendered previews. Trigger: user asks to turn a paper/PDF into academic slides ('论文转PPT', 'paper to slides', 'academic presentation'), or a Playground case provides case.json + paper materials + slide constraints (audience / time / slide count / template). 将论文重组为可讲、可核验、可编辑的学术汇报：主线提取、页级主张、图表证据锚点、模板约束排版、讲解备注、渲染校验。"
---

# 论文转学术 PPT（Paper → Academic PPT）

把连续叙述的论文重写为页级离散的学术汇报：**一页一个主张，每个主张挂论文中的图/表/章节/原句证据**，在给定模板与页数约束内排版，产出可编辑 PPTX、真实渲染预览、页级证据映射与结构化 result.json。

**不负责**：论文精读结论的生成、科研绘图美化、学术写作润色。只做"论文内容 → 可讲、可核验、可编辑的学术 PPT"这条链路。

## 适用与触发

- 输入是一篇论文（PDF 优先）或研究材料，外加汇报约束（听众、时长、页数上限、模板）。
- Playground 案例：`/input/case.json` + `/input/task.md` + 材料；资源清单见 `environment/resources.yaml`（可能在 `/input/environment/` 或 `/app/environment/`）。
- 不适用：没有可定位来源的凭空创作；纯美化需求。

## 运行契约（Playground 案例必读）

- 工作区 `/app/work`；最终产物全部写入 `/app/output`。
- `result.json` 必须覆盖 `case.json` 中 `output_contract` 的**全部字段**并含 `case_id`；状态、来源、不确定性、修改记录必须诚实。
- 预算：**64 次模型请求 / 900 秒 / 单响应 16384 token**。因此：确定性工作全部交给脚本；模型只负责读材料、写 `page_plan.json`、补语义字段。**尽早保存部分结果**（Phase 2 结束即写 partial result.json），再增量完善。
- 可编辑演示文件必须附**真实渲染**的 PDF/PNG 预览；渲染器缺失时按 `references/exceptions.md` 降级并如实标注。
- 禁止编造软件状态、科学数据、基准分数。材料缺失、无法判断、运行失败分别说明。

## 管线（六阶段，按序执行）

脚本路径相对本 Skill 目录（运行时通常为 `/skills/weekly-skill`）。所有脚本失败时返回非零并打印原因；先读错误再决定重试或降级。

### Phase 0 — 环境与案例准备（脚本，~10 秒）

```bash
python3 scripts/check_env.py --work /app/work
python3 scripts/prepare_case.py --input /input --work /app/work
```

读 `/app/work/case_manifest.json`：确认 `case_id`、材料清单、模板/起始 deck、约束（audience、time_minutes、max_slides、language）、`output_contract` 原文。
缺 `python-pptx`/`pymupdf` 时：`python3 -m pip install --quiet python-pptx pymupdf pillow`（限时尝试一次；失败走零依赖回退，见 exceptions.md）。

### Phase 1 — 源解析（脚本，~20 秒）

```bash
python3 scripts/extract_pdf.py --pdf <材料PDF路径> --work /app/work
```

多份 PDF 逐一执行（`--tag` 区分）。产物：`source/text.txt`（带页码标记）、`source/structure.json`（章节）、`source/figures.json`（图表清单：编号、图注、页码、裁剪图路径、置信度）、`source/tables.json`。
**通读** text.txt 的摘要、引言末段、方法开头、结果小节首句、结论与限制；浏览 figures.json 全部条目。公式为图片时不要转录其中数值（见 exceptions.md）。

### Phase 2 — 主线与页级规划（模型核心工作）

按 `references/storyline.md`、`references/page-design.md`、`references/evidence-mapping.md` 写出 `/app/work/page_plan.json`，符合 `assets/page_plan.schema.json`。硬性规则：

1. 主线 = 研究问题 → 核心方法 → 关键证据（按论证强度排序，不按论文章节顺序）→ 结论 → 限制。区分主结论与支撑细节；支撑细节进 backup 页或备注。
2. 一页一个主张（claim 一句话）；bullets ≤ 5 条、每条 ≤ 90 字符（中文 ≤ 45 字）；标题 ≤ 60 字符。
3. 每个 `figures` 引用必须存在于 figures.json（用其 `id`）；数字、单位、方法名、结论表述**逐字来自原文**，evidence 里给出 page + 原句 quote。
4. notes 是讲解提示（过渡、强调、条件/限制、被追问时的补充证据），**不得复述页面文字**；60–120 词（中文 100–200 字）。
5. 遵守 max_slides / 听众 / 时长；语言与案例一致。示意图不得标注为实验数据；他人结果不得写成本文结果。
6. 模板存在时 layout_hint 用模板 layout 名；不存在时用默认学术主题。

写完立即保存部分结果：

```bash
python3 scripts/assemble_result.py --manifest /app/work/case_manifest.json --work /app/work --output /app/output --status partial
```

### Phase 3 — 构建可编辑 deck（脚本，~10 秒）

```bash
python3 scripts/build_deck.py --plan /app/work/page_plan.json --manifest /app/work/case_manifest.json --out /app/output/presentation.pptx
```

模板模式自动内省 master/layout/placeholder 并只填占位符；起始 deck 模式按 plan 的 adapt 映射改写；无模板用默认主题。读 `build_log.json`：溢出处理、字体、layout 映射、降级决定。硬错误 → 修 plan 重建（幂等）。

### Phase 4 — 校验与修正（脚本 + 模型判断）

```bash
python3 scripts/validate_deck.py --pptx /app/output/presentation.pptx --plan /app/work/page_plan.json --work /app/work --manifest /app/work/case_manifest.json
```

检查：页数与主线必需页、图表引用存在性与编号一致、文本溢出、字体与模板母版完整性、备注存在且与页面文字重复度、**页面数字/单位能否在原文中找到**。失败项 → 修 plan → 重建 → 复检，最多 2 轮；仍失败的项如实记入 uncertainty，不得静默删除证据。

### Phase 5 — 渲染与结果组装（脚本 + 模型补字段）

```bash
python3 scripts/render_preview.py --pptx /app/output/presentation.pptx --out /app/output
python3 scripts/assemble_result.py --manifest /app/work/case_manifest.json --work /app/work --output /app/output --status success
```

渲染优先 LibreOffice（office-renderer）→ PDF → 逐页 PNG；无渲染器时输出**明确标注为示意**的布局预览并记录原因。
读 `/app/output/result.json`：脚本按名字映射了产物类字段；**output_contract 中的语义字段（摘要、主张列表、方法描述等）由模型补写**，逐字段核对无遗漏。状态降级规则：任何必需产物缺失或硬校验失败 → `partial` 并写明限制。

## 产物清单（/app/output）

| 文件 | 内容 |
|---|---|
| presentation.pptx | 可编辑演示：页级结构、主张、图表、备注、模板版式 |
| preview.pdf, previews/slide-NN.png | 真实渲染预览（或如实标注的示意预览） |
| evidence_map.json | 每页 → 论文图/表/章节/页码 + 原句引用 + 置信度 |
| page_plan.json | 页级大纲（主张、要点、证据、备注） |
| result.json | case_id + output_contract 全字段 + status/sources/uncertainty/changes |
| validation_report.json, render_report.json, build_log.json | 校验、渲染、构建记录（可复核） |

## 异常处理（速查；详见 references/exceptions.md）

加密 PDF / 扫描件 / 图表提取失败 / 公式为图片 / 模板占位符不足 / 字体缺失 / 页数超限 / 无模板 / 无渲染器 / pip 失败（零依赖 OOXML 回退）——每种都有识别方法与降级路径，降级必须写入 result.json 的 uncertainty 与 changes。

## 原则

- 主线重组，不是段落切块；页序服务论证，不服务目录。
- 每个主张可回溯；引用编号、数值、单位与原文一致。
- 备注帮助讲解，不复述页面。
- 模板母版、版式、页脚不可覆盖；字号有下限，溢出靠改写不靠缩到看不清。
- 先保存诚实的部分结果，再增量完善；每个决定留痕。