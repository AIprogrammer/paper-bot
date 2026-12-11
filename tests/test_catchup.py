import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from catchup import recover_missed
from paperbot import save, reading_plan
from releases import eligible, readable

NOW = dt.datetime(2026,12,15,12,tzinfo=dt.timezone.utc)

def feed(ids):
    return ('<feed xmlns="http://www.w3.org/2005/Atom">'+''.join(
        '<entry><id>https://arxiv.org/abs/%s</id><title>Robot</title><summary>Manipulation</summary><published>2026-12-12T12:00:00Z</published></entry>' % pid
        for pid in ids)+'</feed>').encode()

@patch('catchup.time.sleep')
class CatchupTests(unittest.TestCase):
    def test_recovers_gap_without_faking_today_and_preserves_existing(self, _):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            save(root/'state/catchup.json', {'through':'2026-12-12T00:00:00+00:00'})
            save(root/'data/papers/2612.12345.json', {'note':'keep'})
            result=recover_missed(root,lambda url:feed(['2612.12345v1','2612.12346v1']),save,NOW)
            p=json.loads((root/'data/papers/2612.12346.json').read_text())
            self.assertTrue(result['complete'])
            self.assertFalse(eligible(p))
            self.assertTrue(readable(p))
            self.assertEqual(json.loads((root/'data/papers/2612.12345.json').read_text())['note'],'keep')

    def test_full_page_resumes_offset_and_failure_keeps_checkpoint(self, _):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            recover_missed(root,lambda url:feed(['2612.%05dv1'%i for i in range(100)]),save,NOW)
            before=(root/'state/catchup.json').read_text()
            self.assertEqual(json.loads(before)['offset'],100)
            urls=[]
            def failed(url):
                urls.append(url)
                raise RuntimeError('offline')
            with self.assertRaises(RuntimeError): recover_missed(root,failed,save,NOW)
            self.assertIn('start=100',urls[0])
            self.assertEqual((root/'state/catchup.json').read_text(),before)

    def test_fetches_v1_for_revised_paper(self, _):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            calls=[]
            def fetch(url):
                calls.append(url)
                return feed(['2612.12345v1' if 'id_list=' in url else '2612.12345v2'])
            recover_missed(root,fetch,save,NOW)
            self.assertIn('id_list=2612.12345v1',calls[1])
            self.assertEqual(json.loads((root/'data/papers/2612.12345.json').read_text())['version'],'v1')

    def test_no_request_when_current(self, _):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            save(root/'state/catchup.json', {'through':'2026-12-15T00:00:00+00:00'})
            result=recover_missed(root,lambda url:self.fail('unexpected request'),save,NOW)
            self.assertTrue(result['complete'])

    @patch('paperbot.relevance_current',return_value=True)
    def test_today_first_then_catchup_with_shared_budget(self, *_):
        current={'id':'2612.12345','version':'v1','release_date':'2026-12-15','announcement_type':'new','metrics':{},'relevance':{'score':3}}
        old={**current,'id':'2612.12344','release_date':None,'catchup':True,'metrics':{'github':1000}}
        ledger,pending,_=reading_plan([old,current],{},'2026-12-15','model',10)
        self.assertEqual(pending,[current['id'],old['id']])
        ledger['attempted_ids']=pending
        self.assertEqual(reading_plan([old,current],ledger,'2026-12-15','model',10)[1],[])
