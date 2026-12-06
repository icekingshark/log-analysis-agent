"""导入测试包时立即隔离凭证、禁用 .env 和真实 API/对外网络。"""
import atexit
import os
import socket
from unittest.mock import patch


def deny_network(*args, **kwargs):
    raise AssertionError('测试禁止真实 API 或对外网络请求；请使用模拟模型。')


async def deny_async_network(*args, **kwargs):
    deny_network()


_original_connect = socket.socket.connect
_original_connect_ex = socket.socket.connect_ex
_original_getaddrinfo = socket.getaddrinfo


def local_connect(sock, address):
    # Windows 的事件循环可能需要本机套接字；HTTP 出口仍全部禁止。
    if isinstance(address, tuple) and address[0] not in ('127.0.0.1', '::1', 'localhost'):
        deny_network()
    return _original_connect(sock, address)


def local_connect_ex(sock, address):
    if isinstance(address, tuple) and address[0] not in ('127.0.0.1', '::1', 'localhost'):
        deny_network()
    return _original_connect_ex(sock, address)


def local_getaddrinfo(host, *args, **kwargs):
    if host not in (None, '127.0.0.1', '::1', 'localhost', b'localhost'):
        deny_network()
    return _original_getaddrinfo(host, *args, **kwargs)


_guards = [
    patch.dict(os.environ, {
        'LLM_API_KEY': 'test-placeholder', 'DEEPSEEK_API_KEY': 'test-placeholder',
        'OPENAI_API_KEY': 'test-placeholder', 'LLM_BASE_URL': 'https://example.invalid',
        'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1', 'HF_HUB_DISABLE_TELEMETRY': '1',
        'ANONYMIZED_TELEMETRY': 'False', 'LANGSMITH_TRACING': 'false', 'LANGCHAIN_TRACING_V2': 'false',
    }),
    patch('dotenv.load_dotenv', return_value=False),
    patch('openai.resources.chat.completions.Completions.create', new=deny_network),
    patch('openai.resources.chat.completions.AsyncCompletions.create', new=deny_async_network),
    patch('httpx.HTTPTransport.handle_request', new=deny_network),
    patch('httpx.AsyncHTTPTransport.handle_async_request', new=deny_async_network),
    patch.object(socket.socket, 'connect', new=local_connect),
    patch.object(socket.socket, 'connect_ex', new=local_connect_ex),
    patch.object(socket, 'getaddrinfo', new=local_getaddrinfo),
]
for _guard in _guards:
    _guard.start()


@atexit.register
def restore_guards():
    for guard in reversed(_guards):
        guard.stop()
