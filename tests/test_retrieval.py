"""真实本地嵌入与 Chroma；从临时手册库检索，不依赖项目 data。"""
import unittest

from kb.processing import DOCS
from kb.retrieval import KnowledgeBase
from tests.support import load_cases, temporary_knowledge_base


class RetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        context = temporary_knowledge_base()
        cls.kb = context.__enter__()
        cls.addClassCleanup(context.__exit__, None, None, None)

    def test_case_manifest_is_complete(self):
        cases = load_cases()
        self.assertEqual(len(cases), 16)
        self.assertEqual(len({case['id'] for case in cases}), 16)
        self.assertEqual(sum(case['kind'] == 'retrieval' for case in cases), 12)

    def test_twelve_unambiguous_examples(self):
        for case in load_cases():
            if case['kind'] != 'retrieval':
                continue
            with self.subTest(case=case['id']):
                hits = self.kb.search(case['question'], logs=case['logs'], top_k=3)
                # 只要求明确相关文档进入前三，不强行固定完整名次或断定根因。
                self.assertIn('knowledge_docs/' + case['expected_source'], [hit.source for hit in hits])

    def test_every_result_can_be_traced_to_original(self):
        for case in load_cases():
            if case['kind'] != 'retrieval':
                continue
            with self.subTest(case=case['id']):
                hits = self.kb.search(case['question'], logs=case['logs'])
                self.assertEqual(len(hits), 3)
                for hit in hits:
                    original = (DOCS / hit.source.split('/')[-1]).read_text(encoding='utf-8')
                    body = hit.text.split('\n', 2)[2]
                    self.assertIn(body, original)
                    self.assertIn('## ' + hit.section, original)
                    self.assertGreaterEqual(hit.distance, 0)

    def test_can_reopen_temporary_disk_store(self):
        reopened = KnowledgeBase(self.kb.data_dir, model=self.kb.model)
        try:
            self.assertEqual(reopened.collection.count(), 40)
            self.assertEqual(reopened.manifest['dimensions'], 512)
        finally:
            reopened.close()

    def test_temporary_store_is_removed(self):
        with temporary_knowledge_base() as kb:
            directory = kb.data_dir.parent
            self.assertTrue(directory.exists())
        self.assertFalse(directory.exists())
