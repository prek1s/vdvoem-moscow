import math
from datetime import datetime

# Константы модели (упрощённая логистика для курсовой)
EARTH_RADIUS_KM = 6371
TAXI_COST_RUB = 500
FLOWER_STEP_MIN = 15

def haversine(lat1, lon1, lat2, lon2):
    R = EARTH_RADIUS_KM
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def walk(a,b):
    # Прямая дистанция с поправкой на уличную сеть и запасом на переходы.
    km=haversine(*a['coords'],*b['coords'])
    return round(km,2), 5 + 5*math.ceil(km*1.35*60/4.5/5)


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
    from datetime import timedelta
    from urllib.parse import quote
    budget=profile.get('budget',10000)
    taxi=TAXI_COST_RUB if profile.get('taxi',True) else 0
    day=profile.get('date') or '2026-01-01'
    start=datetime.fromisoformat(day+'T'+profile.get('time','17:00'))
    count=int(profile.get('count',1))
    if not 1<=count<=8:
        raise ValueError('Выберите от 1 до 8 мест.')
    first=profile.get('first')
    pool=[p for p in filter_by_district(catalog,profile.get('district'))
          if p['avg_check_2']+taxi<=budget and
          (not profile.get('mood') or profile['mood'] in p.get('moods',[]))]
    def valid(p,t):
        end=t+timedelta(minutes=p.get('duration',15))
        return end.date()==start.date() and venue_open_at(p,day,t.strftime('%H:%M'),p.get('duration',15))
    def step(p,t,km=0,travel=0):
        address=p.get('address') or p['name']
        return dict(id=p['id'],name=p['name'],type=p.get('type','Цветы' if 'avg_price' in p else 'Место'),
                    cost=p.get('avg_check_2',p.get('avg_price')),duration=p.get('duration',15),
                    address=address,time=t.strftime('%H:%M'),coords=p['coords'],pic=p.get('pic'),
                    url='https://yandex.ru/maps/?text='+quote('Москва '+address),km=km,travel=travel)
    paths=[]
    for p in pool:
        if first and first!=p['id'] or p['id'] in profile.get('excluded_ids',[]):
            continue
        options=[(None,0,0)]
        if profile.get('wants_flowers'):
            options+=[(f,*walk(f,p)) for f in flowers if valid(f,start)]
        for shop,km,travel in options:
            cost=taxi+p['avg_check_2']+(shop['avg_price'] if shop else 0)
            arrival=start+timedelta(minutes=15+travel if shop else 0)
            if km>1.2 or cost>budget or not valid(p,arrival):
                continue
            steps=([step(shop,start)] if shop else [])+[step(p,arrival,km,travel)]
            score=score_venue(p,profile)+(100-km*10 if shop else 0)
            paths.append((score,steps,arrival+timedelta(minutes=p['duration']),cost,p['id']))
    for _ in range(1,count):
        expanded=[]
        for score,steps,clock,cost,key in paths:
            used={s['id'] for s in steps}
            for p in pool:
                if p['id'] in used or cost+p['avg_check_2']>budget:
                    continue
                km,travel=walk(steps[-1],p)
                if km>2.5 or km<0.12:
                    continue
                at=clock+timedelta(minutes=travel)
                if not valid(p,at):
                    continue
                variety=3 if all(s['type']!=p['type'] for s in steps) else 0
                expanded.append((score+variety-km,steps+[step(p,at,km,travel)],
                                 at+timedelta(minutes=p['duration']),cost+p['avg_check_2'],key))
        paths=sorted(expanded,key=lambda x:-x[0])[:150]
    if not paths:
        return {'error':'Не удалось совместить эти места, время и бюджет. Начните раньше или уменьшите число остановок.'}
    _,steps,clock,cost,key=max(paths,key=lambda x:x[0])
    return dict(timeline=steps,total_cost=cost,taxi_cost=taxi,taxi_included=bool(taxi),
                total_duration=int((clock-start).total_seconds()/60),chosen_id=key,
                finish=clock.strftime('%H:%M'),flower_missing=bool(profile.get('wants_flowers') and steps[0]['type']!='Цветы'))


def generate_invitation(evening_result,profile):
    if 'error' in evening_result:
        return None
    step=next(x for x in evening_result['timeline'] if x['type']!='Цветы')
    return dict(meeting_point=step['name'],date=profile.get('date'),time=step.get('time',profile.get('time','17:00')),
                address=step.get('address'),url=step.get('url'))


KINDS=['Еда','Прогулки','Музыка','Культура','Активности','Кино']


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
                               coords=([55.762,37.633] if event.get('other') else [55.758,37.634]) if jazz else [55.742,37.652],address=address,pic=2 if jazz else 13,start=start,duration=120,
                               moods=['Романтика','Впечатления'],note=event.get('scene') or 'Уточните программу на сайте клуба.'))
    for e in snap.get('kino',{}).get('data',[]):
        start=e['date']+'T'+e['time']
        result.append(dict(e,id='kino'+start+e['url']+e['scene'],title=e['show'],kind='Кино',
                           venue='Кинотеатр «Художественный»',address='Арбатская площадь, 14, стр. 1',
                           pic=70,start=start,duration=int(e['fee'].split()[0]),coords=[55.7522,37.6007],
                           moods=['Романтика','Уют','Впечатления'],note=e['scene']+' ·'))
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
