"""Общий каталог. Все записи времени в БД относятся к Москве."""
import json
import os
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parent
SCHEMA = ROOT / 'sql/schema.sql'
DSN = os.getenv('VDVOEM_DSN')
FIELDS = 'id title venue address kind moods price duration last note url pic priority closed months'.split()


def read(name):
    return json.loads((ROOT / ('data/' + name + '.json')).read_text('utf8'))


def files():
    return read('ideas_catalog'), read('ideas_snapshot'), read('catalog'), read('flowers')


def connect():
    import psycopg
    if not DSN:
        raise ValueError('Укажите VDVOEM_DSN')
    return psycopg.connect(DSN, connect_timeout=4, options='-c search_path=vdvoem,pg_catalog')


def insert(cur, table, *args):
    # Имена таблиц задаются только в этом модуле.
    cur.execute(f"INSERT INTO {table} VALUES ({','.join(['%s']*len(args))})", args)


def source_rows(cur, key, value, url):
    data = value['data']
    insert(cur, 'источник', key, url, value['stamp'])
    if isinstance(data, list):
        for event in data:
            insert(cur, 'событие', key, event['url'], event['date']+' '+event['time'],
                   event['show'], event['price'], event.get('scene'), event.get('other'), event.get('fee'))
    else:
        insert(cur, 'ресторан', key, key, data['rating'], data['price'], data['total'], data['sample'])
        for topic, count in data['mentions'].items():
            insert(cur, 'тема', key, topic, count)


def seed(cur, migrating=False):
    from sources import urls
    ideas, snap, points, flowers = files()
    for n, x in enumerate(ideas):
        item = {'priority': 0, 'closed': [], 'months': [], **x}
        if migrating and cur.execute('SELECT 1 FROM идея WHERE код_идеи=%s',(x['id'],)).fetchone():
            cur.execute("UPDATE идея SET порядок=%s,название=%s,место=%s,адрес=%s,категория=%s,настроения=%s,цена=%s,минут=%s,начать_до=%s,описание=%s,ссылка=%s,фото=%s,приоритет=%s,выходные=%s,месяцы=%s WHERE код_идеи=%s",
                        (n,*(item[k] for k in FIELDS[1:]),x['id']))
            continue
        insert(cur, 'идея', x['id'], n, *(item[k] for k in FIELDS[1:]))
    for key, url in urls(ideas).items():
        if not migrating or not cur.execute('SELECT 1 FROM источник WHERE код_источника=%s',(key,)).fetchone():
            source_rows(cur, key, snap[key], url)
    for n, x in enumerate(points + flowers):
        attrs = {k:v for k,v in x.items() if k not in
                 ('id','name','type','coords','avg_price','avg_check_2','duration')}
        if migrating and cur.execute('SELECT 1 FROM точка WHERE код_точки=%s',(x['id'],)).fetchone():
            cur.execute("UPDATE точка SET порядок=%s,название=%s,вид=%s,широта=%s,долгота=%s,цена=%s,минут=%s,свойства=%s WHERE код_точки=%s",
                        (n,x['name'],x.get('type','Цветы'),*x['coords'],x.get('avg_price',x.get('avg_check_2')),x.get('duration',15),json.dumps(attrs),x['id']))
            continue
        insert(cur, 'точка', x['id'], n, x['name'], x.get('type','Цветы'), *x['coords'],
               x.get('avg_price', x.get('avg_check_2')), x.get('duration',15),
               json.dumps(attrs, ensure_ascii=False))


def init():
    with connect() as db:
        db.execute(SCHEMA.read_text('utf8'))
        db.execute('LOCK TABLE идея IN EXCLUSIVE MODE')
        if not db.execute('SELECT 1 FROM идея LIMIT 1').fetchone():
            seed(db)
        elif not db.execute("SELECT 1 FROM источник WHERE код_источника='kino'").fetchone():
            # Сохраняем старые точки, на которые могут ссылаться личные планы.
            db.execute("UPDATE идея SET порядок=-порядок-1 WHERE порядок>=0")
            db.execute("UPDATE точка SET порядок=-порядок-1 WHERE порядок>=0")
            seed(db,migrating=True)
        # Исправление старого варианта контрольной прогулки Б4–Б6.
        db.execute("UPDATE идея SET название='Огни набережной', минут=60, начать_до='21:00' WHERE код_идеи='river' AND название='Софийская набережная' AND минут=45")
        db.execute("UPDATE точка SET минут=60 WHERE код_точки='river' AND название='Софийская набережная' AND минут=45")


def load():
    with connect() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
        ideas, points, flowers, snap = [], [], [], {}
        for key, _, *row in db.execute('SELECT * FROM идея WHERE порядок>=0 ORDER BY порядок'):
            item = dict(zip(FIELDS, [key]+row))
            item['last'] = item['last'].strftime('%H:%M')
            ideas.append(item)
        for key, _, stamp in db.execute('SELECT * FROM источник'):
            snap[key] = dict(stamp=stamp.isoformat(timespec='minutes'), data=[])
        for idea, key, rating, price, total, sample in db.execute('SELECT * FROM ресторан'):
            snap[key]['data'] = dict(rating=float(rating), price=price, total=total,
                                     sample=sample, mentions={})
        for key, name, count in db.execute('SELECT код_источника, название, упоминания FROM тема JOIN ресторан USING(код_идеи)'):
            snap[key]['data']['mentions'][name] = count
        for key, link, start, title, price, scene, other, fee in db.execute('SELECT * FROM событие ORDER BY начало, ссылка'):
            snap[key]['data'].append(dict(date=str(start.date()), time=start.strftime('%H:%M'),
                                          url=link, show=title, price=price, scene=scene, other=other, fee=fee))
        for key, _, name, kind, lat, lon, price, minutes, props in db.execute('SELECT * FROM точка WHERE порядок>=0 ORDER BY порядок'):
            item = dict(props, id=key, name=name, coords=[lat,lon])
            if kind == 'Цветы':
                flowers.append(dict(item, avg_price=price))
            else:
                points.append(dict(item, type=kind, avg_check_2=price, duration=minutes))
    return ideas, snap, points, flowers


def update(key, value, url):
    with connect() as db:
        old = db.execute('SELECT обновлён FROM источник WHERE код_источника=%s FOR UPDATE',(key,)).fetchone()
        if old and old[0].isoformat(timespec='minutes') > value['stamp']:
            return
        for table in ('ресторан', 'событие', 'источник'):
            db.execute(f'DELETE FROM {table} WHERE код_источника=%s', (key,))
        source_rows(db, key, value, url)


def personal(profile, state=None):
    """Профиль генерирует браузер. Смена личного списка атомарна."""
    code = UUID(profile)
    with connect() as db:
        if state is None:
            def joined(table, order):
                return db.execute('SELECT подробности,'+order+' FROM '+table+
                                  ' JOIN карточка USING(профиль,код_карточки) WHERE профиль=%s ORDER BY '+order,(code,))
            return dict(favs=[x for x,_ in joined('избранное','порядок')],
                        plans=[dict(card=x, start=t.isoformat(timespec='minutes'))
                               for x,t in joined('встреча','начало')])
        db.execute('DELETE FROM карточка WHERE профиль=%s',(code,))
        cards = {x['id']:x for x in state['favs'] + [p['card'] for p in state['plans']]}
        for key, card in cards.items():
            insert(db, 'карточка', code, key, card['title'], json.dumps(card, ensure_ascii=False))
            for n, point in enumerate(card.get('steps', []), 1):
                insert(db, 'остановка', code, key, n, point['id'])
        for n, card in enumerate(state['favs']):
            insert(db, 'избранное', code, card['id'], n)
        for p in state['plans']:
            insert(db, 'встреча', code, p['card']['id'], p['start'])
        return {'ok': True}


if __name__ == '__main__':
    init()
    print('Число записей в каждом наборе:', list(map(len,load())))
