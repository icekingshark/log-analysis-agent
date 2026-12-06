"""独立模型缓存、临时知识库和模拟模型的公共帮助函数。"""
import json
import shutil
from contextlib import contextmanager
from functools import lru_cache
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from openai.types.chat import ChatCompletionMessage

from kb.processing import DOCS, MODEL, ROOT


def load_cases():
    return json.loads((ROOT / 'tests' / 'cases.json').read_text(encoding='utf-8'))


@lru_cache(maxsize=1)
def test_model():
    """只从独立的测试缓存加载权重；缺失时失败，不偷偷联网或读取 data。"""
    from sentence_transformers import SentenceTransformer

    try:
        return SentenceTransformer(MODEL, device='cpu',
                                   cache_folder=str(ROOT / '.cache' / 'test-models'), local_files_only=True)
    except OSError as exc:
        raise RuntimeError('测试模型缓存缺失，请先单独运行 python -m scripts.prepare_test_model') from exc


@contextmanager
def temporary_knowledge_base():
    """复制手册，临时解析、分段、生成向量；退出时关闭连接并删除整个临时目录。"""
    from kb.build import build_knowledge_base
    from kb.retrieval import KnowledgeBase

    with TemporaryDirectory(prefix='log-agent-tests-') as directory:
        root = Path(directory)
        docs = root / 'knowledge_docs'
        shutil.copytree(DOCS, docs)
        output = root / 'store'
        model = test_model()
        build_knowledge_base(docs, output, model=model)
        kb = KnowledgeBase(output, model=model)
        try:
            yield kb
        finally:
            kb.close()


def reply(content=None, calls=None, finish=None):
    """构造 SDK 格式的模拟消息，不调用任何 API。"""
    tool_calls = [
        {'id': f'call_{i}', 'type': 'function',
         'function': {'name': name, 'arguments': json.dumps(args, ensure_ascii=False)}}
        for i, (name, args) in enumerate(calls or [])
    ]
    message = ChatCompletionMessage(role='assistant', content=content, tool_calls=tool_calls or None)
    return SimpleNamespace(choices=[SimpleNamespace(
        finish_reason=finish or ('tool_calls' if tool_calls else 'stop'), message=message)])


def fake_client(responses):
    create = AsyncMock(side_effect=responses)
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
