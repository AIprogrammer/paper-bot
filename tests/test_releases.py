import unittest
from releases import release_date,eligible

class ReleaseTests(unittest.TestCase):
    def test_timezone_is_explicit(self):
        self.assertEqual(release_date('Thu, 10 Dec 2026 20:00:00 -0500'),'2026-12-11')
        self.assertIsNone(release_date('missing'))
        self.assertIsNone(release_date('Fri, 11 Dec 2026 00:00:00'))
    def test_only_today_new_v1(self):
        p={'release_date':'2026-12-11','announcement_type':'new','version':'v1'}
        self.assertTrue(eligible(p,'2026-12-11'))
        self.assertFalse(eligible(p,'2026-12-12'))
        for kind in ('replace','cross','replace-cross','unknown'):
            self.assertFalse(eligible(dict(p,announcement_type=kind),'2026-12-11'))
        self.assertFalse(eligible(dict(p,version='v2'),'2026-12-11'))
        self.assertFalse(eligible({'date':'2026-12-11'},'2026-12-11'))

if __name__=='__main__': unittest.main()
