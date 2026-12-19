"""Обновление афиш кино и джаза и агрегатов ресторанов."""
import re
import json
from html import unescape
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen

REST = 'https://www.restoclub.ru/msk/place/'
CLUBS = {'kino':'https://cinema1909.ru/schedule','kozlov':'https://kozlovclub.ru/', 'butman':'https://moscow.butmanclub.ru/'}
MONTHS = 'января февраля марта апреля мая июня июля августа сентября октября ноября декабря'.split()
WORDS = {'Атмосфера':'уют|интерьер|романти|атмосфер|обстанов',
         'Кухня':'кухн|десерт|блюд|меню|вкус', 'Сервис':'обслуж|персонал|сервис|официант',
         'Музыка':'музык|громк|тихо|шум'}


def now():
    return datetime.now(timezone(timedelta(hours=3))).replace(tzinfo=None)


def urls(catalog):
    return {**{x['id']:REST+x['id'] for x in catalog if x['kind']=='Еда'}, **CLUBS}


def analyze(data):
    texts = [x['text'].strip().lower() for x in data['placeReviews'] if (x.get('text') or '').strip()]
    place = data['place']
    stats = dict(rating=float(place['rating']), price=2*int(place['averageBill']),
                 total=int(data['counters']['reviews']), sample=len(texts),
                 mentions={k:sum(1 for s in texts if re.search(p,s)) for k,p in WORDS.items()})
    if not texts or not 0 <= stats['rating'] <= 10 or stats['price']<=0 or stats['total']<len(texts):
        raise ValueError('Неполные данные')
    return stats


def shows(key, html):
    if key=='kino':
        raw=re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>',html,re.S)
        for movie in json.loads(raw[1])['props']['pageProps']['data']['events']:
            if movie.get('type')!='MOVIE' or movie.get('hideSchedule') or not movie.get('duration'):
                continue
            for slot in movie['showtimes']:
                if not slot.get('isSaleAvailable') or (slot.get('availableTicketsCount') or 0)<2:
                    continue
                at=datetime.fromisoformat(slot['datetime']).astimezone(timezone(timedelta(hours=3)))
                price=slot.get('price')
                yield dict(show=movie['title'],date=str(at.date()),time=at.strftime('%H:%M'),
                           price=2*price if isinstance(price,int) and price>0 else None,
                           scene=slot['location']['title'],fee=str(movie.get('duration') or '')+' мин · '+str(movie.get('ageRestriction') or '0')+'+',
                           url='https://cinema1909.ru/movies/'+movie['slug'])
        return
    if key=='butman':
        for path, day, h, m, title in re.findall(r'href="(/concerts/[^"/]*_(20\d\d-\d\d-\d\d)_(\d\d)-(\d\d))"[^>]*>([^<]+)<',html):
            if title.strip() not in ('Подробнее','Купить билет',''):
                yield dict(show=unescape(title.strip()),date=day,time=h+':'+m,
                           price=None,url=CLUBS[key]+path[1:])
        return
    for part in html.split('<div class="event ')[1:]:
        block=unescape(part.partition('<!-- desc -->')[0])
        when=re.search(r', (\d+) ([а-я]+) (20\d\d) \(([^)]*)\)',block)
        name=re.search(r'href="(https://kozlovclub.ru/event/[^"]+)"[^>]*>([^<]+)</a>',block)
        clock=re.search(r'data-time="(\d\d:\d\d)"',block)
        fee=re.search(r'row row_2">\s*([^<]+)',block)
        if not (when and name and clock and fee):
            continue
        terms=' '.join(fee[1].lower().split())
        digits=re.fullmatch(r'(?:от )?(\d[\d ]*) руб\.?',terms)
        price=2*int(digits[1].replace(' ','')) if digits else (0 if terms=='вход свободный' else None)
        day=datetime(int(when[3]),MONTHS.index(when[2])+1,int(when[1]))
        yield dict(show=name[2].strip(),url=name[1],date=str(day.date()),time=clock[1],fee=terms,
                   price=price,scene=when[4].split(',')[0],other='myasnitskaya_1' in block[:160])


def fetch(key,url):
    with urlopen(Request(url,headers={'User-Agent':'Vdvoem/1.1'}),timeout=7) as res:
        page=res.read(5_000_000).decode()
    stamp=now().isoformat(timespec='minutes')
    if key in CLUBS:
        unique={(x['date'],x['time'],x['url']):x for x in shows(key,page)
                if x['date']+'T'+x['time']>stamp and x['show']}
        rows=[unique[k] for k in sorted(unique)]
        if not rows:
            raise ValueError('Пустая афиша')
    else:
        raw=re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>',page,re.S)
        rows=analyze(json.loads(raw[1])['props']['pageProps']['response']['data'])
    return dict(data=rows,stamp=stamp)


def refresh(catalog, old, save=None):
    data, errors = old.copy(), []
    with ThreadPoolExecutor(8) as pool:
        jobs={k:pool.submit(fetch,k,u) for k,u in urls(catalog).items()}
        for k,job in jobs.items():
            try:
                entry=job.result()
                if save:
                    save(k,entry,urls(catalog)[k])
                data[k]=entry
            except Exception:
                errors.append(k)
    return data,errors
