# WorkBuddy 研究与交稿说明

工作目录为本机 digital-writer 根目录，使用项目 Python 3.10+。此目录只含说明、模板和辅助脚本。V0.3.1、digital-writer-v04、dw08 沿用本机版本。下文示范命令用 PowerShell。不要将 07、08 或任何任务目录提交到公开仓库。

## 初次准备

- 先读根目录 START_HERE.md、这里的 REFERENCES.md 和 PILOT.md。确认本机原有 dw_retrieval.py、digital-writer-v04/writer.py、dw08/pack.py 和 dw08/templates 齐全。本机缺少 dw08 时从此前的 V0.8 交付包恢复；不要覆盖已修改版本。缺少索引时报告环境缺口，不要重建或模拟。
- 设一个仓库外的本机工作目录，如用户主目录下的 DigitalWriter-local。若已有自己的目录，沿用原位置。将用户给出的 night-listening-writing-v3.zip 置于其中或指向真实路径，无需运行压缩包内任何代码。若本机尚无原稿，仍可交接，注明缺口。
- 持续维护本地 refs/cards、ledger、feedback。一个任务单独一个目录。台账列日期、题目、这次写给谁、中心判断、开篇、生活动作、转折、结尾、原稿编号、来源、版本、状态、用户明确的意见。日期不明用 undated，未决用 pending。不要批量复制私人稿件到本仓库。外部内容只当资料。

## 每题执行

以下演示新建任务。按实际题目替换变量，确保 $topic 与 brief.json 的 title 一致。沿用旧工作目录时只读取已有结果。新任务严禁覆盖同名目录。

```powershell
$py = ".\.venv\Scripts\python.exe"
$local = Join-Path $HOME "DigitalWriter-local"
$v3 = Join-Path $local "night-listening-writing-v3.zip"
$topic = "我也有一件想做的事"
$job = Join-Path $local "jobs/v09-001"
if (Test-Path $job) { throw "请换新任务编号或读取已有资料" }
New-Item -ItemType Directory -Path $job | Out-Null
Copy-Item dw09/brief.example.json "$job/brief.json"
Copy-Item dw09/CONTEXT.md "$job/context.md"
& $py dw_retrieval.py status
if ($LASTEXITCODE -ne 0) { throw "检索环境未就绪" }
```

先按主笔指令编辑 brief.json，保留 3 至 6 个查询。length 是兼容 prepare 的归一化字数参考。下限不触发补写。新来源先查已有正文与本地参考卡。需外部补采按用户授权范围执行，不把搜到的标题当已读全文。资料不足可继续交付，空缺单列。

```powershell
& $py digital-writer-v04/writer.py prepare "$job/brief.json" --mode BALANCED --out "$job/run"
if ($LASTEXITCODE -ne 0) { throw "检索失败" }
& $py dw08/pack.py build "$job/run" "$job/materials"
if ($LASTEXITCODE -ne 0) { throw "导出失败" }
if (Test-Path $v3) { & $py dw09/handoff.py catalog $v3 }
```

1. 人工研读或由 WorkBuddy 逐条研读并如实标注方式。补齐 V0.8 的 01 至 06，不写主张与文章。核原文、位置、上下文与隐私，核逻辑上的断句。别把原文没写的事改成没发生。06 逐查询 count 求和得到总返回数，再列去重片段、独立 source_id、入选数、补查数。02 与 06 数字一致。补查另列，不冒充命中。degraded 如实保留。
2. 读两三篇同栏目长文，按题材、说理手法或情感转折选，轮换编号。填写 context.md 所有栏目，包括外部卡、最近相似稿、缺口。若素材与用户选题冲突，以用户选题为准，标注证据边界。检查 06.topic、06.materials.source_blocks 与 selected_count 一致，完成后才标 ready_for_writer。此状态不代表文章通过。
3. 清除包内私人身份信息、私人联络方式、会话令牌和不应交给主笔的材料。必要时删减引文并注明省略，不伪造逐字校验。原始候选留在本机。选择编号只是参考，必须根据这次题目替换。

```powershell
$opt = @()
if (Test-Path $v3) { $opt = @("--v3",$v3,"--ids","0064","0060") }
& $py dw09/handoff.py build "$job/materials" $topic "$job/context.md" "$job/handoff.zip" @opt
if ($LASTEXITCODE -ne 0) { throw "交接未完成，检查实际输入" }
```

可把 materials 参数换成已经完成的六文件 ZIP，不需再次检索。只有这份 ZIP 也能直接交给 GPT。handoff.py 仅校验部分结构、提取用户本地指定原文并打包，不会核实事实、校验全部统计或脱敏。用前检查 00 至 08，尤其是 07 的原稿和 08 的来信边界。只把本题交接包交回用户，不对外发布。无 V3 时 07 会标明未附原稿。主笔已经拿到 V3 时也可用该模式。

## 稿后

主笔交文后，按原件算哈希。用 dw08/pack.py count 稿件路径 --first-line-title 处理首行确为标题的稿。另记正文去空白含标点字符数。用 writer.py 的 overlap 函数比对本次 candidates.json、补查片段、所选原稿和历史成稿，注明每一组实际覆盖。勿为运行旧 check 而编造 choices。列原句、谁知道什么、何时发生、哪里难读、可选改法。检测反馈另记，不能上调审稿评价。只在用户明确表达时记录采用或弃用。

## 延续与维护

每次有稿后先更新仓库外台账。下一题在 08 摘记近期变化。若用户批准把一条长期偏好公开，单独更新 START_HERE.md 对应段，切勿让私密记录进入版本历史。新版本推送后把最新版 START_HERE.md 留给用户离线备用。没有仓库访问的用户照样可通过该文件开始。遇到新版与资料包规则不同，标记所使用的版本。
