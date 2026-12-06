"""单独下载测试所需权重；不读取 .env，不使用任何大模型 API。"""
from kb.processing import MODEL, ROOT


def main():
    from sentence_transformers import SentenceTransformer

    cache = ROOT / '.cache' / 'test-models'
    SentenceTransformer(MODEL, device='cpu', cache_folder=str(cache))
    print(f'测试模型已准备到：{cache}')
    print('接下来运行 python -m tests；正式测试只读此缓存，不联网。')


if __name__ == '__main__':
    main()
