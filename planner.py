import math
from datetime import datetime

# Константы модели (упрощённая логистика для курсовой)
EARTH_RADIUS_KM = 6371
MINUTES_PER_KM = 3        # ~такси: 1 км ≈ 3 мин
TAXI_COST_RUB = 500       # фиксированная оценка такси домой
TRAVEL_BUFFER_MIN = 30    # запас на дорогу между точками
FLOWER_STEP_MIN = 15      # время на покупку цветов
MAX_DETOUR_MIN = 15       # максимально допустимый крюк за цветами

# Упрощённый расчёт расстояния (формула гаверсинусов)
def haversine(lat1, lon1, lat2, lon2):
    R = EARTH_RADIUS_KM
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def calculate_detour(start_coords, flower_coords, dest_coords):
    """Добавленное время (крюк) в минутах при заезде в цветочный."""
    direct_time = haversine(start_coords[0], start_coords[1], dest_coords[0], dest_coords[1]) * MINUTES_PER_KM
    detour_time = (haversine(start_coords[0], start_coords[1], flower_coords[0], flower_coords[1]) +
                   haversine(flower_coords[0], flower_coords[1], dest_coords[0], dest_coords[1])) * MINUTES_PER_KM
    return max(0, round(detour_time - direct_time))

def venue_open_at(item, date_text, start_time, duration=0):
    """Расписание по ISO (1 — понедельник), включая ночные интервалы."""
    day = datetime.fromisoformat(date_text).isoweekday()
    hours = item.get('hours') or {}
    def minutes(t):
        h,m = map(int,t.split(':'))
        return h*60+m
    begin = minutes(start_time)
    for offset in (0,-1):
        key = str((day-1+offset)%7+1)
        if key not in hours or not hours[key]:
            continue
        a,b = map(minutes,hours[key].split('-'))
        if b<=a:
            b+=1440
        at = begin-1440*offset
        if a<=at<b and at+duration<=b:
            return True
    return str(day) not in hours

DISTRICT_CENTERS = {
    "Центр": [55.7558, 37.6173],
    "Тверской": [55.7650, 37.6060],
    "Арбат": [55.7495, 37.5915],
    "Хамовники": [55.7330, 37.5910],
    "Замоскворечье": [55.7330, 37.6280],
    "Басманный": [55.7660, 37.6610],
    "Сокольники": [55.7924, 37.6761],
    "Останкинский": [55.8298, 37.6328],
}

def filter_by_district(items, district):
    center = DISTRICT_CENTERS.get(district)
    if not center:
        return items
    # Внутри одного района: радиус намеренно небольшой, чтобы не смешивать соседние районы.
    nearby = [
        item for item in items
        if haversine(center[0], center[1], item["coords"][0], item["coords"][1]) <= 4.0
    ]
    return nearby

def score_venue(item, profile):
    """Чем больше совпадений по тегам/настроению, тем выше балл."""
    score = 0
    mood = profile.get("mood", "")
    if mood and mood in item.get("moods", []):
        score += 3
    # Поощряем тишину, если организатор отметил, что партнёр не любит шум
    if profile.get("dislikes_noise") and "quiet" in item.get("tags", []):
        score += 2
    # На большой бюджет не отдаём бесплатным местам преимущество только из-за нулевой цены.
    # Платные варианты оцениваются пропорционально бюджету, чтобы дорогие планы
    # не превращались в бесплатную прогулку.
    budget = profile.get("budget", 10000)
    if budget >= 10000:
        cost = item.get("avg_check_2", 0)
        if cost == 0:
            score -= 2
        else:
            score += min(2, (cost / budget) * 2)
    return score

def build_evening(profile,catalog,flowers):
    """Подбор по времени посещения с отдельной сметой для дороги."""
    from datetime import timedelta
    from urllib.parse import quote
    names={'орехи':'nuts','орех':'nuts','цветы':'flowers','морепродукты':'seafood'}
    allergies={names.get(s.strip().lower(),s.strip().lower()) for s in profile.get('allergies',[])}
    budget=profile.get('budget',10000)
    taxi=TAXI_COST_RUB if profile.get('taxi',True) else 0
    day=profile.get('date')
    start=datetime.fromisoformat((day or '2026-01-01')+'T'+profile.get('time','17:00'))
    excluded=set(profile.get('excluded_ids',[]))
    mood=profile.get('mood')
    pool=[p for p in filter_by_district(catalog,profile.get('district'))
          if p['id'] not in excluded and p['avg_check_2']+taxi<=budget
          and not allergies.intersection(p.get('allergens',[]))
          and (not mood or mood in p.get('moods',[]))]
    pool.sort(key=lambda p:score_venue(p,profile),reverse=True)
    def fits(x,t,duration):
        return not day or venue_open_at(x,str(t.date()),t.strftime('%H:%M'),duration)
    main=next((x for x in pool if fits(x,start,x['duration'])),None)
    if not main:
        return {'error':'Нет подходящих мест. Попробуйте другой район, время или бюджет.'}
    timeline=[]
    remaining=budget-taxi-main['avg_check_2']
    clock=start
    def add(x,price,duration,kind):
        nonlocal clock
        address=x.get('address') or x['name']+', Москва'
        timeline.append(dict(id=x['id'],name=x['name'],type=kind,cost=price,duration=duration,
                             address=address,time=clock.strftime('%H:%M'),coords=x['coords'],
                             url='https://yandex.ru/maps/?text='+quote(address),reason=x.get('note','')))
        clock+=timedelta(minutes=duration)
    if profile.get('wants_flowers',True) and 'flowers' not in allergies:
        origin=profile.get('start_coords',[55.7558,37.6173])
        choices=sorted(flowers,key=lambda f:calculate_detour(origin,f['coords'],main['coords']))
        for f in choices:
            if f['avg_price']>remaining or calculate_detour(origin,f['coords'],main['coords'])>MAX_DETOUR_MIN:
                continue
            if fits(f,start,FLOWER_STEP_MIN) and fits(main,start+timedelta(minutes=45),main['duration']):
                add(f,f['avg_price'],FLOWER_STEP_MIN,'Цветы')
                remaining-=f['avg_price']
                clock+=timedelta(minutes=TRAVEL_BUFFER_MIN)
                break
    used={main.get('type')}
    if budget>=5000 and not timeline:
        for x in pool:
            if x.get('type') in used or x['avg_check_2']>remaining:
                continue
            if budget>=10000 and x['avg_check_2']==0:
                continue
            arrival=clock+timedelta(minutes=x['duration']+TRAVEL_BUFFER_MIN)
            if (arrival-start).total_seconds()>10800 or not fits(x,clock,x['duration']) or not fits(main,arrival,main['duration']):
                continue
            add(x,x['avg_check_2'],x['duration'],x.get('type','Место'))
            remaining-=x['avg_check_2']
            used.add(x.get('type'))
            clock=arrival
            if len(used)>=3:
                break
    add(main,main['avg_check_2'],main['duration'],main.get('type','Место'))
    return dict(timeline=timeline,total_cost=budget-remaining,taxi_cost=taxi,taxi_included=bool(taxi),
                total_duration=int((clock-start).total_seconds()/60),chosen_id=main['id'])


def generate_invitation(evening_result,profile):
    if 'error' in evening_result:
        return None
    step=next(x for x in evening_result['timeline'] if x['type']!='Цветы')
    return dict(meeting_point=step['name'],date=profile.get('date'),time=step.get('time',profile.get('time','17:00')),
                address=step.get('address'),url=step.get('url'))


KINDS=['Еда','Прогулки','Музыка','Культура','Активности']


def cards(ideas,snap):
    from sources import REST
    result=[]
    for idea in ideas:
        x=idea.copy()
        if x['kind']=='Еда':
            x.update(snap[x['id']]['data'],url=REST+x['id'])
        result.append(x)
    for key in ('kozlov','butman'):
        jazz=key=='kozlov'
        for event in snap[key]['data']:
            start=event['date']+'T'+event['time']
            address=('Мясницкая ул., 15' if event.get('other') else 'Маросейка, 9/2') if jazz else 'Верхняя Радищевская ул., 21'
            result.append(dict(event,id=key+start+event['url'],title=event['show'],kind='Музыка',
                               venue='Клуб Алексея Козлова' if jazz else 'Джаз-клуб Игоря Бутмана',
                               address=address,pic=2 if jazz else 13,start=start,duration=120,
                               moods=['Романтика','Впечатления'],note=event.get('scene') or 'Уточните программу на сайте клуба.'))
    return result


def recommend(rows,now,day,budget=None,mood='',kind=''):
    from itertools import zip_longest
    import re
    if not re.fullmatch(r'\d{4}-\d\d-\d\d',day) or datetime.fromisoformat(day).date()<now.date():
        raise ValueError('Укажите сегодняшнюю или будущую дату.')
    if budget is not None:
        if not re.fullmatch('[0-9]{1,7}',str(budget)):
            raise ValueError('Сумма от 0 до 9 999 999 ₽.')
        budget=int(budget)
    selected=datetime.fromisoformat(day)
    groups={k:[] for k in KINDS}
    for x in rows:
        if kind and x['kind']!=kind or mood and mood not in x['moods']:
            continue
        if budget is not None and (x['price'] is None or x['price']>budget):
            continue
        if x.get('start'):
            if x['date']!=day or datetime.fromisoformat(x['start'])<=now:
                continue
        elif (selected.weekday() in x.get('closed',[]) or
              x.get('months') and selected.month not in x['months'] or
              day==str(now.date()) and now.strftime('%H:%M')>=x['last']):
            continue
        groups[x['kind']].append(x)
    def score(x):
        return x.get('priority',0)+x.get('rating',0)+.1*min(3,x.get('mentions',{}).get('Атмосфера',0))
    for group in groups.values():
        group.sort(key=score,reverse=True)
    return [x for batch in zip_longest(*groups.values()) for x in batch if x]
