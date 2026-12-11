import unittest
from unittest.mock import patch
from paperbot import reading_plan

DAY = '2026-12-11'

def paper(n, metric):
    return {'id': '2612.%05d' % n, 'version': 'v1', 'release_date': DAY,
            'announcement_type': 'new', 'metrics': {'github': metric},
            'relevance': {'score': 3}}

@patch('paperbot.relevance_current', return_value=True)
class ReadingBudgetTests(unittest.TestCase):
    def test_score_precedes_recency_and_only_top_ten(self, _):
        rows = [paper(i, 1000-80*i) for i in range(12)]
        ledger, pending, used = reading_plan(rows, {}, DAY, 'model', 10)
        self.assertEqual(pending, [p['id'] for p in rows[:10]])
        self.assertEqual(used, 0)

    def test_cached_top_paper_does_not_promote_eleventh(self, _):
        rows = [paper(i, 1000-80*i) for i in range(12)]
        rows[0]['note'] = {'generated_at': DAY+'T01:00:00+08:00'}
        ledger, pending, _ = reading_plan(rows, {}, DAY, 'model', 10)
        self.assertEqual(len(pending), 9)
        self.assertNotIn(rows[10]['id'], pending)
        ledger['attempted_ids'] = pending
        self.assertEqual(reading_plan(rows, ledger, DAY, 'model', 10)[1], [])

    def test_existing_over_budget_prevents_new_requests(self, _):
        rows = [paper(i, 1000-80*i) for i in range(12)]
        for row in rows[:11]:
            row['note'] = {'generated_at': DAY+'T01:00:00+08:00'}
        self.assertEqual(reading_plan(rows, {}, DAY, 'model', 10)[1], [])

    def test_failed_attempt_and_small_manual_runs_share_budget(self, _):
        rows = [paper(i, 1000-80*i) for i in range(12)]
        ledger, pending, _ = reading_plan(rows, {}, DAY, 'model', 2)
        ledger['attempted_ids'] = pending
        rows[-1]['metrics']['github'] = 1000
        ledger, rest, used = reading_plan(rows, ledger, DAY, 'model', 10)
        self.assertEqual(len(rest), 8)
        self.assertEqual(used, 2)
        self.assertNotIn(rows[-1]['id'], rest)

    def test_old_release_not_selected(self, _):
        row = paper(1, 1000)
        row['release_date'] = '2026-12-10'
        self.assertEqual(reading_plan([row], {}, DAY, 'model', 10)[1], [])
