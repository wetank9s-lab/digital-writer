# Digital Writer

数字作者工作台：本地 SQLite FTS5 检索与写作材料整理（V0.2），叠加知乎素材知识库 V1 / V1.1 与 DW-ZHIHU-ALL-001 全量回答 V0.3。

[新对话写作入口](START_HERE.md)（V0.9 试行：跨对话起始说明、参考资料与 WorkBuddy 交接流程）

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

## V0.3 检索引擎接入（独立旁路，不覆盖 dw.py）

```powershell
py -3.12 dw_retrieval.py index
py -3.12 dw_retrieval.py status
py -3.12 dw_retrieval.py search "为什么越懂事越容易被忽略" --k 10
py -3.12 tests/test_retrieval.py
```

- 详见 `README-v03.md`；本地数据库 `.dw-v03/index.sqlite` 已在 `.gitignore` 中，不入库。
- 实机验收：`metadata/v03-integration-report.md`、`metadata/v03-query-benchmark.json`；关键词索引覆盖 35,533 文档 / 41,009 分块（1,000 条回答正文入库、980 条模板化摘要排除），20 选题与 MCP stdio 工具调用通过，V0.2 回归通过。
- 可选向量与重排：在 `.venv` 安装 `requirements-v03.txt` 后运行 `dw_retrieval.py embed --batch 8` 与 `search --model --reranker`。BGE-M3 / Reranker 功能已实机跑通，但 CPU 全量向量索引仅完成 1,024/41,009 分块，状态 **HOLD**，不得宣称全量语义检索已验收。

## V0.3.1 轻量化检索优化（性能与模型对比）

```powershell
.\.venv\Scripts\python.exe dw_retrieval.py status --model BAAI/bge-small-zh-v1.5
.\.venv\Scripts\python.exe dw_retrieval.py embed --model BAAI/bge-small-zh-v1.5 --batch 16 --pool answer
.\.venv\Scripts\python.exe dw_retrieval.py search "为什么越懂事的人越容易被忽略" --mode BALANCED --k 10
.\.venv\Scripts\python.exe dw_retrieval.py search "..." --mode DEEP --reranker      # 可选重排（CPU 慢）
.\.venv\Scripts\python.exe dw_retrieval.py config
```

- 三种检索模式：`FAST`（纯 FTS5 关键词，中位 ~50ms）/ `BALANCED`（FTS5 + 轻量中文 Embedding + 加权 RRF，中位 ~204ms）/ `DEEP`（混合 + 可选 CrossEncoder 重排，rerank 仅对全局 Top 10–20 候选，CPU 中位 ~17s）。配置见 `dw-config.json`；`DW_MODE` 等环境变量可覆盖。
- 默认模型：`BAAI/bge-small-zh-v1.5`（512 维，**41,009/41,009 分块 100% 向量覆盖**）；`BAAI/bge-base-zh-v1.5`（41,009/41,009 100%）与 `BAAI/bge-m3`（9,223/41,009 = 22.5%，**部分覆盖**）的对比数据见 `metadata/v0.3.1-model-comparison.md`。原有的 `BAAI/bge-m3` 模型与 1,024 条已生成向量保留未删除（BGE-M3 全量向量索引为 **HOLD**）。
- 分路向量化：`embed --pool answer|essay|excerpt`（可重复）；`status`/`search` 回传各分路向量覆盖率 `vector_coverage`；某分路缺向量时该路自动退回关键词并标 `degraded=true` 与 `degraded_reason`。
- 进程内模型复用（`dw_retrieval._CACHE`，向量矩阵 `_VEC_CACHE`/覆盖率 `_COV_CACHE` 为模块级跨实例共享），MCP（`dw_mcp.py`）与本地 HTTP `serve`（默认仅 `127.0.0.1:8765`）不会每次重新加载模型；两者启动前在主线程预导入 torch（避免 Windows 上 FastMCP 工作线程首次 import 死锁）。`serve` 未认证，不得暴露公网。
- Provider 接口预留：`EmbeddingProvider` / `RerankerProvider`，`embed_provider`/`rerank_provider` 以 dotted-path 配置切换本地与云端；本轮未购买云服务、未调用付费 API、未部署公网服务。
- 报告：`metadata/v0.3.1-performance-report.md`、`metadata/v0.3.1-model-comparison.md`。未通过/未完成的测试不标 PASS（BGE-M3 全量为 HOLD）。

