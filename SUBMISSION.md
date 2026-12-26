# 论文转学术 PPT — 提交说明

## 好任务：解决什么真实问题，为什么值得做

把论文变成学术汇报，不是"把段落切成行贴进页面"，而是一次**结构重写**：论文是连续叙述（一个问题、一套方法、若干组证据、一段讨论），学术 PPT 是页级离散表达（一页一个主张，主张背后挂着论文里的某张图/表/结论，还要在给定模板里排得下、讲得通、打开就能放映）。

现有 Agent/工具在这条链路上的典型失败正是评分关注的点：主线丢失（按章节顺序搬运）、图表编号与正文引用错位（讲到第三页引用了不存在的图）、示意图被当实验数据、数值单位在搬运中被改写、长句溢出或被缩到看不清、模板标题/页脚/配色被覆盖、备注缺失或复述页面、换机导出字体替换版面崩坏。

本 Skill 只对"论文内容如何变成**可讲、可核验、可编辑**的学术 PPT"负责，不做论文精读结论生成、不做绘图美化、不做写作润色。判断做对的标准与题目一致：主线是否与论文自身贡献一致、每页能否回溯到论文图表章节、成品能否在指定模板与软件版本中打开/播放/编辑并被他人复跑。

## 好作品：方案怎么用，关键流程、输入输出、适用条件

**形态**：一个可被 Agent 加载的 Skill（`SKILL.md` + 9 个确定性脚本 + 6 篇方法参考 + 4 个资源/schema + 最小示例）。确定性工作交给脚本，模型只做主线提取与页级规划，契合运行预算（64 请求/900s）。

**六阶段管线**（脚本路径相对 Skill 目录）：

1. `check_env.py` / `prepare_case.py`：探测依赖与降级路径；读 `case.json`/`task.md`/`resources.yaml`，发现材料、模板、起始 deck、约束（听众/时长/页数/语言）与 `output_contract`，写 `case_manifest.json`。
2. `extract_pdf.py`：PyMuPDF 抽文本（带页码）、章节、**图表清单**（编号/图注/页码/裁剪图/置信度）。区分真实图注与正文引用（"Table 2 summarizes…"不算图注）；表格用列结构识别，支持单块表格与三线表；无 PyMuPDF 时降级 pdftotext/pdftoppm。
3. 模型按 `references/storyline.md`、`page-design.md`、`evidence-mapping.md` 写 `page_plan.json`（一页一主张、bullets≤5、字号下限、证据锚点+原句、备注不复述），随即存 partial 结果。
4. `build_deck.py`：三模式——adapt（改写起始 deck 保留格式）/ template（内省 layout/placeholder 只填占位符，母版不动）/ default（干净学术主题）。文本词边界换行+字号下限，溢出截断/移备注并留痕；图表优先用论文原图/原表裁剪（零转录风险）；写备注；输出 `build_model.json`+`build_log.json`。无 python-pptx 时 `fallback_pptx.py` 零依赖写 OOXML。
5. `validate_deck.py`：页数预算、主线必需页、图表引用存在性与编号一致、文本溢出、备注存在且查重（排除有意移入备注的内容）、**页面数字/单位能否在原文逐字找到**、模板母版 SHA-256 完整性、字体清单。硬失败退出非零。
6. `render_preview.py` + `assemble_result.py`：LibreOffice 真实导出 PDF→逐页 PNG；无渲染器时出**每页明确标注 SCHEMATIC** 的示意预览并记录原因。按 `output_contract` 逐字段覆盖组装 `result.json`（产物类字段自动映射，语义字段标 `needs_model` 由模型补），含诚实 status/sources/uncertainty/changes。

**输入**：论文 PDF（或材料）+ 可选模板/起始 deck + 约束 + output_contract。
**输出**（`/app/output`）：`presentation.pptx`（可编辑）、`preview.pdf`+`previews/*.png`、`evidence_map.json`（每页→图/表/章节/页码+原句+置信度）、`page_plan.json`、`result.json`、`validation_report.json`/`render_report.json`/`build_log.json`/`speaker_notes.md`。

**适用条件**：有明确图/表/章节的实证或方法论文，中英皆可。**限制**：扫描件/公式图片只引用编号+页码不转录数值；无模板用 default 主题；不嵌入字体；示意预览非渲染导出。所有降级如实记录于 result.json。异常处置见 `references/exceptions.md`（加密/扫描/图表提取失败/占位符不足/字体缺失/页数超限/无模板/无渲染器/pip 失败）。

## 好效果：对比与证据

**本地端到端验证**（真实开放获取论文 *Attention Is All You Need*, arXiv:1706.03762，15 页）：
- 抽取出 5 图 + 4 表，图注/页码/裁剪正确（修正了"正文引用误判为图注"与"单块表格漏检"两类 bug）；架构图/注意力图/三线表裁剪完整。
- 10 页 deck（title/problem/method×2/evidence×4/conclusion/limits），`validate_deck.py` 全部 9 项检查 **pass，0 硬失败、0 review**：页数合规、主线齐全、6 处图表引用全部解析、无溢出、备注齐全且不重复、页面数字全部可在原文溯源、字体一致。
- **模板模式**：自定义命名 layout 被正确选用，母版部件 SHA-256 **字节一致**（template-integrity pass）。
- **零依赖回退**：`fallback_pptx.py` 产物经 python-pptx round-trip 打开成功（10 页/10 备注/6 图）。
- **异常**：加密 PDF 明确报错并指向 exceptions.md，不臆造内容；CJK 字体自动发现（Microsoft YaHei）。
- 渲染：本机无 LibreOffice，走诚实标注的示意预览；运行时平台预装 office-renderer，将出真实导出。

**与基础 Agent 的增益机制**（公平对照由平台在 3 个固定案例上运行）：本 Skill 把易错的确定性环节（图表定位/编号对齐/数值溯源/母版保护/溢出控制/备注重复度）固化为脚本校验，模型只负责主线与主张，预期在页级正确性、主线清晰度、版面合规上稳定优于徒手生成的基础 Agent，并减少端到端耗时与人工修改页数。`validate_deck.py` 的逐项报告与 `evidence_map.json` 提供可核验记录，`build_log.json`/`render_report.json` 记录版本与修改，支持他人复跑。

**诚实声明**：正式 3 案例、白板与测评由平台提供/生成；本提交不含预制的正式案例答案。本地验证使用公开论文，示例（examples/mini_case）为合成材料并明确标注为示意。未编造基准分数。

## GitHub 公开链接

见 `GITHUB_URL.txt`（第一行仓库链接）。仓库含完整 Skill、文档、示例与本地验证产物，评审无需登录即可访问。