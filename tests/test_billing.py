import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
import billing
from paperbot import save
from releases import today


class BillingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = dict(monthly_budget_usd=25, max_screenings=300)
        self.fetch = Mock(return_value=json.dumps(dict(status='incomplete',
            usage=dict(input_tokens=1000, input_tokens_details=dict(cached_tokens=200),
                       output_tokens=100, output_tokens_details=dict(reasoning_tokens=60)))))
        self.month = today()[:7]

    def call(self, task='screen', used=0):
        return billing.request(self.root,self.config,save,self.fetch,'dummy',
            dict(model=billing.MODEL,max_output_tokens=7000),task,
            (today(),used,20) if task=='screen' else None)

    def test_incomplete_is_charged_once_including_reasoning(self):
        self.call()
        self.assertEqual(json.loads(self.fetch.call_args[0][1])['reasoning']['effort'],'none')
        report = billing.report(self.root,self.month,self.config)
        self.assertAlmostEqual(report['metered_usd'],0.00131)
        self.assertEqual(report['breakdown']['screen']['reasoning'],60)
        self.assertEqual(report['unresolved_usd'],0)
        self.call('reading')
        self.assertEqual(json.loads(self.fetch.call_args[0][1])['reasoning']['effort'],'medium')

    def test_limit_before_network_and_month_rollover(self):
        path, book = billing.load(self.root,self.month)
        book['opening_hold'] = 25*billing.USD-1
        save(path,book)
        with self.assertRaises(RuntimeError):
            self.call()
        self.fetch.assert_not_called()
        self.assertEqual(billing.report(self.root,'2099-03',self.config)['remaining_usd'],25)

    def test_timeout_keeps_hold_and_daily_limit(self):
        self.fetch.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.call(used=280)
        self.assertGreater(billing.report(self.root,self.month,self.config)['unresolved_usd'],0)
        with self.assertRaises(RuntimeError):
            self.call()
        self.fetch.assert_called_once()

    def test_missing_usage_is_not_free(self):
        self.fetch.return_value = '{}'
        with self.assertRaises(RuntimeError):
            self.call()
        self.assertGreater(billing.report(self.root,self.month,self.config)['unresolved_usd'],0)

    def test_cache_writes(self):
        self.assertEqual(billing.charge(dict(input_tokens=100,output_tokens=0,
            input_tokens_details=dict(cache_write_tokens=20))),2100)
