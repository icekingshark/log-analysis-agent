"""统一测试入口：python -m tests。"""
import sys
import unittest

from kb.processing import ROOT


def main():
    print('测试模式：不加载 .env；真实模型 API 和对外网络均已拦截。', flush=True)
    suite = unittest.defaultTestLoader.discover(
        start_dir=str(ROOT / 'tests'), pattern='test_*.py', top_level_dir=str(ROOT))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)


if __name__ == '__main__':
    main()
