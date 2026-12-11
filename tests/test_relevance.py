import unittest
from relevance import validate, fingerprint, current, latest_key

class RelevanceTests(unittest.TestCase):
    def setUp(self):
        self.paper={'id':'2612.17132','title':'Title','abstract':'Abstract','version':'v1'}
    def test_reject_missing_and_duplicate_results(self):
        with self.assertRaises(RuntimeError): validate([], [self.paper])
        row={'id':self.paper['id'],'score':3,'reason':'理由','topics':['机器人操作']}
        with self.assertRaises(RuntimeError): validate([row,row],[self.paper,dict(self.paper,id='2612.17133')])
    def test_reject_foreign_id_and_invalid_score(self):
        row={'id':'2612.99999','score':3,'reason':'理由','topics':['机器人操作']}
        with self.assertRaises(RuntimeError): validate([row],[self.paper])
        row.update(id=self.paper['id'],score=True)
        with self.assertRaises(RuntimeError): validate([row],[self.paper])
    def test_abstract_and_model_change_invalidate_result(self):
        self.paper['relevance']={'input_hash':fingerprint(self.paper,'model-a')}
        self.assertTrue(current(self.paper,'model-a'))
        self.assertFalse(current(self.paper,'model-b'))
        self.paper['abstract']='Changed research'
        self.assertFalse(current(self.paper,'model-a'))
    def test_old_revision_cannot_outrank_new_paper(self):
        old=dict(self.paper,id='2608.09298',updated_at='2026-12-12T00:00:00Z',date='2026-12-12')
        self.assertGreater(latest_key(self.paper),latest_key(old))
    def test_unknown_never_passes(self):
        self.assertFalse(current(self.paper,'model-a'))

if __name__=='__main__': unittest.main()
