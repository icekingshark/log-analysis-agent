"""防止未来遗漏模拟导致误用真实 Key。"""
import os
import unittest

import httpx
from openai import AsyncOpenAI, OpenAI


class NetworkSafetyTests(unittest.IsolatedAsyncioTestCase):
    def test_sync_sdk_is_blocked(self):
        with OpenAI(api_key='test-placeholder') as client:
            with self.assertRaises(AssertionError):
                client.chat.completions.create(model='test', messages=[])

    async def test_async_sdk_is_blocked(self):
        async with AsyncOpenAI(api_key='test-placeholder') as client:
            with self.assertRaises(AssertionError):
                await client.chat.completions.create(model='test', messages=[])

    def test_http_transport_is_blocked(self):
        with self.assertRaises(AssertionError):
            httpx.get('https://example.invalid')

    def test_real_environment_key_is_not_used(self):
        self.assertEqual(os.environ['LLM_API_KEY'], 'test-placeholder')
        self.assertEqual(os.environ['LLM_BASE_URL'], 'https://example.invalid')
