# LogAgent · 有据可查的日志分析助手

**订单接口返回 500，前一行刚好出现数据库连接超时。两者有关联吗？还缺哪些证据？**

输入问题和应用日志，LogAgent 会整理报错上下文、按需检索故障手册，再给出**结论、逐条依据和下一步排查建议**。适合研发和运维人员做第一轮排查，最终判断交给工程师。

**Python · LangGraph · DeepSeek · FastAPI · BGE · Chroma · MCP**

[查看完整输入与响应](examples/timeout.json) · [查看证据截图](docs/images/log-evidence.png) · [本地安装及 MCP 接入](docs/guide.md) · [测试样例](tests/cases.json)

## 一次订单超时排查

下图展示一次真实的 `POST /ask` 调用。输入是三行合成日志，FastAPI 测试客户端调用了项目中配置的 DeepSeek 服务。图中 **HTTP 200** 是分析接口的状态，**500** 是被分析的订单接口错误。截图来自[示例报告](examples/report.py)，展示 API 返回结果。

![合成订单日志、模型结论和两条排查建议](docs/images/log-report.png)

同一请求 `R12` 确实记录了数据库连接超时和 HTTP 500。要判断根因，还需要区分连接池等待与 SQL 执行耗时。报告引用了[超时手册](knowledge_docs/01_timeout.md)和[连接池手册](knowledge_docs/07_connection_pool.md)，读者可以对照原文检查推断。

<details>
<summary><strong>展开查看三条日志证据和手册引用</strong></summary>

![三条证据分别对应原始日志摘录、文字说明及手册来源](docs/images/log-evidence.png)

</details>

## 如何让结论可以复核

| 环节 | 实现与取舍 |
| --- | --- |
| 定位报错 | [日志工具](agent_tools.py)返回行号、相邻行和相同原文的出现次数。时间戳不同的两行会分别计数。 |
| 查手册 | 10 篇故障手册按章节切成 40 段，用 BGE 生成 512 维向量并存入 Chroma。对超时、域名解析和权限错误，优先排入关键词命中的片段，再按语义距离排序。[查看检索实现](kb/retrieval.py) |
| 决定是否调用工具 | [LangGraph 工作流](agent.py)允许模型跳过工具或多次调用。每次请求最多 4 轮判断、6 次工具调用，总超时 180 秒。 |
| 核对回答 | [FastAPI 层](main.py)用 Pydantic 验证 JSON 结构，逐项检查引用文件是否来自本次检索、日志摘录是否出现在原始输入中。校验无法证明因果关系。 |

**两个调用入口**　应用可以通过 FastAPI 的 `POST /ask` 获取分析报告，也可以通过 [MCP Server](mcp_server.py) 直接调用 `inspect_logs` 与 `search_manuals`。后者通过 stdio 工作，不调用 DeepSeek。

## 怎么验证

**30 项离线测试通过**，覆盖文档处理、真实本地向量检索、工具调度、错误引用拒绝、接口行为和 MCP 客户端通信。离线测试使用模拟的大模型回复，单独的示例报告使用真实模型。

| [16 条样例](tests/cases.json) | 检查内容 |
| --- | --- |
| 12 条故障类型明确 | 预期手册在 12 条样例中均进入检索结果前三。这个指标只衡量该样本集的检索命中情况，不能推导根因诊断准确率。 |
| 3 条证据与引用边界样例 | 检查证据不足时的回答结构，以及对虚构手册和虚构日志摘录的拒绝。 |
| 1 条含糊的写入错误 | 用于人工观察，保留多种可能原因。 |

## 本地复现

只看运行结果可直接打开上面的[原始 JSON](examples/timeout.json)。若要在本机重建截图中的报告，在仓库根目录用 Python 3.11+ 执行下列命令，无需密钥或额外依赖。

~~~powershell
python -m examples.report
Invoke-Item .\.cache\report.html
~~~

要运行真实分析，请按[安装与配置说明](docs/guide.md)安装测试依赖、建立知识库并在本机配置密钥。运行以下命令会把示例问题和合成日志发送给配置的模型服务，可能产生费用。

~~~powershell
.\.venv\Scripts\python.exe -m examples.report --live
~~~

[详细文档](docs/guide.md)包含 API 用法、MCP 配置、离线测试、设计限制和排错步骤。

> 这是本地运行的排查辅助原型。请先对真实日志脱敏。服务不会执行修复命令，也没有生产环境的鉴权和审计保障。
