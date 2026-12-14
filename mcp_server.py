"""通过官方 MCP SDK 的 stdio 服务复用本地工具，不启动 FastAPI 或智能体。"""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from mcp.server.fastmcp import Context, FastMCP
from pydantic import Field

import agent_tools
from kb.retrieval import KnowledgeBase


@asynccontextmanager
async def lifespan(server: FastMCP) -> AsyncIterator[KnowledgeBase]:
    """每个服务进程启动时加载一次，退出时释放 Chroma 连接。"""
    knowledge_base = KnowledgeBase()
    try:
        yield knowledge_base
    finally:
        knowledge_base.close()


mcp = FastMCP("log-analysis", lifespan=lifespan)


@mcp.tool()
async def search_manuals(
    ctx: Context,
    query: Annotated[str, Field(min_length=1, max_length=4000, description="故障问题或报错关键词")],
    logs: Annotated[str, Field(max_length=50000, description="本次日志原文，可省略，仅用问题检索")] = "",
    top_k: Annotated[int, Field(ge=1, le=5, description="希望返回的手册段数")] = 3,
) -> dict[str, Any]:
    """检索本地故障手册，返回段落原文、来源文件、章节和距离。不会沿用上次的日志。"""
    # ctx 由 SDK 注入，调用方只传查询参数，不需要提供数据库对象。
    knowledge_base = ctx.request_context.lifespan_context
    args = agent_tools.ManualArgs(query=query, top_k=top_k)
    result = await agent_tools.search_manuals(knowledge_base, logs, args)
    return result.content


@mcp.tool()
def inspect_logs(
    logs: Annotated[str, Field(min_length=1, max_length=50000, description="本次待分析的日志原文，不是文件路径")],
    keyword: Annotated[str, Field(max_length=160, description="要筛选的文字，留空则匹配常见错误")] = "",
    context: Annotated[int, Field(ge=0, le=2, description="匹配行前后各取几行")] = 1,
    max_items: Annotated[int, Field(ge=1, le=20, description="最多展示多少条不同原文")] = 10,
) -> dict[str, Any]:
    """按关键词或常见报错标记整理日志，返回行号、上下文和完全相同的整行次数。"""
    # MCP 没有 /ask 的请求状态，日志由本次调用显式提供，保留原始换行和缩进。
    if not logs.strip():
        raise ValueError("日志不能只包含空白字符")
    args = agent_tools.LogArgs(keyword=keyword, context=context, max_items=max_items)
    return agent_tools.inspect_logs(logs, args).content


if __name__ == "__main__":
    # stdout 专用于 MCP 消息，调试日志只能写到 stderr。
    mcp.run(transport="stdio")
