"""验证来源追溯、长段覆盖及代码内标题不被误判；不下载模型。"""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from kb.processing import clean_markdown, load_chunks, parse_document, split_long


class ProcessingTests(unittest.TestCase):
    def test_clean_preserves_evidence(self):
        self.assertEqual(clean_markdown('\ufeff\r\nERROR /Orders 500\r\n'), 'ERROR /Orders 500')

    def test_long_chunk_has_no_gaps(self):
        text = ''.join(chr(0x4E00 + i) for i in range(1000))
        parts = split_long(text)
        restored = parts[0] + ''.join(part[40:] for part in parts[1:])
        self.assertEqual(restored, text)
        self.assertTrue(all(len(part) <= 300 for part in parts))

    def test_code_heading_is_preserved(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'sample.md'
            path.write_text('# 文档\n\n## 依据\n\n```text\n## 这不是标题\nERROR 500\n```', encoding='utf-8')
            with patch('kb.processing.ROOT', root):
                chunks = parse_document(path)
            self.assertEqual(len(chunks), 1)
            self.assertEqual(chunks[0].source, 'sample.md')
            self.assertIn('## 这不是标题', chunks[0].text)

    def test_current_documents_have_traceable_chunks(self):
        chunks = load_chunks()
        self.assertEqual(len({c.source for c in chunks}), 10)
        self.assertEqual(len(chunks), 40)
        self.assertEqual(len({c.id for c in chunks}), 40)
        for chunk in chunks:
            self.assertTrue(chunk.section)
            self.assertTrue(chunk.source.startswith('knowledge_docs/'))


if __name__ == '__main__':
    unittest.main()
