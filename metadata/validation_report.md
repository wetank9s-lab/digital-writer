# Digital Writer V0.3 入库校验报告

## 0. 结论

**PASS（标准化入库与派生检索数据通过校验）**；**HOLD**（署名与正文再分发条件、模板化摘要质量、外部事实声明、V0.2 尚未接入新检索入口）。抽检 100 篇中 40 篇标记待复核，**0 篇删除**。

## 1. 原始数据保护

| 备份 | 原始文件 | 字节一致 |
|---|---|---|
| `kb/answers/v0.3/backup/answers.jsonl` | `answers (2).jsonl` | PASS |
| `kb/answers/v0.3/backup/insights.jsonl` | `insights (2).jsonl` | PASS |
| `kb/answers/v0.3/backup/manifest.jsonl` | `manifest (2).jsonl` | PASS |
| `kb/answers/v0.3/backup/questions.jsonl` | `questions (1).jsonl` | PASS |
| `kb/answers/v0.3/backup/overlap-review.jsonl` | `DW-ZHIHU-ALL-001-overlap-review.jsonl` | PASS |

- 1000 篇采集回答、1000 条 insights、1000 条 manifest、804 个问题、210 对重合候选全部字节级备份。
- 现有 34,534 份 Markdown、原始来源与 V1.1 署名规范化覆盖层保持不变；不因提炼质量不足删除原始回答。
- 公开仓库默认保存来源、独立摘要与元数据（`kb/answers/v0.3/abstracts/`、`metadata/`）；回答正文单独保存于 `kb/answers/v0.3/full_text/`，每条标 `redistribution_status: review_required`，再分发条件待核。

## 2. 元数据标准化

| 要求 | 结果 |
|---|---|
| 统一回答 ID、问题 ID、来源 URL、作者字段 | `answer_id`/`question_id` 全部字符串；`source_url`、`author_raw`、`author_normalized` 统一 |
| 所有 ID 为字符串 | PASS（1000/1000 回答、804/804 问题、1000/1000 insights） |
| 统一 `quality_scores` 中英文维度 | 20 条英文键 → 中文六维度（主题相关性, 思想深度, 来源完整性, 生活细节, 表达质量, 观点独特性），980 条原中文键；保留 `quality_scores_raw` |
| `content_sha256` 算法明确 | 去除全部空白字符后计算 SHA-256；1000/1000 复算一致 |
| 785 条占位 `0` 规范为 `null` | `answer_count_raw: 0` 保留，新 `answer_count: null`（785/785） |
| 新增 `scoring_method` | 首批 20 条 `model_analysis`，后续 980 条 `heuristic` |
| 保留原评分，不伪造语义分 | `collection_score` 保留原 `quality_total`；`semantic_quality_score: null`（未验证） |
| 980 条 insights 标 `extractive_template`、20 条标 `model_analysis` | PASS，质量等级不混同 |

## 3. 跨知识库去重（210 对）

| 关系类型 | 数量 | 依据 |
|---|---:|---|
| `exact_duplicate` | 0 | 规范化全文完全相等（本次 0 对） |
| `excerpt_of` | 88 | 规范化全文包含关系：86 对旧条目包含于新回答、2 对新回答包含于旧条目 |
| `partial_overlap` | 2 | ≥3 个 32 字锚点且字符比 ≥0.15 |
| `shared_quote` | 120 | ≥2 个 32 字锚点、低字符比，共享引文/段落 |
| `unrelated` | 0 | 无足够锚点（本次 0 对） |

共 20 个重复连通组、216 个节点（183 个旧 ID + 33 个新回答 ID），明细 `metadata/duplicate_relations.jsonl`。所有 210 条 `action_raw` 均为 `review_not_delete`；明确 `author_inference: prohibited_from_text_overlap`，不凭文本重合推断作者身份或作品归属，不删除原始资料。

## 4. 派生检索数据

`metadata/records.jsonl` 共 2,020 条：
- `original_answer_body`: 1,000
- `model_analysis_summary`: 20
- `model_analysis`: 20
- `extractive_template_summary`: 980

`original_answer_body` 为唯一 `vector_primary: true` 的主要向量文本；`extractive_template_summary` 不作主要向量文本；`model_analysis` 与 `model_analysis_summary` 单独标识。字段定义见 `metadata/schema.json`；未经独立验证字段保持 `unverified` / `null`。

## 5. 分层抽检（100 篇）

按 10 主题 × S/A/B 共 30 层、种子 20261225 比例分层抽取 100 篇；评级分布 S 46 / A 35 / B 19。

| 检查项 | 通过 | 需复核 |
|---|---:|---:|
| `topic_relevance` | 89 | 11 |
| `body_completeness` | 100 | 0 |
| `summary_accuracy` | 99 | 1 |
| `life_situation` | 95 | 5 |
| `viewpoint_alignment` | 100 | 0 |
| `external_facts_verified` | 77 | 23 |
| `score_reliability` | 100 | 0 |

硬性检查失败 17 篇，外部未核实事实声明 23 篇，合计 **40 篇标记待复核**（`metadata/sample_quality_review.jsonl`），**删除 0 篇**。主题相关性 11 篇为关键词规则未命中，需人工确认是否属主题边界；生活情境 5 篇、摘要准确性 1 篇亦保留待复核；正文完整性、观点对齐与评分可靠性均 100/100。

## 6. 输出清单与环境

- 标准化知识库：`kb/answers/v0.3/`（backup / metadata / abstracts / full_text）
- `metadata/records.jsonl`、`duplicate_relations.jsonl`、`schema.json`、`validation_report.md`、`sample_quality_review.jsonl`
- `README.md`（更新）、`metadata/project-tree-v0.3.txt`、`metadata/retriever-version.json`
- 现有检索程序：`dw.py` 版本 Digital Writer 0.2（Python 3.11+ / SQLite FTS5 / 扫描 `kb/{articles,views,counter,style}`；嵌入模型 BAAI/bge-small-zh-v1.5、重排模型 BAAI/bge-reranker-base）。**V0.2 尚未接入 V0.3 新入口**。
- 未提交任何 Cookie、身份凭证、缓存、向量模型权重或本地数据库临时文件。

## 7. 风险与待办（HOLD）

1. `full_text/` 回答正文再分发条件逐条待核；对外发布前须确认授权与脱敏。
2. 980 条 `extractive_template` 摘要为模板化机器抽取，不等同于首批 20 条模型分析，不可混用为同一质量等级。
3. 抽检 40 篇待复核（含 23 条外部事实声明、11 条主题相关性规则未命中）；不删除，待人工判定。
4. 下一步：将 `records.jsonl` 接入混合检索与向量化，按 `vector_primary` 与 `question_title` 分路召回，并用 20 个现实生活题目检验召回。
