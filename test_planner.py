import unittest
from planner import calculate_detour, build_evening, generate_invitation, venue_open_at

class TestDatePlanner(unittest.TestCase):
    
    def test_flower_detour_time(self):
        """Крюк за цветами не должен превышать 15 минут для хороших вариантов"""
        start = [55.7500, 37.6100]
        flower = [55.7510, 37.6120] # Очень близко
        dest = [55.7600, 37.6200]
        detour = calculate_detour(start, flower, dest)
        self.assertLessEqual(detour, 15)

    def test_allergy_strict_filter(self):
        """Место с аллергеном должно быть исключено"""
        profile = {"allergies": ["nuts"], "budget": 10000}
        catalog = [{"id": "v1", "name": "Ореховый рай", "avg_check_2": 1000, "allergens": ["nuts"], "coords": [0,0], "duration": 60, "moods": []}]
        result = build_evening(profile, catalog, [])
        self.assertIn("error", result)

    def test_invitation_privacy(self):
        """В приглашении не должно быть конфиденциальных данных (бюджет, аллергии)"""
        evening = {"timeline": [{"name": "Кафе", "type": "Еда"}], "total_cost": 5000}
        profile = {"budget": 10000, "allergies": ["seafood"], "dress_code": "Вечернее"}
        invite = generate_invitation(evening, profile)
        
        self.assertNotIn("budget", str(invite))
        self.assertNotIn("allergies", str(invite))

    def test_large_budget_does_not_force_free_walk(self):
        """При большом бюджете предпочтение отдаётся платному месту подходящего настроения."""
        profile = {"budget": 48000, "mood": "Уют", "wants_flowers": False}
        catalog = [
            {"id":"walk","name":"Бесплатная прогулка","type":"Прогулки","avg_check_2":0,"allergens":[],"coords":[55.7,37.6],"duration":60,"moods":["Уют"],"tags":[],"hours":{}},
            {"id":"cafe","name":"Платное кафе","type":"Еда","avg_check_2":8000,"allergens":[],"coords":[55.7,37.6],"duration":90,"moods":["Уют"],"tags":[],"hours":{}}
        ]
        result = build_evening(profile, catalog, [])
        self.assertNotIn("error", result)
        names = [step["name"] for step in result["timeline"]]
        self.assertIn("Платное кафе", names)
        self.assertNotIn("Бесплатная прогулка", names)

    def test_open_hours_depend_on_date(self):
        venue = {
            "hours": {"5": "19:00-02:00"}
        }
        self.assertTrue(venue_open_at(venue, "2026-12-18", "20:00"))
        self.assertFalse(venue_open_at(venue, "2026-12-18", "18:00"))

    def test_budget_with_taxi(self):
        """Сумма вечера + такси не должна превышать бюджет"""
        profile = {"budget": 3000, "wants_flowers": False}
        catalog = [{"id": "v1", "name": "Дорогое место", "avg_check_2": 2800, "allergens": [], "coords": [0,0], "duration": 60, "moods": []}]
        result = build_evening(profile, catalog, [])
        self.assertIn("error", result) # 2800 + 500 такси = 3300 > 3000

    def test_small_budget_uses_cheaper_alternative_with_taxi_reserve(self):
        profile = {"budget": 3000, "wants_flowers": False}
        catalog = [
            {"id": "expensive", "name": "Дорогое место", "type": "Еда", "avg_check_2": 2800, "allergens": [], "coords": [0,0], "duration": 60, "moods": []},
            {"id": "cheap", "name": "Дешёвое место", "type": "Музыка", "avg_check_2": 2200, "allergens": [], "coords": [0,0], "duration": 60, "moods": []}
        ]

        result = build_evening(profile, catalog, [])

        self.assertNotIn("error", result)
        self.assertEqual(result["timeline"][-1]["name"], "Дешёвое место")
        self.assertEqual(result["total_cost"], 2700)

    def test_flowers_are_omitted_when_they_do_not_fit_budget(self):
        profile = {
            "budget": 3000,
            "wants_flowers": True,
            "start_coords": [55.7500, 37.6100]
        }
        catalog = [{
            "id": "v1",
            "name": "Место",
            "avg_check_2": 2000,
            "allergens": [],
            "coords": [55.7600, 37.6200],
            "duration": 60,
            "moods": []
        }]
        flowers = [{
            "name": "Цветочный",
            "coords": [55.7510, 37.6120],
            "avg_price": 3000
        }]

        result = build_evening(profile, catalog, flowers)

        self.assertNotIn("error", result)
        self.assertNotIn("Цветы", [step["type"] for step in result["timeline"]])
        self.assertEqual(result["total_cost"], 2500)


from datetime import datetime
from unittest.mock import patch
from uuid import uuid4
import planner
import database as db
import sources


class Acceptance(unittest.TestCase):
    catalog,snap,places,shops=db.files()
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
        with patch('sources.fetch',side_effect=OSError):
            data,errors=sources.refresh(self.catalog,self.snap)
        self.assertEqual(len(errors),8)
        self.assertEqual(data,self.snap)

    def test_nuts(self):
        for label in ('Орехи',' nuts '):
            q=dict(budget=6500,mood='Романтика',allergies=[label])
            r=planner.build_evening(q,self.places,self.shops)
            self.assertNotIn('cafe-pushkin',[x['id'] for x in r['timeline']])
            self.assertEqual(sum(x['cost'] for x in r['timeline'])+r['taxi_cost'],r['total_cost'])

    def test_free(self):
        self.assertEqual(planner.build_evening(dict(budget=0,taxi=False),self.places,[])['total_cost'],0)

    def test_closed(self):
        self.assertFalse(venue_open_at({'hours':{'5':''}},'2026-12-18','17:00'))
        self.assertTrue(venue_open_at({'hours':{'5':'19:00-02:00','6':''}},'2026-12-19','01:00'))

    def test_bad_values(self):
        for budget in ('-1','1.5','10000000',''):
            with self.assertRaises(ValueError):
                self.ideas(budget=budget)
        with self.assertRaises(ValueError):
            self.ideas('2026-12-13')

    def test_reviews(self):
        data=sources.analyze(dict(placeReviews=[dict(text='Интерьер и уют'),dict(text=' ')],
            place=dict(rating=9,averageBill=1100),counters=dict(reviews=2)))
        self.assertEqual((data['price'],data['sample'],data['mentions']['Атмосфера']),(2200,1,1))

    @unittest.skipUnless(db.DSN,'Требуется PostgreSQL')
    def test_postgres(self):
        import psycopg
        db.init()
        catalog,snapshot,points,flowers=db.load()
        self.assertTrue(catalog and snapshot and points and flowers)
        key=str(uuid4())
        card=dict(id='route',title='Тест',steps=[points[0]])
        p=dict(card=card,start='2026-12-20T18:15')
        try:
            db.personal(key,dict(favs=[card],plans=[p]))
            with self.assertRaises(psycopg.errors.UniqueViolation):
                db.personal(key,dict(favs=[],plans=[p,p]))
            self.assertEqual(db.personal(key),dict(favs=[card],plans=[p]))
        finally:
            db.personal(key,dict(favs=[],plans=[]))


if __name__=='__main__':
    unittest.main()
