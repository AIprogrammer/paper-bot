import datetime as dt
import unittest
from scheduled import due, successful_day, POLICY
from research import TZ

class ScheduleTests(unittest.TestCase):
    def test_old_policy_or_failed_run_cannot_suppress_retry(self):
        self.assertIsNone(successful_day({'last_success_date':'2026-12-11','status':'complete'}))
        self.assertIsNone(successful_day({'last_success_date':'2026-12-11','status':'retry_pending','release_policy':POLICY}))
        self.assertEqual(successful_day({'last_success_date':'2026-12-11','status':'complete','release_policy':POLICY}),'2026-12-11')
    def test_early_network_can_run(self):
        self.assertTrue(due(dt.datetime(2026,12,11,1,30,tzinfo=TZ),None))
    def test_late_network_can_run(self):
        self.assertTrue(due(dt.datetime(2026,12,11,21,30,tzinfo=TZ),'2026-12-10'))
    def test_success_does_not_repeat(self):
        self.assertFalse(due(dt.datetime(2026,12,11,22,tzinfo=TZ),'2026-12-11'))
    def test_next_day_retries_after_missed_days(self):
        self.assertTrue(due(dt.datetime(2026,12,15,10,tzinfo=TZ),'2026-12-11'))

if __name__=='__main__': unittest.main()
