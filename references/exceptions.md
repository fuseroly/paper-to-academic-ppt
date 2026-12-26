# 异常处理（Exceptions Playbook）

评分"可靠体验"考察对异常情况的识别与处置。原则：**识别 → 降级 → 如实记录**，不编造内容、不静默失败。每种降级都写入 result.json 的 uncertainty / changes / limitations。

| 情况 | 识别 | 处置 |
|---|---|---|
| **PDF 加密** | extract_pdf 报 "encrypted" | 不猜内容。向用户/平台要解密副本；result.status=partial，limitations 注明"源 PDF 加密，无法解析"。 |
| **扫描件/公式为图片** | text.txt 几乎无文本；公式是图 | 用 OCR（tesseract，若可用）补文本；公式只引用编号+页码，**不转录图中数值**；图标 confidence=low。 |
| **图表无法提取** | figures.json 某项 image_path=null / confidence=low | 页面用诚实占位文本"[Fig N: image not extractable — see paper p.X]"，证据映射保留 page 引用；不伪造图。 |
| **模板占位符不足** | layout 无 BODY/PICTURE | 按几何补文本框/图片，记 build_log；不覆盖母版。 |
| **字体缺失** | pick_cjk_font 返回 null / 渲染警告 | 选常见字体；记 warning；render_report 注明可能替换。 |
| **页数超限** | plan slides > max_slides | 先砍 backup，再合并支撑 evidence 页（每页仍一 claim）；仍超则报错要求改 plan。 |
| **无模板** | manifest.template=null | default 主题；template-integrity 记"无模板"。 |
| **无渲染器** | find_soffice=null | render_preview 出**明确标注 SCHEMATIC** 的布局预览（每页带黄条），render_report.method=schematic；绝不冒充渲染导出。 |
| **pip 失败/无 python-pptx** | import pptx 失败 | fallback_pptx.py 零依赖写 OOXML（仅 default 主题）；记 degradation。 |
| **无 PyMuPDF** | import fitz 失败 | extract_pdf 走 pdftotext/pdftoppm（文本+整页渲染，图表 confidence=low）。 |
| **材料缺失/无法判断** | 材料列表空或不可读 | result.status=partial/failed，limitations 写清缺什么；不臆造论文内容。 |

## 状态降级规则

- success：presentation.pptx 存在 + 无硬校验失败 + 有预览。
- partial：任一必需产物缺失、硬校验失败未解决、或源材料受限。必须写明限制。
- failed：无法产出可编辑演示。

## 部分结果优先

预算有限（64 请求/900s）。Phase 2 结束即写 partial result.json，再增量完善。任何阶段中断都已有诚实的部分产物，而非空手。

## 重试边界

同一策略失败两次即停，改走降级路径或报告阻塞，不无限重试。