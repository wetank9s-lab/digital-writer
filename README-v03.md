# Digital Writer V0.3 检索引擎（独立接入包）

不会覆盖原 dw.py，不修改 GitHub 原始资料。将本目录文件解压到 digital-writer 根目录（或在其他位置使用 --root 指定仓库）。需要 Python 3.11+ 和 SQLite FTS5，建议 Python 3.12。

## 1. 纯 CPU 关键词索引（无第三方 Python 依赖）

```powershell
py -3.12 dw_retrieval.py index
py -3.12 dw_retrieval.py status
py -3.12 dw_retrieval.py search "为什么越懂事越容易被忽略" --k 10
py -3.12 tests/test_retrieval.py
```

本地数据库 .dw-v03/index.sqlite。请将 .dw-v03/、__pycache__/、.venv/ 加入 .gitignore，不提交数据库。再次 index 按记录签名增量更新（包含元数据变更），删除已不存在的记录，删除的向量也会清理。索引事务出错会回滚，不覆盖输入。每次仍扫描源文件以检查变化。构建时需要确保完整仓库已同步，不在部分下载的目录上重建。

## 2. 数据接入
- metadata/manifest.jsonl 的旧库代表条目，与 attribution-overlay.jsonl 按 id 对应；优先读取 retrieval-text.jsonl 中明确的 id + text/retrieval_text 字段，否则从 Markdown 分离 YAML 和已知编号。
- kb/views、counter、style 中的 Markdown；无旧 manifest 时才扫描 kb/articles 作为回退。
- metadata/records.jsonl 必须存在，仅使用 content_type=original_answer_body 且 vector_primary=true 的记录。不索引模板摘要/模型分析。验证正文去全部空白字符 SHA-256 指纹。
- 分块 650 字符/90 字符重叠，优先段落末尾。start/end 是派生文本范围，不是原始文件字节位置，边缘空白可能被去除。
- 中文单字/双字及英文数字词 FTS5 BM25；查询优先双字；问题标题、主题进入词索引，题目标题适度加权。
- 分 answer / essay / excerpt 路召回；答案优先、短摘录默认约三成，候选不足可回填；按来源、作者、问题和完全相同/长片段包含限制重复。若 duplicate_relations.jsonl 提供 old_id、answer_id、relation_type（或 relation/type）则使用 exact_duplicate/excerpt_of 关系限制；不因 shared_quote 连通组全局排除。真实关系文件未在本次对话提供，需复核字段。
- 不以 collection_score 作为质量权重，不把未验证署名作为事实；结果保留来源、验证状态、评分方法、原始问题及可对应的抽检元数据。抽检关联使用 answer_id，真实文件待集成验证。

## 3. 可选向量与重排（需下载模型及依赖）
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-v03.txt
.\.venv\Scripts\python.exe dw_retrieval.py embed --batch 8
.\.venv\Scripts\python.exe dw_retrieval.py search "成年人为什么渐行渐远" --model --reranker --k 10
```
默认 BAAI/bge-m3、BAAI/bge-reranker-v2-m3。向量缓存存 SQLite，每批提交，按模型名与 chunk hash 复用，512 token 上限；如果换同名模型版本，需要清理该模型缓存或独立数据库。NumPy 分块精确向量搜索，每路关键词/语义各 Top50、RRF(k=60)、每路最多30候选可选 CrossEncoder 重排。模型尚未实际下载和跑通；CPU 较慢，16GB 内存下先运行关键词，嵌入 batch 8 或 4，重排按需运行。未装依赖时不要加 --model/--reranker。模型加载失败会显式报错，不伪装为混合检索。

## 4. 本地 MCP
只在本机 stdio 运行。不要将未认证端点暴露公网；这些记录与正文都未独立验证。
```json
{
  "mcpServers": {
    "digital-writer": {
      "command": "D:\\digital-writer\\.venv\\Scripts\\python.exe",
      "args": ["D:\\digital-writer\\dw_mcp.py"],
      "env": {"DW_ROOT": "D:\\digital-writer"}
    }
  }
}
```
按 Muse 客户端实际配置格式调整；工具 search_knowledge(query,k) 与 knowledge_status()。如已生成向量，可加环境变量 DW_EMBED_MODEL=BAAI/bge-m3，按需 DW_RERANK_MODEL=BAAI/bge-reranker-v2-m3。MCP 不用于上传原文，不自动写作、不对外发布，不绕过原有再分发审核。默认在本地返回参考片段和出处，不是已经核实的事实。

## 5. 验证范围
单元测试覆盖增量重建、删除、回滚、模板摘要排除、中文检索、YAML/编号剥离及分块覆盖。真实数据测试以用户已附旧资料 ZIP 和1000篇原始 answers.jsonl 重建测试用 records；不等于已对真实 GitHub cc87af16 的 records/派生文本/抽检关系执行验收。WorkBuddy 应在真实仓库运行 index/status/test 后检查文档数、结果来源、短句比例及候选重复，再运行20个现实选题。不要仅凭输出条数评价检索质量。

## 6. V0.3.1 更新（三模式、分路嵌入、Provider 抽象）

```powershell
.\.venv\Scripts\python.exe dw_retrieval.py config                       # 打印生效配置（dw-config.json + 环境变量）
.\.venv\Scripts\python.exe dw_retrieval.py embed --model BAAI/bge-small-zh-v1.5 --batch 16 --pool answer --pool essay
.\.venv\Scripts\python.exe dw_retrieval.py search "选题" --mode FAST|BALANCED|DEEP --k 10
.\.venv\Scripts\python.exe dw_retrieval.py search "选题" --mode DEEP --no-rerank
.\.venv\Scripts\python.exe dw_retrieval.py serve --host 127.0.0.1 --port 8765   # 本地 HTTP；未认证，勿暴露公网
```

- 默认 `dw-config.json`：`mode=BALANCED`、`embed_model=BAAI/bge-small-zh-v1.5`、`use_reranker=false`、`rerank_pool=20`（强制夹取 10..20）、`pool_quota` answer 0.6 / essay 0.1 / excerpt 0.3；`rrf_lexical_weight=1.0`、`rrf_semantic_weight=2.0`。
- 环境变量覆盖：`DW_MODE`、`DW_EMBED_MODEL`、`DW_RERANK_MODEL`、`DW_USE_RERANKER`、`DW_RERANK_POOL`、`DW_ENCODE_BATCH`、`DW_CPU_THREADS`；重排线程数用 `DW_RERANK_THREADS`（默认 8）。
- 降级（不伪装混合检索）：`degraded` + `degraded_reason`、`retrieved_mode=lexical_fallback`、`semantic_pools` / `partial_pools` / `lexical_only_pools`、`vector_coverage`；`ranking_weights.collection_score=0.0`。
- 切换向量模型：`idx.swap_embedding_model(new_model, provider, pools)` 只新增新模型标签的向量，不删除其它模型的向量；`embed` 可按模型与 chunk hash 增量续跑。
- 进程内复用：provider 缓存 `_CACHE` + 向量矩阵 `_VEC_CACHE` / 覆盖率 `_COV_CACHE` 均为模块级（跨 `Index` 实例共享，key 含 db 路径与 mtime）；`dw_mcp.py` 与 `serve` 在启动前于主线程预导入 `torch`/`sentence_transformers`（Windows 上 FastMCP 工作线程首次 import torch 会死锁，预导入后 BALANCED 首次 5.5s、温查约 0.3s）。
- 测试：`python -m unittest tests.test_retrieval -v` → 4/4 OK（含重排方向回归断言）。
