import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import scheduled
from paperbot import missed, save
from releases import today


class IndependentStages(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.calls = []
        self.result = {}
        self.failed = set()
        save(self.root/'state/catchup.json', {'complete': True})

    def run_task(self, name):
        self.calls.append(name)
        if name in self.failed:
            raise OSError('unreachable')
        if name == 'collect':
            save(self.root/'data/status.json', {'release_date':today(), 'release_ready':True, 'matched':1})

    def cycle(self, offline=False):
        with patch.object(scheduled,'ROOT',self.root), patch.dict(os.environ, PAPERBOT_PUBLISH='1'), \
                patch.object(scheduled,'network_ready',side_effect=OSError() if offline else None):
            return scheduled.run_stages(self.root/'state/scheduler.json', self.result, self.run_task)

    def test_offline_then_resume(self):
        self.assertFalse(self.cycle(True))
        self.assertIn('collect',self.calls)
        self.assertIn('recover',self.calls)
        self.assertNotIn('analyze',self.calls)
        self.assertIn('publish',self.calls)
        self.calls.clear()
        self.assertTrue(self.cycle())
        self.assertNotIn('collect',self.calls)
        self.assertIn('analyze',self.calls)

    def test_recovery_or_community_failure_does_not_block_publish(self):
        self.failed.update(['recover','community-sync'])
        self.assertFalse(self.cycle())
        self.assertIn('analyze',self.calls)
        self.assertIn('publish',self.calls)

    def test_publish_failure_remains_pending(self):
        self.failed.add('publish')
        self.assertFalse(self.cycle())
        self.assertEqual(self.result['stages']['publish'],'OSError')
        self.failed.clear()
        self.assertTrue(self.cycle())

    def test_empty_cache_is_retried(self):
        save(self.root/'data/status.json',dict(release_date=today(),release_ready=True,matched=0))
        self.assertTrue(self.cycle())
        self.assertIn('collect',self.calls)

    def test_rss_rollover(self):
        p = dict(release_date='2026-12-11',version='v1',announcement_type='new')
        self.assertTrue(missed(p,'2026-12-14'))
        self.assertFalse(missed(dict(p,note={'summary':'done'}),'2026-12-14'))
        self.assertFalse(missed(dict(p,version='v2'),'2026-12-14'))
