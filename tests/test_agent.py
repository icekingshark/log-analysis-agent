"""模型输出全部模拟，执行真实 LangGraph 分支和日志工具。"""
import tests  # 先启用网络隔离，再导入应用。
import json
import unittest
from unittest.mock import Mock

from agent import MAX_DECISIONS, MAX_TOOL_CALLS, build_agent, run_agent
from agent_tools import LogArgs, execute_tool, inspect_logs
from kb.retrieval import Passage
from main import build_messages, validate_answer
from tests.support import fake_client, load_cases, reply


LOGS = 'ERROR request timeout after 30s\nERROR request timeout after 30s'
PASSAGE = Passage('请求或操作超时\n处置建议\n定位超时阶段。', 'knowledge_docs/01_timeout.md', '处置建议', 4, 0.7, True)


def final_reply(sources=None):
    answer = {'结论': '日志出现超时，根因待查。', '依据': [{
        '说明': '输入记录了超时。', '日志证据': 'timeout after 30s', '手册来源': sources or []
    }], '建议': ['补充完整请求日志。']}
    return reply(json.dumps(answer, ensure_ascii=False))


class AgentTests(unittest.IsolatedAsyncioTestCase):
    def knowledge_base(self):
        kb = Mock()
        kb.search.return_value = [PASSAGE]
        return kb

    async def test_can_use_both_tools_then_answer(self):
        kb = self.knowledge_base()
        client = fake_client([
            reply(calls=[('inspect_logs', {'keyword': 'ERROR'})]),
            reply(calls=[('search_manuals', {'query': '超时怎么办'})]),
            reply('资料足够。'), final_reply([PASSAGE.source]),
        ])
        state = await run_agent(build_agent(client, kb, 'mock', build_messages), '超时怎么办', LOGS)
        self.assertEqual(state['tool_calls'], 2)
        self.assertEqual(state['tool_results'][0]['结果']['匹配行数'], 2)
        self.assertEqual(state['passages'], [PASSAGE])
        validate_answer(state['answer_content'], state['passages'], LOGS)

    async def test_can_answer_without_tools_and_isolate_requests(self):
        kb = self.knowledge_base()
        client = fake_client([reply('只解释字面意思。'), final_reply(), reply('只解释字面意思。'), final_reply()])
        graph = build_agent(client, kb, 'mock', build_messages)
        for _ in range(2):
            state = await run_agent(graph, '解释 timeout 的字面意思', LOGS)
            self.assertEqual(state['tool_calls'], 0)
            self.assertEqual(state['passages'], [])
            validate_answer(state['answer_content'], [], LOGS)
        kb.search.assert_not_called()

    async def test_total_tool_call_limit(self):
        calls = [('inspect_logs', {})] * (MAX_TOOL_CALLS + 2)
        client = fake_client([reply(calls=calls), final_reply()])
        state = await run_agent(build_agent(client, self.knowledge_base(), 'mock', build_messages), '整理日志', LOGS)
        self.assertEqual(state['tool_calls'], MAX_TOOL_CALLS)
        self.assertEqual(sum('错误' in item['结果'] for item in state['tool_results']), 2)

    async def test_decision_round_limit(self):
        client = fake_client([reply(calls=[('inspect_logs', {})]) for _ in range(MAX_DECISIONS)] + [final_reply()])
        state = await run_agent(build_agent(client, self.knowledge_base(), 'mock', build_messages), '整理日志', LOGS)
        self.assertEqual(state['model_rounds'], MAX_DECISIONS)
        self.assertEqual(client.chat.completions.create.await_count, MAX_DECISIONS + 1)

    async def test_invalid_tool_arguments_can_be_corrected(self):
        client = fake_client([
            reply(calls=[('inspect_logs', {'context': 999})]),
            reply(calls=[('inspect_logs', {'context': 0})]),
            reply('结束。'), final_reply(),
        ])
        state = await run_agent(build_agent(client, self.knowledge_base(), 'mock', build_messages), '整理日志', LOGS)
        self.assertIn('错误', state['tool_results'][0]['结果'])
        self.assertEqual(state['tool_results'][1]['结果']['匹配行数'], 2)

    async def test_unknown_tool_cannot_execute(self):
        with self.assertRaises(ValueError):
            await execute_tool('run_shell', '{}', self.knowledge_base(), LOGS)

    def test_log_context_and_exact_duplicate_count(self):
        content = inspect_logs('INFO start\nERROR boom\nERROR boom\nINFO end', LogArgs()).content
        self.assertEqual(content['匹配行数'], 2)
        self.assertEqual(content['条目'][0]['相同原文次数'], 2)
        self.assertEqual(content['条目'][0]['上下文'][0]['原文'], 'INFO start')

    def test_insufficient_evidence_and_rejected_citations(self):
        for case in load_cases():
            if case['kind'] not in ('insufficient', 'reject_source', 'reject_log'):
                continue
            with self.subTest(case=case['id']):
                content = json.dumps(case['mock_answer'], ensure_ascii=False)
                if case['kind'] == 'insufficient':
                    answer = validate_answer(content, [], case['logs'])
                    self.assertIn('证据不足', answer.结论)
                    self.assertEqual(answer.依据[0].手册来源, [])
                else:
                    with self.assertRaises(ValueError):
                        validate_answer(content, [], case['logs'])
