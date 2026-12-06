"""智能体可调用的两个工具；只访问本次日志和已有本地知识库。"""
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from kb.retrieval import KnowledgeBase, Passage


class ManualArgs(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=4000, description='要查找的故障或报错，可换词再次检索')
    top_k: int = Field(default=3, ge=1, le=5, description='返回段数，1 到 5')


class LogArgs(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)
    keyword: str = Field(default='', max_length=160, description='按原文筛选，不填则查常见报错标记')
    context: int = Field(default=1, ge=0, le=2, description='每条报错前后各查看几行')
    max_items: int = Field(default=10, ge=1, le=20, description='最多展示多少条不同的报错原文')


TOOL_DEFINITIONS = [
    {'type': 'function', 'function': {
        'name': 'search_manuals',
        'description': '检索本地故障手册，返回原文、来源和章节。需要故障原因或处置依据时使用；可更换查询再次调用。',
        'parameters': ManualArgs.model_json_schema(),
    }},
    {'type': 'function', 'function': {
        'name': 'inspect_logs',
        'description': '查看本次提交日志中的报错行、相邻上下文、相同原文出现次数。需要定位报错或整理日志时使用。',
        'parameters': LogArgs.model_json_schema(),
    }},
]


@dataclass
class ToolResult:
    content: dict
    # 只有成功检索工具返回的段落才有资格成为手册引用。
    passages: list[Passage] = field(default_factory=list)


async def search_manuals(knowledge_base: KnowledgeBase, logs: str, args: ManualArgs) -> ToolResult:
    """复用已实现的检索和排序，不重新构建知识库。"""
    passages = await run_in_threadpool(
        knowledge_base.search, args.query, top_k=args.top_k, logs=logs)
    return ToolResult({'段落': [asdict(p) for p in passages]}, passages)


def inspect_logs(logs: str, args: LogArgs) -> ToolResult:
    """整理报错并限制返回长度；相同原文次数不代表同一次请求或同一根因。"""
    lines = logs.splitlines()
    error_pattern = re.compile(
        r'\b(ERROR|FATAL|CRITICAL)\b|exception|traceback|timeout|timed out|failed|'
        r'refused|denied|oomkilled|outofmemory|no space left|超时|失败|异常|错误', re.I)
    matches = [(i, line) for i, line in enumerate(lines)
               if (args.keyword.casefold() in line.casefold() if args.keyword else error_pattern.search(line))]
    counts = Counter(line for _, line in matches)
    entries, seen, used_chars = [], set(), 0
    for index, line in matches:
        if line in seen:
            continue
        context = [{'行号': j + 1, '原文': lines[j][:800], '该行已截短': len(lines[j]) > 800}
                   for j in range(max(0, index - args.context), min(len(lines), index + args.context + 1))]
        entry = {'报错行号': index + 1, '报错原文': line[:800],
                 '相同原文次数': counts[line], '上下文': context}
        size = len(json.dumps(entry, ensure_ascii=False))
        if len(entries) >= args.max_items or used_chars + size > 12000:
            break
        entries.append(entry)
        seen.add(line)
        used_chars += size
    return ToolResult({
        '总行数': len(lines), '匹配行数': len(matches), '不同报错原文数': len(counts),
        '筛选关键词': args.keyword, '条目': entries, '条目未全部展示': len(entries) < len(counts),
        '说明': '次数按完全相同的整行计算；时间戳不同算不同原文。未匹配到不等于没有故障。',
    })


async def execute_tool(name: str, arguments: str, knowledge_base: KnowledgeBase, logs: str) -> ToolResult:
    """检查工具参数并执行；模型不能指定文件路径或替换待分析日志。"""
    if name == 'search_manuals':
        return await search_manuals(knowledge_base, logs, ManualArgs.model_validate_json(arguments))
    if name == 'inspect_logs':
        return inspect_logs(logs, LogArgs.model_validate_json(arguments))
    raise ValueError('未知工具，只能使用 search_manuals 或 inspect_logs')
