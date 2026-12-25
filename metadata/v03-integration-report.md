# Digital Writer V0.3 检索引擎集成验收报告

## 0. 验收结论

| 项目 | 判定 | 说明 |
|---|---|---|
| 新增程序合并与 dw.py 保护 | PASS | `dw_retrieval.py`、`dw_mcp.py`、`tests/test_retrieval.py`、`queries-v03.json`、`README-v03.md`、`requirements-v03.txt` 合并至根目录；`dw.py` 零改动 |
| 真实元数据字段兼容性 | PASS | 4 份真实文件逐字段核对，无需修改接入适配器 |
| .gitignore 规则 | PASS | `.dw-v03/`、`.venv/`、`**/__pycache__/` 均生效 |
| 单元测试 | PASS | 2/2 通过（0.031s） |
| 首次全文索引 / 二次增量索引 | PASS | 35,533 文档 / 41,009 分块；二次 `updated=0, unchanged=35,533, deleted=0` |
| 1000 条 original_answer_body 入库 | PASS | 1000/1000 已索引，4,220 answer 分块 |
| 980 条模板化摘要排除 | PASS | 980/980 未索引；全部 1,020 条摘要/分析记录均未索引 |
| 20 个测试选题关键词检索 | PASS（含质量 HOLD） | 20/20 有结果，主题标签命中 Top3 16/20、Top10 17/20；无重复 |
| 可选依赖与 BGE-M3 / Reranker 实机功能 | PASS（功能） | 模型可加载、编码、重排，混合检索与重排实机跑通 |
| BGE-M3 全量向量索引 | **HOLD** | 实测仅写入 1,024/41,009 分块（79.5 chunks/min，全量预计 8.6 小时 CPU），未宣称全量完成 |
| 本地 MCP 工具调用 | PASS | stdio 调用 `knowledge_status` 与 `search_knowledge` 成功 |
| V0.2 回归 | PASS | `dw.py test` PASS、`dw.py demo` 正常 |

## 1. 输入与字段兼容性核对

| 真实文件 | 核对结果 |
|---|---|
| `metadata/records.jsonl` | 共 2,020 条；`original_answer_body` 且 `vector_primary=true` 1000 条；必需字段全通过；去空白 SHA-256 复算 1000/1000；`extractive_template_summary` 980 条且 `vector_primary=true` 为 0 |
| `metadata/retrieval-text.jsonl` | 34,545 行，覆盖 manifest 代表条目 34,534/34,534；`text` 字段有效 34,542 行 |
| `metadata/duplicate_relations.jsonl` | 210 对，`relation_type`/`old_id`/`answer_id` 与程序一致；`excerpt_of` 88 对旧 ID 全部在 manifest、新回答 ID 全部在 records |
| `metadata/sample_quality_review.jsonl` | 100 条，全部含 `answer_id`，与 records 的 100 条回答一一匹配 |

结论：`adapter_changes_needed=false`，未改动任何适配器或原始资料。

## 2. 索引构建与覆盖核验

| 指标 | 首次全文索引 | 二次增量索引 |
|---|---:|---:|
| 耗时 | 10.36s | 2.88s |
| updated / unchanged / deleted | 35,533 / 0 / 0 | 0 / 35,533 / 0 |
| documents / chunks | 35,533 / 41,009 | 35,533 / 41,009 |
| pools | answer 4,220 / essay 4,091 / excerpt 32,698 | 同左 |

- 回答正文 `1000/1000` 已索引；摘要与分析 `0/1020` 被排除（模板化摘要 0 条入库）。
- 代表条目 `34533/34534`：唯一未索引条目 `ZH-B-005286` 原正文仅含 `12、` 与 `---`，清洗后为空文本，按程序逻辑跳过；另 2 条空派生文本为合并组条目而非代表条目。
- 21 条回答附带 `related_sources`（对应 88 对 `excerpt_of` 所含 21 个唯一回答）；100 条回答附带 `quality_review` 抽检元数据。

## 3. 20 个测试选题（关键词模式，真实仓库索引）

汇总：召回 200 条（answer 120 / essay 20 / excerpt 60）；主题标签命中 Top3 16/20、Top10 17/20；来源 ID 重复 0、关系链接命中 0、文本包含 0；耗时中位数 49.225 ms、均值 47.95 ms、最大 82.68 ms。

| # | 选题 | 召回 | 分路(A/E/X) | 主题命中Top3/10 | 重复 | 耗时ms |
|---:|---|---:|---|---|---:|---:|
| 1 | 为什么越懂事的人越容易被忽略 | 10 | 6/1/3 | Y / Y | 0 | 68.19 |
| 2 | 一段友情只有自己主动维系还值得继续吗 | 10 | 6/1/3 | Y / Y | 0 | 82.68 |
| 3 | 如何拒绝别人又不伤害关系 | 10 | 6/1/3 | Y / Y | 0 | 46.97 |
| 4 | 为什么从无话不谈到无话可说 | 10 | 6/1/3 | Y / Y | 0 | 49.07 |
| 5 | 长期感情中如何保持尊重 | 10 | 6/1/3 | Y / Y | 0 | 32.16 |
| 6 | 一个人在陌生城市生活的孤独 | 10 | 6/1/3 | Y / Y | 0 | 66.45 |
| 7 | 独处和孤独有什么区别 | 10 | 6/1/3 | Y / Y | 0 | 49.38 |
| 8 | 总是在意他人评价如何停止内耗 | 10 | 6/1/3 | Y / Y | 0 | 45.14 |
| 9 | 接受平凡的自己 | 10 | 6/1/3 | N / N | 0 | 55.23 |
| 10 | 人生重要转折点后如何重新开始 | 10 | 6/1/3 | N / Y | 0 | 49.5 |
| 11 | 年纪大了为什么看淡得失 | 10 | 6/1/3 | N / N | 0 | 52.79 |
| 12 | 父母老去以后怎样相处 | 10 | 6/1/3 | Y / Y | 0 | 32.67 |
| 13 | 成年子女与父母的边界 | 10 | 6/1/3 | Y / Y | 0 | 25.82 |
| 14 | 人到中年为什么越来越疲惫 | 10 | 6/1/3 | Y / Y | 0 | 51.75 |
| 15 | 普通人的家庭与工作的压力 | 10 | 6/1/3 | N / N | 0 | 47.23 |
| 16 | 职场中总是被同事要求帮忙 | 10 | 6/1/3 | Y / Y | 0 | 32.19 |
| 17 | 善意和人情世故的区别 | 10 | 6/1/3 | Y / Y | 0 | 17.86 |
| 18 | 多年以后才释怀的遗憾 | 10 | 6/1/3 | Y / Y | 0 | 30.38 |
| 19 | 如何面对离开的人与错过的关系 | 10 | 6/1/3 | Y / Y | 0 | 63.18 |
| 20 | 普通人生活中的微小幸福 | 10 | 6/1/3 | Y / Y | 0 | 60.38 |

主题标签命中仅适用于 V0.3 回答记录（旧 34,534 条摘录无 topic 字段）；未命中 3 题为代理指标，不等同人工相关性判断。完整逐条来源、作者、验证状态与分块定位见 `metadata/v03-query-benchmark.json`。

## 4. 可选模型、向量索引与 Reranker 实机测试

环境：Python 3.13、20 CPU、`torch 2.16.0+cpu`（CPU 版）、14 torch 线程、16GB 级内存约束；`.venv` 安装 `numpy 2.5.5`、`sentence-transformers 5.7.0`、`transformers 5.27.1`、`mcp 1.30.0`、`torch 2.16.0+cpu`。

| 测量项 | 结果 |
|---|---|
| BGE-M3 首次加载（含下载） | 343.72s；缓存后 9.37s |
| BGE-M3 编码吞吐（batch16，512 token 上限） | 88.3 chunks/min；实测向量写入 79.5 chunks/min |
| BGE-M3 内存/CPU | 加载后 RSS 722.7 MB；编码平均 RSS 2022.3 MB、峰值 2328.2 MB；进程 CPU 737.0%、系统 CPU 50.9% |
| BGE Reranker 首次加载（含下载） | 701.89s；缓存后 9.89s |
| Reranker 吞吐（batch16） | 96.6 pairs/min；RSS 2921.5 MB、CPU 747.4% |
| 真实索引向量写入 | 1024/41009 分块（781.96s，64 批×16）；全量预计 8.6 小时 |
| 混合检索 `search --model` | 18.29s，mode=hybrid，返回 10 条 |
| 混合检索 + Reranker | 126.04s，mode=hybrid、reranked=True，Top5 rerank_score [0.9822, 0.9755, 0.9484, 0.9237, 0.9165] |
| 关键词 + Reranker | 117.54s，mode=lexical、reranked=True |

**HOLD**：BGE-M3 仅写入 1,024/41,009 分块（2.5%），向量分路只覆盖已写入分块；未对全量语料完成语义索引，不得宣称全量混合检索已验收。CPU 全量约需 8.6 小时，建议后续在具备 GPU 的环境执行 `dw_retrieval.py embed --batch 8`。

## 5. 本地 MCP 与 V0.2 回归

- MCP stdio 调用 `dw_mcp.py`：工具列表 ['search_knowledge', 'knowledge_status']；`knowledge_status` 73.84 ms（documents=35533）；`search_knowledge` 968.7 ms（返回 5 条，mode=lexical）。判定 **PASS**。
- V0.2 回归：`python dw.py test` 输出 PASS（导入、增量、反例、选题、溯源、空结果、修改、删除、错误编码）；`python dw.py demo` 正常输出。判定 **PASS**。

## 6. 安全与交付

- `.gitignore` 已忽略 `.dw-v03/`、`.venv/`、`**/__pycache__/`；未提交模型权重、虚拟环境、SQLite 数据库、Cookie、身份凭证或缓存。
- `docs/benchmark-v03-fixture.json` 为源包自带的夹具基准（非真实仓库结果），仅作参考；真实 20 选题结果见 `metadata/v03-query-benchmark.json`。
- 交付文件：`dw_retrieval.py`、`dw_mcp.py`、`tests/test_retrieval.py`、`queries-v03.json`、`README-v03.md`、`requirements-v03.txt`、`.gitignore`、`README.md`（更新）、`docs/benchmark-v03-fixture.json`、`metadata/v03-query-benchmark.json`、`metadata/v03-integration-report.md`。

## 7. 失败与不兼容项汇总

1. 字段兼容性：无失败，无需适配器改动。
2. 1 条代表条目（ZH-B-005286）正文为空被跳过，属源数据边界，非程序错误。
3. 全量 BGE-M3 向量索引未完成（HOLD），已如实记录 1,024/41,009 覆盖与 8.6 小时预估。
4. 20 选题中 3 题主题标签 Top10 未命中（代理指标）；V0.2 固定扫描目录仍不含 V0.3 新入口。
