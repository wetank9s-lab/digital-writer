# 完整知乎回答区（下一批采集预留）

本目录用于保存**按完整问题与回答采集**的知乎回答，与 `kb/articles/` 下的短摘录、金句、片段分开标识。当前仅建立目录与字段规范，不包含任何示例或编造回答。

## 必填字段（YAML front matter）

| 字段 | 含义 | 要求 |
|---|---|---|
| `id` | 稳定唯一编号，建议 `ZHA-YYYYMMDD-NNNNNN` | 必填 |
| `question` | 完整问题标题（问题语境是检索的重要字段） | 必填，按页面可见原文记录 |
| `answer_body` | 回答正文 | 必填，作为 Markdown 正文原样保留 |
| `source_url` | 回答来源链接或回答 ID | 必填，按可见原文记录，不补造 |
| `author_display_name` | 回答者展示名称 | 必填，按可见原文记录，视为未核实展示名 |
| `published_date` | 可见的发表日期 | 必填；页面不可见时留空字符串并在 `date_visibility` 标注 `not_visible` |

## 建议字段

| 字段 | 含义 |
|---|---|
| `collected_date` | 实际采集日期 |
| `upvote_count` | 赞同数（仅记录可见值，不可见留空） |
| `source_status` | 来源与更新状态，如 `archived` / `edited` / `deleted` |
| `desensitized` | 是否已脱敏：`true` / `false` |
| `record_kind` | 固定 `complete_zhihu_answer`，用于与 `short_excerpt` 分路检索 |
| `attribution_status` | 固定 `unverified` |
| `question_context` | 问题补充描述或语境（仅页面可见时记录） |
| `author_url` | 回答者主页链接或 ID（可见时记录） |

见 `schema.json`。正文保留原始段落、换行与标点，不润色、不缩写；同一问题优先采集不同立场且有细节的回答。已脱敏与未脱敏回答必须分别标识，未经核实不得用于带具体作者署名的发布稿。

## 与现有知识库的关系

- Digital Writer V0.2 的固定扫描范围是 `kb/articles`、`kb/style`、`kb/counter`、`kb/views`；本目录暂不进入 V0.2 索引，避免污染现有短句库。
- 派生检索文本见 `metadata/retrieval-text.jsonl`（`kind` 区分 `short_excerpt`、`long_document`、`merged_answer`）；下一批完整回答入库时，建议新增 `kind: complete_zhihu_answer` 并带 `question` 字段分路检索。
