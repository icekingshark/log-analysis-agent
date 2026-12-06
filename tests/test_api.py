"""本地接口测试：模拟 DeepSeek，不读取或消耗真实 API Key。"""
import tests  # 即使单独发现本文件，也先启用 API 和凭证隔离。
import json
import os
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import httpx
from fastapi.testclient import TestClient
from openai import APITimeoutError
from openai.types.chat import ChatCompletionMessageToolCall

from kb.retrieval import Passage
from main import app


SOURCE = 'knowledge_docs/01_timeout.md'
LOGS = 'ERROR database connection timeout after 30s'
PASSAGE = Passage('请求或操作超时\n处置建议\n先定位耗时环节。', SOURCE, '处置建议', 4, 0.7, True)


def sample_answer():
    return {
        '结论': '连接超时，具体原因还需排查。',
        '依据': [{'说明': '日志显示连接超时。', '日志证据': LOGS, '手册来源': [SOURCE]}],
        '建议': ['检查下游响应时间。'],
    }


@contextmanager
def local_client(answer=None, finish_reason='stop'):
    """替换外部服务和模型加载，只验证接口组装与校验。"""
    knowledge_base = Mock()
    knowledge_base.search.return_value = [PASSAGE]
    content = json.dumps(sample_answer() if answer is None else answer, ensure_ascii=False)
    llm = Mock()
    # 原有接口检查适配工具流程：模拟模型先查手册，再结束收集，最后输出 JSON。
    async def respond(**kwargs):
        if kwargs.get('tools'):
            if kwargs['messages'][-1]['role'] == 'tool':
                message = SimpleNamespace(content='资料已足够，结束收集。', tool_calls=None)
                reason = 'stop'
            else:
                question = json.loads(kwargs['messages'][1]['content'])['问题']
                call = ChatCompletionMessageToolCall(
                    id='call_manual', type='function', function={
                        'name': 'search_manuals',
                        'arguments': json.dumps({'query': question, 'top_k': 3}, ensure_ascii=False),
                    })
                message = SimpleNamespace(content=None, tool_calls=[call])
                reason = 'tool_calls'
        else:
            message = SimpleNamespace(content=content, tool_calls=None)
            reason = finish_reason
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason=reason, message=message)])

    llm.chat.completions.create = AsyncMock(side_effect=respond)
    with patch.dict(os.environ, {'LLM_API_KEY': 'local-test'}), \
            patch('main.KnowledgeBase', return_value=knowledge_base) as factory, \
            patch('main.AsyncOpenAI') as api:
        api.return_value.__aenter__.return_value = llm
        with TestClient(app) as client:
            yield client, knowledge_base, llm, factory


class AskTests(unittest.TestCase):
    def test_success_includes_logs_and_retrieved_manual(self):
        with local_client() as (client, kb, llm, factory):
            for _ in range(2):
                response = client.post('/ask', json={'question': '一直超时怎么办', 'logs': LOGS})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(set(response.json()), {'结论', '依据', '建议'})
                self.assertEqual(response.json()['依据'][0]['手册来源'], [SOURCE])
            factory.assert_called_once()
            kb.search.assert_called_with('一直超时怎么办', top_k=3, logs=LOGS)
            call = llm.chat.completions.create.call_args.kwargs
            payload = json.loads(call['messages'][1]['content'])
            self.assertEqual(payload['日志'], LOGS)
            self.assertEqual(payload['参考手册段落'][0]['原文'], PASSAGE.text)
            self.assertEqual(call['response_format'], {'type': 'json_object'})

    def test_rejects_unprovided_source(self):
        answer = sample_answer()
        answer['依据'][0]['手册来源'] = ['knowledge_docs/not_provided.md']
        with local_client(answer) as (client, *_):
            self.assertEqual(client.post('/ask', json={'question': '超时', 'logs': LOGS}).status_code, 502)

    def test_rejects_invented_log_quote(self):
        answer = sample_answer()
        answer['依据'][0]['日志证据'] = 'ERROR invented evidence'
        with local_client(answer) as (client, *_):
            self.assertEqual(client.post('/ask', json={'question': '超时', 'logs': LOGS}).status_code, 502)

    def test_rejects_old_response_shape(self):
        with local_client({'answer': '旧格式'}) as (client, *_):
            self.assertEqual(client.post('/ask', json={'question': '超时', 'logs': LOGS}).status_code, 502)

    def test_rejects_incomplete_generation(self):
        with local_client(finish_reason='length') as (client, *_):
            self.assertEqual(client.post('/ask', json={'question': '超时', 'logs': LOGS}).status_code, 502)

    def test_bad_input_does_not_call_model(self):
        with local_client() as (client, kb, llm, _):
            self.assertEqual(client.post('/ask', json={'question': ' ', 'logs': LOGS}).status_code, 422)
            self.assertEqual(client.post('/ask', json={'question': '超时'}).status_code, 422)
            kb.search.assert_not_called()
            llm.chat.completions.create.assert_not_called()

    def test_retrieval_failure_does_not_allow_manual_citations(self):
        with local_client() as (client, kb, llm, _):
            kb.search.side_effect = RuntimeError('test')
            # 工具失败后可以继续回答，但模拟回答引用了未取得的手册，必须被拒绝。
            self.assertEqual(client.post('/ask', json={'question': '超时', 'logs': LOGS}).status_code, 502)

    def test_timeout(self):
        with local_client() as (client, _, llm, _factory):
            llm.chat.completions.create.side_effect = APITimeoutError(request=httpx.Request('POST', 'https://example.com'))
            self.assertEqual(client.post('/ask', json={'question': '超时', 'logs': LOGS}).status_code, 504)


if __name__ == '__main__':
    unittest.main()
