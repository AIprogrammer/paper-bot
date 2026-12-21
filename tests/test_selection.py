import unittest
from unittest.mock import patch
from paperbot import admitted, reading_plan
from relevance import validate

DAY='2026-12-14'

def row(i, value, grade=3):
    return dict(id='2612.%05d'%i,version='v1',announcement_type='new',release_date=DAY,
                relevance=dict(score=grade,research_value=value,topics=['机器人操作'],reason='方法'))

@patch('paperbot.relevance_current',return_value=True)
class SelectionTests(unittest.TestCase):
    def test_no_padding_and_daily_cap(self, _):
        rows=[row(i,60) for i in range(60)]+[row(100,100,2)]
        rows.append(dict(row(101,65),release_date='2026-12-13'))
        output=list(admitted(rows,'model'))
        self.assertEqual(len(output),51)
        self.assertNotIn(rows[-2],output)
        self.assertIn(rows[-1],output)

    def test_research_before_popularity(self, _):
        rows=[row(i,48) for i in range(15)]
        rows[-1]['metrics']={'github':1000}
        rows[0]['relevance']['research_value']=80
        plan=reading_plan(rows,{},DAY,'model',10)[1]
        self.assertEqual(plan[0],rows[0]['id'])
        self.assertEqual(len(plan),10)
        self.assertEqual(reading_plan([row(1,30),row(2,99,1)],{},DAY,'model',10)[1],[])

    def test_validated_research_value(self, _):
        p=row(1,75)
        result=dict(p['relevance'],id=p['id'])
        self.assertEqual(validate([result],[p]),[result])
        with self.assertRaises(RuntimeError):
            validate([dict(result,research_value=101)],[p])
