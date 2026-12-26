# Digital Writer V0.4.0 · WorkBuddy 写作接入包

解压后将 digital-writer-v04 文件夹放在仓库根目录，与 dw_retrieval.py 同级。无需覆盖 V0.3.1，不依赖 Muse，不增加模型或云 API。写作由 WorkBuddy 在自己的工作区里执行，writer.py 不会单独调用生成模型。启动时请让 WorkBuddy 阅读 WORKBUDDY.md。

## 直接发给 WorkBuddy

请阅读 digital-writer-v04/WORKBUDDY.md 并依次执行。用 V0.3.1 真实索引和 BALANCED 模式写第一篇《夜听｜那个总说“都行”的人》。使用 examples/brief.json 里的简报，另选开场和结尾，不要读取演示稿来改写。独立完成选材、正文、核查及一次朗读修订。交付全文、实际检索模式、来源编号与仍待确认的问题。保留本地文件，未经我确认不发布或提交。演示数据不得代替真实检索。

以后可直接给新题目，让 WorkBuddy 按同一个流程生成新的简报和任务目录。

## 文件与验收

- writer.py 使用 Python 3.11+ 标准库。真实检索需要原项目的 Python 环境和本地索引。Windows 终端建议使用 UTF-8。命令行分查询启动检索进程，简单可靠，但多次冷启动可能比常驻 MCP 慢。默认 300 秒单查询超时，不会悄悄切换模型。
- prepare 按角度轮流保留最多 10 条材料，限制重复来源、明确关联、同名作者及短摘录。references.json 有详细溯源信息，candidates.json 保留本次完整候选片段。run.json 报告查询状态、资料数及未覆盖角度。真实检索验收时确认 run.json 的 source 为 local_cli，结果能回指真实来源，并人工判断各角度是否相关。没有返回降级字段时不能推定覆盖率。
- .dw-v04 下各新任务目录内自动创建忽略全部内容的 .gitignore。不要强制添加这些文件到版本库。独立简报也请保存在受忽略的目录或仓库外。WorkBuddy 读取材料时使用其自身模型环境，本地检索不意味着撰稿全程离线。
- check 处理 Markdown 文件。仅对本次召回的文本片段做连续 18 个归一化字母数字或汉字的重合检查，不检查同义改写和未召回的材料。提示项留给编辑判断。退出码 2 为结构问题，1 为调用失败。不会预测朱雀检测分数。
- feedback 追加稿件哈希与编辑意见到 feedback.jsonl，不自动让旧反馈修改新稿。审阅人明确要求后才能记录 accept。可用 revise 或 reject。命令示例见下。
- 本包包含自编模拟素材、示例选材记录和原创演示稿。它们仅演示格式，不来自知乎，也不代表对用户风格的最终判断。工具没有直连 GitHub 或 WorkBuddy 账号。

```powershell
.\.venv\Scripts\python.exe digital-writer-v04/writer.py feedback revise "保留结尾，把第二段的解释改成动作" --out .dw-v04/first
```

## 离线冒烟测试

在 digital-writer-v04 文件夹内运行。无需真实索引，练习目录需尚不存在。不能用此测试代替真实库集成验收。

```powershell
py -3.12 tests/test_writer.py
py -3.12 writer.py prepare examples/brief.json --fixture examples/fixture.json --out demo-run
Copy-Item examples/choices.json,examples/draft.md -Destination demo-run
py -3.12 writer.py check --out demo-run
```

测试覆盖 CLI 子进程模拟、检索降级与缺少角度、关联去重、空返回、错误来源、连续文字重合、禁止演示稿入选和防止覆盖。样稿及模拟输入全部通过本地测试。真实仓库上的命令输出兼容性、模型延迟和写作质量待本机确认。
