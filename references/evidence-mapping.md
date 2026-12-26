# 图表引用与证据保留（Evidence Mapping）

核心要求：**每一页内容都能回溯到论文的具体图、表、章节、页码或原句**，且编号、数值、单位、方法名、结论措辞与原文一致。

## 证据类型与定位

每条 evidence 至少给 `kind` + `ref`，尽量给 `page` + `quote`：

| kind | ref 示例 | 定位来源 |
|---|---|---|
| figure | `Fig. 3` | figures.json 的 id=fig3；page/caption 已抽出 |
| table | `Table 2` | figures.json 的 id=tab2；rows 见 tables.json |
| section | `Section 4.1` | structure.json headings + text.txt 页标记 |
| quote | 原句 | text.txt 逐字复制（含数值/单位） |
| equation | `Eq. (5)` | 若公式为图片，ref 编号 + page，不转录其中数值 |
| data | 数据集/样本 | 材料中的数据文件路径或论文描述 |

## 防错规则（对应评分"结果正确性"）

1. **只引用存在的图**：figures 数组里的 id 必须能在 figures.json 找到。build/validate 都会拦截不存在的引用。讲到第三页却引用不存在的图 = 硬失败。
2. **编号对齐**：页面来源行的 `Fig. N` 必须等于 inventory 里该 id 的 number；不得把 fig2 的图配 fig3 的说明。
3. **数值/单位逐字搬运**：页面出现的每个数字都要能在原文（text.txt + 图注 + 表）中找到。validate 的 numeric-provenance 会列出找不到的数字，逐个核对或改正。单位（nm、eV、K、%、mol 等）随数字一起保留，不得换算改写。
4. **示意图 ≠ 实验数据**：方法示意/机理图标注"示意图"，不得声称它展示了测量值。
5. **他人结果 ≠ 本文结果**：related work 的基线只能作对比对象出现。
6. **结论措辞不升档**：原文 "suggests" 不写成 "proves"；"在 X 条件下" 的条件必须保留。
7. **图注与必要条件**：保留关键图注信息（样本量、温度、误差棒含义等）到来源行或备注。

## quote 的用法

- quote 是支撑该页 claim 的原文句子，逐字复制（可截断但不改写）。
- 一个 claim 若由多处证据共同支撑，列多条 evidence。
- 置信度：原文明确 = high；由图表推断 = medium；论文未明说而合理假设 = low/assumed（必须进 uncertainty）。

## 产物

`evidence_map.json`（assemble_result.py 自动生成）：每页 slide_id / claim / figures（含 resolved 标志）/ evidence / source_quotes。`resolved:false` 表示引用了不存在的图，必须修复。