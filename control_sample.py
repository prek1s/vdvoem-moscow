"""Проверки общего ТЗ на исходном снимке, независимо от актуальной афиши."""
import unittest
from unittest.mock import patch
from datetime import datetime
import database as db
import planner
import sources


class OriginalSample(unittest.TestCase):
    catalog=db.read('../control/ideas_catalog')
    snap=db.read('../control/ideas_snapshot')
    rows=planner.cards(catalog,snap)
    now=datetime(2026,12,14,15,30)

    def ideas(self,day='2026-12-14',now=None,**args):
        return planner.recommend(self.rows,now or self.now,day,**args)

    def test_A1(self):
        rows=self.ideas()
        self.assertEqual(len(rows),18)
        self.assertEqual(rows[0]['id'],'savva')
        self.assertEqual([x['kind'] for x in rows[:3]],planner.KINDS[:3])

    def test_A2(self):
        self.assertEqual(len(self.ideas('2026-12-15',budget=0,kind='Прогулки')),3)
        self.assertFalse(self.ideas('2026-12-15',budget=0,kind='Еда'))

    def test_A3(self):
        self.assertEqual([x['venue'] for x in self.ideas(budget=2200,kind='Еда')],['Saperavi Café'])
        self.assertFalse(self.ideas(budget=2199,kind='Еда'))
        self.assertFalse(self.ideas(budget=2200,kind='Еда',mood='Романтика'))

    def test_A4(self):
        a,b=({x['id'] for x in self.ideas(day)} for day in ('2026-12-14','2026-12-15'))
        self.assertFalse({'gallery','skate'} & a)
        self.assertTrue({'gallery','skate'}<=b)
        self.assertIn('stars',a-b)

    def test_A5(self):
        def event(h,m):
            return any(x.get('time')=='20:00' for x in self.ideas(now=self.now.replace(hour=h,minute=m)))
        self.assertTrue(event(19,59))
        self.assertFalse(event(20,0))

    def test_A6(self):
        # В исходной выборке нет кинотеатра. Используем только её источники.
        with patch.dict(sources.CLUBS, {k:v for k,v in sources.CLUBS.items() if k in self.snap}, clear=True), patch('sources.fetch',side_effect=OSError):
            data,errors=sources.refresh(self.catalog,self.snap)
        self.assertEqual(len(errors),8)
        self.assertEqual(data,self.snap)

if __name__=='__main__':
    unittest.main(verbosity=2)
