"""共用的本地检索逻辑，供命令行和 /ask 调用。"""
import json
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from kb.processing import DATA


KEYWORD_GROUPS = {
    '超时': ('超时', 'timeout', 'timed out', 'deadline exceeded'),
    '域名解析': ('域名解析', 'dns', 'unknownhostexception'),
    '权限': ('权限', 'permission denied', 'accessdenied'),
}


def find_keyword_groups(text: str) -> dict[str, tuple[str, ...]]:
    """识别问题和日志中涉及的关键词组。"""
    lower = text.casefold()
    return {name: words for name, words in KEYWORD_GROUPS.items()
            if any(word in lower for word in words)}


def matches_keywords(text: str, groups: dict[str, tuple[str, ...]]) -> bool:
    """检查原文是否包含任意一个相关词。"""
    lower = text.casefold()
    return any(word in lower for words in groups.values() for word in words)


@dataclass(frozen=True)
class Passage:
    text: str
    source: str
    section: str
    chunk_index: int
    distance: float
    keyword_hit: bool


class KnowledgeBase:
    def __init__(self, data_dir: Path = DATA, model=None):
        """打开已有知识库并加载缓存模型；每个服务进程只创建一次。"""
        import chromadb
        from sentence_transformers import SentenceTransformer

        if not (data_dir / 'manifest.json').is_file() or not (data_dir / 'chroma').is_dir():
            raise RuntimeError('找不到已构建的知识库，请先运行 python -m kb.build')
        self.data_dir = data_dir
        self.manifest = json.loads((data_dir / 'manifest.json').read_text(encoding='utf-8'))
        self.client = chromadb.PersistentClient(path=str(data_dir / 'chroma'))
        self.collection = self.client.get_collection(
            self.manifest['collection'], embedding_function=None)
        if self.collection.count() == 0:
            raise RuntimeError('知识库为空，请先运行 python -m kb.build')
        # 只加载本地缓存，不在服务启动期间偷偷下载模型。
        self.model = model if model is not None else SentenceTransformer(
            self.manifest['model'], device='cpu',
            cache_folder=str(data_dir / 'models'), local_files_only=True)
        if self.model.get_embedding_dimension() != self.manifest['dimensions']:
            raise RuntimeError('模型维度与存储记录不一致，请重新构建知识库')
        self.lock = Lock()

    def close(self):
        """释放本地数据库连接，允许删除临时存储。"""
        self.client.close()

    def search(self, question: str, top_k: int = 3, logs: str = '') -> list[Passage]:
        """先比较全部段落，再按关键词命中、距离排序，返回原文和出处。"""
        if not question.strip() or top_k < 1:
            raise ValueError('问题不能为空，返回段数必须大于 0')
        query = f'{question}\n{logs}'.strip()
        groups = find_keyword_groups(query)
        with self.lock:
            count = self.collection.count()
            if count == 0:
                raise RuntimeError('知识库为空，请重新构建')
            # 问题放前面。超长输入仅保留模型能容纳的开头；完整日志仍用于关键词检查和回答。
            tokens = self.model.tokenizer.encode(query, add_special_tokens=False)
            text = self.model.tokenizer.decode(
                tokens[:self.model.max_seq_length - 2], skip_special_tokens=True)
            vector = self.model.encode(
                [text], normalize_embeddings=self.manifest['normalized'])[0]
            result = self.collection.query(
                query_embeddings=[vector.tolist()], n_results=count,
                include=['distances', 'documents', 'metadatas'])
        passages = [Passage(
            text=document, source=metadata['source'], section=metadata['section'],
            chunk_index=metadata['chunk_index'], distance=float(distance),
            keyword_hit=matches_keywords(document, groups),
        ) for document, metadata, distance in zip(
            result['documents'][0], result['metadatas'][0], result['distances'][0])]
        passages.sort(key=lambda passage: (not passage.keyword_hit, passage.distance))
        return passages[:top_k]
