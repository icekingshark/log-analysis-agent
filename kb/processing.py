"""保守清洗 Markdown，按二级标题分段，并保留来源。"""
import hashlib
import re
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / 'knowledge_docs'
DATA = ROOT / 'data'
MODEL = 'BAAI/bge-small-zh-v1.5'


@dataclass
class Chunk:
    id: str
    source: str
    title: str
    section: str
    chunk_index: int
    text: str

    def metadata(self):
        return {k: v for k, v in asdict(self).items() if k not in ('id', 'text')}


def clean_markdown(text: str) -> str:
    # 不改大小写、代码和错误码；仅处理 BOM、换行和外围空行。
    text = text.removeprefix('\ufeff').replace('\r\n', '\n').replace('\r', '\n')
    return text.strip()


def split_long(text: str, limit: int = 300, overlap: int = 40) -> list[str]:
    """长章节优先在换行或句末切开；重叠仅发生在同一章节内部。"""
    if limit <= 0 or not 0 <= overlap < limit:
        raise ValueError('分段长度必须大于重叠长度，重叠长度不能为负')
    parts = []
    start = 0
    while start < len(text):
        end = min(start + limit, len(text))
        if end < len(text):
            candidates = [m.end() for m in re.finditer(r'[。！？\n]', text[start:end])]
            if candidates and candidates[-1] >= limit // 2:
                end = start + candidates[-1]
        part = text[start:end].strip()
        if part:
            parts.append(part)
        if end == len(text):
            break
        start = end - overlap
    return parts


def parse_document(path: Path, source_root: Path | None = None) -> list[Chunk]:
    text = clean_markdown(path.read_text(encoding='utf-8-sig'))
    title = path.stem
    section = '概述'
    sections = []
    lines = []
    in_code = False
    # 围栏代码块中的 # 不作为标题解析。
    for line in text.splitlines():
        if line.lstrip().startswith(('```', '~~~')):
            in_code = not in_code
        if not in_code and re.match(r'^#{1,2} ', line):
            if '\n'.join(lines).strip():
                sections.append((section, '\n'.join(lines).strip()))
            lines = []
            if line.startswith('# '):
                title = line[2:].strip()
            else:
                section = line[3:].strip()
        else:
            lines.append(line)
    if '\n'.join(lines).strip():
        sections.append((section, '\n'.join(lines).strip()))
    source = path.relative_to(source_root or ROOT).as_posix()
    chunks = []
    for heading, body in sections:
        for part in split_long(body):
            index = len(chunks) + 1
            # 每段重复标题与章节，单独阅读时仍知道它在讲什么。
            content = f'{title}\n{heading}\n{part}'
            digest = hashlib.sha256(f'{source}:{index}:{content}'.encode()).hexdigest()
            chunks.append(Chunk(digest, source, title, heading, index, content))
    return chunks


def load_chunks(docs_dir: Path = DOCS, source_root: Path | None = None) -> list[Chunk]:
    return [chunk for path in sorted(docs_dir.glob('*.md'))
            for chunk in parse_document(path, source_root=source_root)]
