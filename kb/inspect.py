"""按来源文件查看磁盘中已保存的分段，不生成向量、不做相似度检索。"""
import argparse
from pathlib import Path

from kb.processing import DATA


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('filename', help='例如 01_timeout.md')
    parser.add_argument('--full', action='store_true', help='显示完整分段')
    args = parser.parse_args()
    if Path(args.filename).name != args.filename or not args.filename.endswith('.md'):
        parser.error('请输入文档文件名，不要输入路径')
    if not (DATA / 'manifest.json').exists():
        raise SystemExit('尚未构建知识库，请先运行 python -m kb.build')
    import chromadb
    client = chromadb.PersistentClient(path=str(DATA / 'chroma'))
    collection = client.get_collection('log_knowledge', embedding_function=None)
    result = collection.get(where={'source': f'knowledge_docs/{args.filename}'},
                            include=['documents', 'metadatas'])
    rows = sorted(zip(result['documents'], result['metadatas']), key=lambda row: row[1]['chunk_index'])
    print(f'{args.filename}：共 {len(rows)} 段（磁盘中的构建结果）')
    for text, metadata in rows:
        print(f'\n[{metadata["chunk_index"]}] {metadata["source"]} > {metadata["section"]}（{len(text)} 字符）')
        print(text if args.full else text[:120] + ('…' if len(text) > 120 else ''))
    if not rows:
        raise SystemExit('未找到该文档，请检查文件名，或修改文档后重新构建')


if __name__ == '__main__':
    main()
