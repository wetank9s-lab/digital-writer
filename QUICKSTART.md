# Digital Writer 0.2 · GitHub 版

整个 ZIP 解压到一个新文件夹。把里面的文件放入 digital-writer 仓库根目录，让 dw.py 和已有的 README.md 同级。保留 .github、.gitignore 和 .gitkeep 文件。若本地已有同名文件，请先比较差异。本包没有改动已有 README.md。不要把 ZIP 当作唯一文件上传。

## 第一次启动

需要 Python 3.12 和带 FTS5 的 SQLite。基础模式不依赖第三方库。Windows 双击 start.cmd，或在仓库根目录打开 PowerShell 运行下列命令。

```powershell
py -3.12 dw.py test
py -3.12 dw.py demo
py -3.12 dw.py init
py -3.12 dw.py gui
```

前两条使用临时数据。出现 PASS 后，demo 应显示陪诊、兄妹分工和换班的材料。把真实文章放入 `kb/articles/作者名/文章名.md` 或 `.txt`，点击「更新索引」，再点「写作材料」。没有开发者密钥时，点「复制」粘贴到 Muse。更多用法见源码之后。

demo 使用临时数据，不会导入演示文章。第一次打开界面需要先放入你自己的文章。图形界面需 Tcl/Tk。无图形桌面的服务器用 python3 dw.py test 和 python3 dw.py demo。

## 上传与检查

项目已有本地副本时，在根目录检查要提交的文件。先保存好自己的 README.md 和其他本地修改。只把准备公开的资料放入 kb。

```powershell
git status --short
git add dw.py start.cmd persona.md kb docs .github/workflows/check.yml .gitignore QUICKSTART.md requirements-semantic.txt requirements-mcp.txt mcp.example.json
git diff --cached --stat
git commit -m "Add Digital Writer 0.2 starter"
git push origin main
```

若仓库启用 Actions，提交后看 Writer smoke test 的两项结果。工作流只做基础自测，不调用付费接口，不会自动发布作品。

# 资料怎么放

扫描范围固定为 `kb` 下的四个目录。每篇一个 UTF-8 的 Markdown 或 TXT 文件，单文件上限 8 MiB。其他目录、隐藏文件和符号链接不进入检索。把起步包的资料按用途复制到相应目录，保留原编号。不要把整包放进 articles。

| 位置 | 示例或用途 |
|---|---|
| persona.md | 你的作者底稿。始终加载开头 1,600 字符，删掉不认可的默认设定 |
| kb/articles/作者甲/篇名.md | 其他作者文章。第一层子目录是作者，跨主题不复制 |
| kb/views/编号_观点.md | 主编已确认的判断，建议标出适用条件 |
| kb/counter/编号_反例.md | 与常见结论不一致的材料 |
| kb/style/夜听长文/0064_题目.txt | 93 篇写作参考可按栏目放到这里。24 篇盲评稿留在目录外 |

新文章放进仓库后手动更新索引。只更新新增、修改、删除的文件。默认比较文件大小和修改时间，若同步软件保留了时间戳，用 `index --verify` 重新核对内容哈希。程序按段落和句号切到约 360 字，以上下文中的路径和片段序号回查。相同字节的文章在结果中合并。同一已标注作者最多选两篇。反例、观点和范文只有进入候选集才会保留。双字索引对单个汉字检索支持有限。

# 每日操作

```powershell
py -3.12 dw.py index --verify
py -3.12 dw.py status
py -3.12 dw.py search "陪诊 家庭分工"
py -3.12 dw.py brief "总替家里人改约的那个人"
py -3.12 dw.py brief "别急着替人报喜" --short
```

初次没有真实资料时请用 demo。无匹配会停止，改用两个以上具体词组。输出材料和草稿在个人主目录的 `.digital-writer` 下，status 会打印实际目录。生成的索引和草稿不会随公开仓库提交。数据库是可重建缓存，删除它之前请单独保留 out 内的稿件。修改 persona.md 后重新取材料即可，无需重建。

# 备选一 · 开启语义检索和重排

先测基础检索。若常常换个说法就找不到文章，再启动下面的 CPU 模式。需要访问模型下载站，初次安装和建库耗时取决于网络和文章数。Windows 用同一个虚拟环境运行扩展命令。可以先仅装向量模型并省略 --rerank。第一次启用重排会下载独立模型。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install "sentence-transformers>=4,<6" numpy
.\.venv\Scripts\python.exe dw.py embed
.\.venv\Scripts\python.exe dw.py search "谁总为家庭牺牲自己的时间" --semantic
.\.venv\Scripts\python.exe dw.py gui --semantic --rerank
```

embed 先增量更新文本，再按 128 段一批落盘，失败可重跑。启用语义后，更新文章仍需要运行 embed 补充向量。保持模型版本不变。更换同名模型权重后另建缓存重新编码。仅用 --rerank 时对关键词候选重排，无需提前编码全库。该版本的向量检索会分批算全库相似度，降低内存峰值，耗时仍随规模增加。每路取 48 条，RRF 合并后取最多 32 条参加可选重排，最终选最多 8 篇。此配置是试验起点。不要把 .venv 目录提交到 Git。

# 备选二 · 用 Meta Model API 直接出稿

仅持有 Muse 聊天帐号时用复制模式。命令行 write 会将选题、作者底稿和入选片段发往 Meta Model API，可能产生费用。它在交互终端中用隐藏输入询问 API 密钥。图形界面的 API 按钮需要在启动之前通过本机环境设置 MODEL_API_KEY。默认模型 muse-spark-1.3，若开发者账户可用模型不同，设置 DW_MODEL。API 错误时仍可继续用 brief。命令行会先保存材料再调用。生成结果须人工审校。

```powershell
py -3.12 dw.py write "那个总有空的人"
```

接口与模型参考 [Meta 开发者文档](https://dev.meta.ai/resources/blog/build-with-muse-spark)、[Muse Spark](https://dev.meta.ai/docs/muse-spark)、[BGE 中文向量模型](https://huggingface.co/BAAI/bge-small-zh-v1.5)、[BGE 重排模型](https://huggingface.co/BAAI/bge-reranker-base) 和 [SQLite FTS5](https://www.sqlite.org/fts5.html)。

# 备选三 · 本机 MCP 或腾讯云

在已建立的虚拟环境安装 MCP。将下面的 JSON 合并到支持 stdio 的客户端配置，修改两个绝对路径。也可以在 args 末尾加 --semantic 或 --rerank。MCP 只提供 search_articles、get_passage 与 writing_brief，不开放网络端口、写入资料或调用计费 API。先运行 index。启动后终端等待客户端进行协议交互属于正常现象。

```powershell
.\.venv\Scripts\python.exe -m pip install "mcp>=1.12,<2"
```

```json
{
  "mcpServers": {
    "digital-writer": {
      "command": "C:/work/digital-writer/.venv/Scripts/python.exe",
      "args": [
        "C:/work/digital-writer/dw.py",
        "mcp"
      ]
    }
  }
}
```

腾讯云先作为可选的第二台检索机。下面假设 Linux 服务器已安装 Git 与带 FTS5 的 Python 3.11+，并且你已经把源码和资料提交到公开仓库。使用自己的 SSH 会话操作。首次 clone，以后在目录内用 git pull --ff-only，再运行 index。两端各自从同一份原文重建缓存，无需复制数据库。当前没有公网服务，域名无需解析。需要多端同时访问时再加 HTTPS、身份验证和限流。

```bash
git clone https://github.com/wetank9s-lab/digital-writer.git
cd digital-writer
python3 dw.py test
python3 dw.py index
python3 dw.py brief '老人复诊，手足怎样轮流照料'
```

## 判断是否需要升级

用相同的 20 个实际题目依次比较默认检索、--semantic、--semantic --rerank。每题先标出值得参考的作品和一个反例。看前五条命中、不同作者数量、误引率和等待时间。分别记录模型首次加载和已加载后的速度。若语义检索能补回关键词漏掉的文章，保留向量。如果重排没有改善前五条，就先关闭。若分批全库计算的等待时间影响写作，再评估 HNSW 或独立向量服务。

## 交付检查

源码沿用 V0.2 版本。打包环境未能启动 Python，未完成运行验证。请先看 test 是否显示 PASS。仓库不含模型、真实文章、私人资料、密钥或已生成的数据库。
