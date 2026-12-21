import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from paperbot import save, CONFIG
from releases import today
from relevance import screen_all


class QueueTests(unittest.TestCase):
    def test_mix_and_resume(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            day = today()
            yesterday = str(dt.date.fromisoformat(day)-dt.timedelta(days=1))
            for i in range(60):
                row = dict(id=str(i),title='T',abstract='A',version='v1',announcement_type='new',
                           release_date=day if i<30 else yesterday if i<45 else None, catchup=i>=30)
                save(root/'data/papers'/(str(i)+'.json'),row)
            config = dict(CONFIG,max_screenings=25)
            def batch(papers,*args):
                return [dict(id=p['id'],score=0,research_value=0,reason='无关',topics=[]) for p in papers]
            with patch('relevance.screen_batch',side_effect=batch):
                self.assertEqual(screen_all(root,config,None,save)['completed'],25)
                self.assertEqual(screen_all(root,config,None,save)['completed'],0)
            rows=[json.loads(p.read_text()) for p in (root/'data/papers').glob('*.json')]
            dates=[r['release_date'] for r in rows if r.get('relevance')]
            self.assertEqual([dates.count(d) for d in (day,yesterday,None)],[20,4,1])
