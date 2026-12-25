# Digital Writer

数字作者工作台：本地 SQLite FTS5 检索与写作材料整理（V0.2），叠加知乎素材知识库 V1 / V1.1 与 DW-ZHIHU-ALL-001 全量回答 V0.3。

## 当前结构

| 路径 | 内容 |
|---|---|
| `dw.py` | V0.2 检索与写作主程序（Python 3.11+，SQLite FTS5） |
| `start.cmd` / `QUICKSTART.md` | Windows 启动与快速上手 |
| `sources/` | V1 两份知乎原始合集（未修改） |
| `kb/articles/` | 34,534 份 V1 Markdown 条目（原始正文、原始署名与路径保持不变） |
| `kb/answers/README.md`、`schema.json` | 完整知乎回答字段规范（问题、正文、来源链接、作者展示名、可见发表日期） |
| `kb/answers/v0.3/` | 1000 篇 DW-ZHIHU-ALL-001 标准化知识库：backup（原始备份）、metadata、abstracts（公开摘要）、full_text（正文另存，再分发待核） |
| `tools/normalize_authors.py` | V1.1 署名规范化可复跑脚本 |
| `metadata/manifest.jsonl` 等 | V1 清单、重复与待核查 |
| `metadata/attribution-overlay.jsonl`、`manifest-v1.1.jsonl`、`retrieval-text.jsonl` | V1.1 署名规范化覆盖层与派生检索文本 |
| `metadata/records.jsonl`、`duplicate_relations.jsonl`、`schema.json` | V0.3 统一检索数据、210 对跨库关系与 schema |
| `metadata/v1.1-report.md`、`validation_report.md`、`sample_quality_review.jsonl` | V1.1 与 V0.3 审核报告及抽检明细 |
| `metadata/project-tree-v0.3.txt`、`retriever-version.json` | 目录树与检索程序版本说明 |

## 使用与边界

```powershell
py -3.12 dw.py test
py -3.12 dw.py demo
py -3.12 dw.py init
py -3.12 dw.py gui
```

- V0.2 固定扫描 `kb/articles`、`kb/views`、`kb/counter`、`kb/style`；它依据目录决定作者并把 YAML 与正文一起索引，**不认识 V1.1 覆盖层与 V0.3 records.jsonl**。
- V0.3 混合检索与向量化请读取 `metadata/records.jsonl`（`schema.json` 定义字段）：仅 `original_answer_body` 为 `vector_primary: true`；980 条 `extractive_template` 摘要与 20 条 `model_analysis` 分别标识。
- 全部署名与摘要均为**未核实候选**（`verification_status: unverified`）；不得仅凭文本重合推断作者身份或作品归属，不得用于带具体作者署名的发布稿。
- 回答正文另存于 `kb/answers/v0.3/full_text/`，标 `redistribution_status: review_required`；对外再分发前须确认授权与脱敏。
- 未提交 Cookie、身份凭证、缓存、向量模型权重或本地数据库临时文件。
