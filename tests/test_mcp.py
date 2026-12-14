"""用官方 MCP 客户端验证真实的 stdio 通信，整个会话共用一个临时知识库。"""
import asyncio
import runpy
import sys
import unittest
from functools import partial
from pathlib import Path
from unittest.mock import patch

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from kb.processing import ROOT
from kb.retrieval import KnowledgeBase
from tests.support import temporary_knowledge_base, test_model as load_test_model


def serve_temporary_store(store: Path):
    """子进程用真实服务入口，只替换知识库目录和模型缓存。"""
    # 用 -m tests.test_mcp 启动，确保子进程先执行 tests/__init__.py 的联网拦截。
    factory = partial(KnowledgeBase, data_dir=store, model=load_test_model())
    with patch('kb.retrieval.KnowledgeBase', factory):
        runpy.run_module('mcp_server', run_name='__main__')


class MCPTests(unittest.TestCase):
    def test_stdio_tools(self):
        # 父进程先释放 Chroma 文件，子进程关闭后再由原有帮助函数清理目录。
        with temporary_knowledge_base() as kb:
            store = kb.data_dir
            kb.close()
            asyncio.run(self.check_session(store))
        self.assertFalse(store.parent.exists(), '临时知识库没有清理')

    async def check_session(self, store):
        server = StdioServerParameters(
            command=sys.executable,
            args=['-m', 'tests.test_mcp', '--serve', str(store)],
            cwd=ROOT,
            env={'PYTHONUTF8': '1', 'HF_HUB_OFFLINE': '1', 'ANONYMIZED_TELEMETRY': 'False'},
        )
        # SDK 负责启动子进程、建立连接和在退出时关闭进程。超时可避免测试一直等待。
        async with asyncio.timeout(120), stdio_client(server) as streams, ClientSession(*streams) as session:
            await session.initialize()
            tools = {tool.name: tool.inputSchema for tool in (await session.list_tools()).tools}
            with self.subTest('工具发现及必填参数'):
                self.assertEqual(set(tools), {'inspect_logs', 'search_manuals'})
                self.assertEqual(tools['inspect_logs']['required'], ['logs'])
                self.assertEqual(tools['search_manuals']['required'], ['query'])
                self.assertIn('logs', tools['search_manuals']['properties'])

            with self.subTest('重复报错、筛选和上下文'):
                result = await session.call_tool('inspect_logs', {
                    'logs': 'INFO start\nERROR timeout\nERROR timeout\nERROR disk full',
                    'keyword': 'timeout', 'context': 1,
                })
                self.assertFalse(result.isError, result.content)
                data = result.structuredContent
                self.assertEqual(data['总行数'], 4)
                self.assertEqual(data['匹配行数'], 2)
                self.assertEqual(data['不同报错原文数'], 1)
                item = data['条目'][0]
                self.assertEqual(item['报错行号'], 2)
                self.assertEqual(item['报错原文'], 'ERROR timeout')
                self.assertEqual(item['相同原文次数'], 2)
                self.assertEqual(item['上下文'][0]['原文'], 'INFO start')

            # 第一次仅从日志识别 DNS，第二次不传日志，检查两次调用相互独立。
            for args, filename in [
                ({'query': '怎么排查？', 'logs': 'ERROR UnknownHostException', 'top_k': 1},
                 '03_dns_failure.md'),
                ({'query': '接口一直超时怎么办', 'top_k': 3}, '01_timeout.md'),
            ]:
                with self.subTest('检索手册及原文追溯', filename=filename):
                    result = await session.call_tool('search_manuals', args)
                    self.assertFalse(result.isError, result.content)
                    hits = result.structuredContent['段落']
                    self.assertEqual(len(hits), args['top_k'])
                    self.assertIn('knowledge_docs/' + filename, [p['source'] for p in hits])
                    for hit in hits:
                        original = (store.parent / hit['source']).read_text(encoding='utf-8')
                        self.assertIn('## ' + hit['section'], original)
                        self.assertIn(hit['text'].split('\n', 2)[2], original)

            for name, args in [
                ('inspect_logs', {}), ('inspect_logs', {'logs': '   '}),
                ('inspect_logs', {'logs': 'ERROR', 'context': 3}),
                ('search_manuals', {}), ('search_manuals', {'query': '超时', 'top_k': 6}),
            ]:
                with self.subTest('拒绝非法参数', tool=name, arguments=args):
                    result = await session.call_tool(name, args)
                    self.assertTrue(result.isError, result.content)
                    self.assertTrue(result.content)


if __name__ == '__main__' and len(sys.argv) == 3 and sys.argv[1] == '--serve':
    serve_temporary_store(Path(sys.argv[2]))
