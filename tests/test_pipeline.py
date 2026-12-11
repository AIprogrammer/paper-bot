import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import backfill
from research import ResourceReader
from paperbot import CONFIG, score

class PipelineTests(unittest.TestCase):
    def test_missing_metrics_not_zero(self):
        self.assertEqual(score({}),{'lower':0.0,'upper':100.0,'coverage':0})
        self.assertEqual(score({'github':0})['coverage'],30)
    def test_resource_allowlist(self):
        parser=ResourceReader('https://arxiv.org/html/1234.56789v1')
        parser.feed('<a href="javascript:alert(1)">x</a><a href="https://evilgithub.io/a">x</a><a href="https://github.com/arxiv/html_feedback/issues">feedback</a><a href="https://github.com/a/b">code</a>')
        self.assertEqual(parser.links,['https://github.com/a/b'])
    def test_empty_backfill_is_complete_without_writing_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            with patch('backfill.time.sleep'):
                result=backfill.recover(root,CONFIG,lambda url:b'<feed xmlns="http://www.w3.org/2005/Atom"/>',lambda *args:None)
            self.assertTrue(result['complete'])
            self.assertEqual(result['matched'],0)
            self.assertFalse((root/'state/coverage.json').exists())
    def test_error_feed_cannot_advance_coverage(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch('backfill.time.sleep'):
                with self.assertRaises(RuntimeError):
                    backfill.recover(Path(directory),CONFIG,lambda url:b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>error</id></entry></feed>',lambda *args:None)

if __name__=='__main__': unittest.main()
