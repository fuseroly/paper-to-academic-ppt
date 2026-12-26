# 页结构与信息分层（Page Design）

## 一页一主张

- 每页只有一个 claim（一句话，≤60 字符/30 汉字），作为页面标题。
- 页面其余元素（要点、图、表）全部服务于该 claim；服务不了的移走。
- 禁止"段落切块"：不要把论文段落按顺序贴进页面；每页内容必须经过改写为可讲述的短语。

## 信息密度上限（硬约束）

| 元素 | 上限 |
|---|---|
| bullets | ≤5 条 |
| 每条 bullet | ≤90 拉丁字符 / ≤45 汉字 |
| 标题 | ≤60 字符 |
| 每页图 | ≤2 张（并列时各自带编号与来源行） |
| 表格 | ≤8 行（超出截断并在图注注明"完整表见原文 p.X"） |
| 正文最小字号 | 18pt（模板有更小规定时记录冲突，不静默突破） |

超限时**改写或移入备注**，不得靠自动缩放到看不清。build_deck.py 会强制执行字号下限并把溢出内容移入 notes（留痕）。

## 听众与时长分配

- 从 case 约束读 audience / time_minutes / max_slides。
- 经验分配：内容页 ≈ 时长(min) × 0.8–1.2 页/min；同行专家报告可加方法细节，跨领域/评审听众加重 problem 与结论、压缩公式细节。
- 页数预算 = max_slides；先分配主线必需页（title/problem/method/evidence×k/conclusion/limits），余量给 backup。超预算时先砍 backup，再合并支撑性 evidence 页（合并后每页仍只有一个 claim）。
- 语言与案例一致；术语首次出现给中英对照（如适用）。

## 图表页布局

- 单图 + 解释要点：`figure_layout: right`（左文右图）。
- 图是页面主体（如方法示意图）：`full`，bullets ≤2。
- 双图对比：`pair`，两图编号/来源行各自独立，claim 写对比结论。
- 每图下方来源行：`Fig. N (p.X) — 图注摘要`；示意图必须标注"示意图（非实验数据）"。

## role 词表

title / problem / method / evidence / conclusion / limits / section / backup。
validate_deck.py 检查主线必需 role 齐全（problem、method、evidence、conclusion、limits）。