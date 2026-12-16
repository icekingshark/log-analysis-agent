# LogAgent 使用与开发指南

这是一个 Python 日志分析项目。通过 `POST /ask` 提交问题和日志，可获得 DeepSeek 生成的结论、依据和排查建议。
其他应用也可以通过 MCP 直接调用 `search_manuals` 检索故障手册，或调用 `inspect_logs` 整理报错和上下文。

**项目尚未上线。分析结果仅供排查参考，具体原因仍需结合实际环境验证。**

## 能做什么

- POST `/ask` 接收 `question` 和 `logs`，返回固定的「结论、依据、建议」。
- 10 篇 Markdown 故障手册，目前分为 40 段，每段记录来源文件和章节。
- 本地 BGE 中文模型把文字变成方便比较意思的数字；Chroma 保存这些数字、原文和来源。
- 检索先让关键词命中的段落靠前，再按意思的接近程度排列。
- LangGraph 让模型自己选择检索手册或整理日志，也允许多次调用或不调用工具。
- `mcp_server.py` 通过 stdio 提供 MCP 工具 `search_manuals` 和 `inspect_logs`，复用 `agent_tools.py`，不经过 `/ask`、LangGraph 或 DeepSeek。
- 检查模型输出结构、引用文件是否实际检索得到、日志摘录是否确实存在。

没有前端、跨请求记忆、自动执行修复命令或生产部署配置。

## 环境与安装

需要 Python 3.11+，建议在 Windows PowerShell 中运行以下命令。
嵌入模型在 CPU 上运行，首次下载权重需要网络和磁盘空间。
DeepSeek Key 及可用余额只在真实调用 `/ask` 时需要，测试不需要。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
$env:PYTHONUTF8='1'
```

只安装运行依赖时，可以将 `requirements-test.txt` 换成 `requirements-kb.txt`。

首次创建配置；已有 `.env` 时不要覆盖：

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

在本机 `.env` 中填写 `LLM_API_KEY`，其他配置见 `.env.example`。
示例文件只含占位符；真实 Key 不要写进源码、文档或提交记录。

## 构建运行用知识库并启动

```powershell
.\.venv\Scripts\python.exe -m kb.build
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --host 127.0.0.1
```

构建读取 `knowledge_docs/`，生成 `data/chroma/`、分段快照和模型说明。
首次下载的运行模型缓存在 `data/models/`。服务启动会复用缓存；等到 `Application startup complete` 再发请求。
不要在运行请求的同时重建同一知识库；当前重建不是事务性的，中断后应重建完成再启动。

访问 [接口测试页面](http://127.0.0.1:8000/docs)，展开 POST `/ask`，点击 Try it out，提交：

```json
{
  "question": "接口一直超时，可能是什么原因？请参考故障手册给出排查建议。",
  "logs": "ERROR database connection timeout after 30s\nERROR GET /orders returned 500"
}
```

成功时 HTTP 200，返回形状如下，具体内容由真实模型生成：

```json
{
  "结论": "存在连接超时，但是否直接导致500仍需更多证据。",
  "依据": [{
    "说明": "日志记录了连接超时，手册建议确认超时发生阶段。",
    "日志证据": "database connection timeout after 30s",
    "手册来源": ["knowledge_docs/01_timeout.md"]
  }],
  "建议": ["补充相同请求标识下的完整异常堆栈。"]
}
```

没有实际查到或不适用手册时，手册来源可以是 `[]`；没有对应日志摘录时用空字符串，并说明不足。
422 表示输入不合法；502 表示模型调用、消息完整性、结构或引用校验失败；504 表示超时。
问题和完整日志会发送到配置的模型服务，使用真实日志前先去掉敏感内容。

## 流程与代码位置

下图展示 `POST /ask` 的处理流程。MCP 客户端通过 `mcp_server.py` 直接调用工具，不走这条流程。

```text
question + logs
       ↓
LangGraph：模型判断是否需要工具
       ├─ search_manuals：检索手册 ─┐
       ├─ inspect_logs：整理日志 ──┤→ 把真实结果交回模型，再判断
       └─ 资料足够或达到上限 ─────┘
                       ↓
             DeepSeek 生成 JSON
                       ↓
             检查结构、出处、摘录
                       ↓
               结论 / 依据 / 建议
```

| 文件 | 作用 |
|---|---|
| `main.py` | FastAPI、启动资源、最终提示与回答检查 |
| `mcp_server.py` | MCP 服务入口，通过 stdio 接收工具调用并返回结果 |
| `agent.py` | 模型判断、工具执行、分支和次数上限 |
| `agent_tools.py` | 手册检索、报错行与上下文整理工具 |
| `kb/processing.py` | 保守清洗、按标题分段、来源追溯 |
| `kb/build.py` | 构建并保存知识库，也支持指定临时输入和输出 |
| `kb/retrieval.py` | 共用检索与关键词排序 |
| `kb/search.py`、`kb/inspect.py` | 命令行检索、查看已保存分段 |
| `knowledge_docs/` | 人工起草的通用排查手册 |

日志整理工具返回行号、上下文和完全相同整行的出现次数；时间戳不同会算作不同原文。
一次请求最多执行 6 次工具、4 轮判断，再做一次 JSON 回答；整次请求最多等待 180 秒。
每次请求独立，不串用其他请求的日志或手册引用。

仅翻译短报错、解释字面意思或概括短日志时，模型可以不查手册；需要定位上下文时可以只整理日志。
涉及原因和处置建议时，提示会引导它优先查手册。选择顺序由模型决定，不保证每次完全一样。
终端记录实际调用的工具和次数；不能只凭回答看起来像手册，就认定执行过检索。

实现参考：[LangGraph 工具循环](https://docs.langchain.com/oss/python/langgraph/quickstart)、
[DeepSeek 工具调用](https://api-docs.deepseek.com/guides/tool_calls/)、
[DeepSeek JSON 输出](https://api-docs.deepseek.com/guides/json_mode/)。

## 本地检查命令

```powershell
.\.venv\Scripts\python.exe -m kb.inspect 01_timeout.md --full
.\.venv\Scripts\python.exe -m kb.search "接口一直超时怎么办" --top-k 3
```

这两个命令使用运行用的 `data/`，不调用 DeepSeek。自动测试不依赖 `data/`，详见后文的[测试一节](#测试不调用真实-deepseek)。

## 给其他应用使用的 MCP 工具

`mcp_server.py` 使用官方 Python MCP SDK，以 stdio 模式运行，无需 DeepSeek Key。
先安装 `requirements-kb.txt`（它包含 `requirements.txt` 里的 MCP SDK），
并用 `.\.venv\Scripts\python.exe -m kb.build` 构建运行用知识库。已有完整知识库时不必重建。
每个服务进程启动时打开一次知识库并加载模型，退出时关闭连接，两个工具共用该进程。

由 MCP 客户端启动服务。下面是采用 `mcpServers` 配置格式的示例，
其中两处 `C:/path/to/log-analysis-agent` 均需替换为项目根目录的绝对路径。

```json
{
  "mcpServers": {
    "log-analysis": {
      "command": "C:/path/to/log-analysis-agent/.venv/Scripts/python.exe",
      "args": ["C:/path/to/log-analysis-agent/mcp_server.py"]
    }
  }
}
```

也可在项目根目录运行 `.\.venv\Scripts\python.exe mcp_server.py` 检查进程能否启动。
启动后它会等待客户端发送协议消息，没有网页或端口。stdout 只用于 MCP 消息，运行日志走 stderr。

| 工具 | 调用方提供的参数 | 返回内容 |
|---|---|---|
| `search_manuals` | 必填 `query`，可选 `logs`（默认空字符串）、`top_k`（默认 3，范围 1～5） | 段落原文、来源文件、章节、段号、距离和关键词命中情况 |
| `inspect_logs` | 必填 `logs`，可选 `keyword`、`context`（默认 1）、`max_items`（默认 10） | 匹配行、上下文、原文重复次数和截短提示 |

例如，分别向两个工具传入下列参数。inspect_logs 必须传入本次日志；search_manuals 的 logs 可以省略。每次调用都只使用这一次传入的日志，
不会从另一个工具或上一次请求继承日志。日志最多 50000 个字符，换行在 JSON 中写成 `\n`。

```json
{"query":"应该怎么排查？","logs":"ERROR UnknownHostException api.example.invalid","top_k":1}
```

```json
{"logs":"INFO start\nERROR timeout\nERROR timeout","keyword":"timeout","context":1}
```

## 测试：不调用真实 DeepSeek

**即使 `.env` 已有真实 Key，测试也不读取它、不使用它。**

首次单独下载测试模型；这不是正式测试，只访问模型权重服务，不访问 DeepSeek：

```powershell
.\.venv\Scripts\python.exe -m scripts.prepare_test_model
```

权重放在 `.cache/test-models/`，与运行用 `data/models/` 分开。
准备完成后，正式测试只用缓存、禁止对外联网：

```powershell
.\.venv\Scripts\python.exe -m tests
```

缺少测试模型缓存时，测试会失败并提示准备命令，不会自动下载模型，也不会跳过检索测试。
运行结束会看到 `Ran ... tests` 和 `OK`；耗时取决于机器。
负面用例中可能出现预期的「工具执行失败」日志；最终以测试汇总是否为 `OK` 为准。
旧命令 `python -m unittest test_ask` 仍可运行，但只覆盖接口子集，建议使用统一入口。

测试具体做了什么：

- `tests/__init__.py` 在导入应用前禁用 `.env`，换成无效测试凭证，拦截真实 OpenAI 兼容 SDK、HTTP 网络出口和对外套接字。
- `tests/test_processing.py` 复用 `kb/test_processing.py` 的测试，检查手册清洗和分段，确认每段都能追溯到来源文件和章节。
- `tests/test_mcp.py` 用官方 MCP 客户端通过 stdio 启动服务，检查工具发现和 `search_manuals`、`inspect_logs` 的调用结果。
  测试还会确认服务拒绝非法参数，并检查临时知识库在测试结束后是否已清理。
- `tests/test_retrieval.py` 把 `knowledge_docs/` 复制进系统临时目录，实际清洗、分段、生成向量并创建 Chroma。
  它不读取现有 `data/`；测完关闭连接，自动删除临时手册和数据库。独立测试模型缓存保留供下次使用。
- 明确故障只断言相关手册进入前三，另检查原文、章节和出处能追溯，不固定全部名次，也不据此断言根因。
- `tests/test_agent.py` 使用模拟消息驱动真实 LangGraph，检查两个工具、零工具、独立请求、参数错误和调用上限。
- `tests/test_api.py` 用模拟模型输出检查 `/ask`，拒绝错误结构、假出处、假摘录和不完整回答。
- `tests/test_safety.py` 主动尝试调用被拦截的 SDK 和 HTTP 出口，确认会失败。

### 16 条样例的边界

数据在 `tests/cases.json`：

| 类型 | 数量 | 检查方式 |
|---|---:|---|
| 明确超时 | 3 | 相关超时手册进入前三 |
| 明确域名解析失败 | 3 | 相关 DNS 手册进入前三 |
| 明确权限错误 | 3 | 相关权限手册进入前三 |
| 磁盘满、内存不足、连接被拒绝 | 3 | 对应手册进入前三 |
| 只有500、证据不足 | 1 | 模拟回答说明不足且不虚构来源 |
| 虚构手册来源、虚构日志摘录 | 2 | 校验必须拒绝 |
| 含糊的“写入失败” | 1 | 人工观察，不设置唯一正确来源的通过断言 |

这 16 条样例不是 16 次真实模型调用，也不是模型准确率评测。
“证据不足”用例只验证模拟回答能按合同返回，不能证明真实模型每次都能主动识别不足。

## 当前局限

- 只有 10 篇通用短手册，缺少具体业务、版本、配置和环境信息。
- “写入失败”可能涉及权限、磁盘、网络或其他问题，不能强行规定只应命中某一篇。
  当前程序仍会取最接近的几段，没有“低相关度就拒绝检索”的门槛。
- 早期只有按意思检索时，明确的 Permission denied 也曾混入磁盘满段落。
  关键词规则改善了该例，不代表所有权限问题都已解决；关键词词表目前只覆盖超时、域名解析、权限三组。
- 数据库连接超时可能同时命中超时和连接池资料；相近内容不是根因证据。
- 长问题和日志用于数字比较时只取模型可容纳的开头；关键词检查和最终回答仍使用完整日志。
- Markdown 解析较轻量，长章节按句末或换行分割，代码块也可能被拆开。
- 引用检查只确认文件来自实际检索、摘录确实存在，不验证解释是否合理，也不能阻止所有错误推断。
- 没有登录鉴权、持久化审计、生产并发评估或部署保障。工具循环会增加 API 耗时和费用。
- 自动测试没有调用真实 DeepSeek，不能代替真实接口兼容性和回答质量验证。
