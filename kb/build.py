"""运行 python -m kb.build，构建本地知识库快照。"""
import json
from dataclasses import asdict
from pathlib import Path

from kb.processing import DATA, DOCS, MODEL, load_chunks


def build_knowledge_base(docs_dir: Path = DOCS, data_dir: Path = DATA, model=None) -> dict:
    """允许指定输入和输出目录，测试可构建独立临时库，不触碰项目 data。"""
    import chromadb
    from sentence_transformers import SentenceTransformer

    chunks = load_chunks(docs_dir, source_root=docs_dir.parent)
    if not chunks:
        raise ValueError('没有找到非空 Markdown 文档，未修改存储')
    print(f'读取 {len(set(c.source for c in chunks))} 篇文档，得到 {len(chunks)} 段', flush=True)
    # 显式使用 CPU；首次下载，之后复用本地缓存，不使用任何 API Key。
    if model is None:
        model = SentenceTransformer(MODEL, device='cpu', cache_folder=str(data_dir / 'models'))
    texts = [c.text for c in chunks]
    lengths = [len(model.tokenizer.encode(t, add_special_tokens=True)) for t in texts]
    if max(lengths) > model.max_seq_length:
        raise ValueError('存在超过模型输入上限的分段，请缩短分段后重建；未写入向量')
    vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    # 显式关闭连接，Windows 下也能在测试后清理临时数据库。
    with chromadb.PersistentClient(path=str(data_dir / 'chroma')) as client:
        collection = client.get_or_create_collection('log_knowledge', embedding_function=None)
        collection.upsert(ids=[c.id for c in chunks], documents=texts,
                          embeddings=vectors.tolist(), metadatas=[c.metadata() for c in chunks])
        stale = set(collection.get()['ids']) - {c.id for c in chunks}
        if stale:
            collection.delete(ids=sorted(stale))
        saved_count = collection.count()
    (data_dir / 'chunks.json').write_text(
        json.dumps([asdict(c) for c in chunks], ensure_ascii=False, indent=2), encoding='utf-8')
    manifest = {
        'model': MODEL, 'dimensions': int(vectors.shape[1]), 'normalized': True,
        'collection': 'log_knowledge', 'chunks': len(chunks),
        'max_body_chars': 300, 'overlap_chars': 40,
    }
    (data_dir / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'已保存 {saved_count} 段，向量维度 {vectors.shape[1]}，目录：{data_dir / "chroma"}')
    return manifest


def main():
    build_knowledge_base()


if __name__ == '__main__':
    main()
