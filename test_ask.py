"""兼容旧测试命令；导入 tests 时同样启用真实 API 拦截。"""
from tests.test_api import AskTests


if __name__ == '__main__':
    import unittest
    unittest.main()
