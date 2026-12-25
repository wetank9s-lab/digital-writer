# DW-ZHIHU-ALL-001 标准化知识库（V0.3）

1000 篇知乎回答的非破坏性标准化入库，供后续混合检索与向量化准备。

| 子目录 | 用途 | 对外状态 |
|---|---|---|
| `backup/` | 5 份原始 JSONL 的字节级备份 | 原始采集记录，保留不改 |
| `metadata/` | 标准化 answers / questions / insights / manifest | 公开元数据 |
| `abstracts/` | 1000 份独立摘要（观点、情境、矛盾、边界与来源） | 公开默认检索与摘要 |
| `full_text/` | 1000 份回答正文（YAML + 原样正文） | `redistribution_status: review_required`，再分发条件待核 |

统一检索入口在仓库根目录 `metadata/records.jsonl`（字段定义 `metadata/schema.json`）：`original_answer_body` 为唯一 `vector_primary: true`；`extractive_template_summary`（980）与 `model_analysis` / `model_analysis_summary`（20）分别标识，不混为同一质量等级，模板化摘要不作为主要向量文本。

全部署名、摘要与评分均为未核实候选（`verification_status: unverified`）；不得仅凭文本重合推断作者身份或作品归属，不得用于带具体作者署名的发布稿。抽检与校验见 `metadata/validation_report.md`、`metadata/sample_quality_review.jsonl`。
