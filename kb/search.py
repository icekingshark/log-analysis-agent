"""命令行检查入口，与 /ask 使用相同的检索函数。"""
import argparse

from kb.retrieval import KnowledgeBase, find_keyword_groups


def main():
    parser = argparse.ArgumentParser(description='查找相关故障手册')
    parser.add_argument('question', help='你想问的问题')
    parser.add_argument('--top-k', type=int, default=3, help='返回几段')
    args = parser.parse_args()
    if not args.question.strip() or args.top_k < 1:
        parser.error('问题不能为空，--top-k 必须大于 0')
    knowledge_base = KnowledgeBase()
    print('问题：', args.question)
    print('使用的模型：', knowledge_base.manifest['model'])
    print('已保存段数：', knowledge_base.collection.count())
    print('识别到的关键词组：', list(find_keyword_groups(args.question)))
    passages = knowledge_base.search(args.question, top_k=args.top_k)
    print('找到的段数：', len(passages))
    for index, passage in enumerate(passages, start=1):
        print(f'\n第 {index} 段')
        print('来源文件：', passage.source)
        print('章节：', passage.section)
        print('关键词命中：', passage.keyword_hit)
        print('距离：', passage.distance)
        print('原文：\n' + passage.text)


if __name__ == '__main__':
    main()
