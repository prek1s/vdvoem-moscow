"""Вдвоём. Запуск python app.py [--no-browser] [--export]."""
import base64
import http.client
import json
import mimetypes
import os
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

import database as db
import sources
import planner

for ext,mime in [('.ttf','font/ttf'),('.webp','image/webp'),('.svg','image/svg+xml'),('.js','text/javascript')]:
    mimetypes.add_type(mime,ext)
HOST='127.0.0.1'
PORTS=range(18761,18773)
WEB=db.ROOT/'web'
CACHE=Path(os.getenv('LOCALAPPDATA') or Path.home())/'Vdvoem'/'mirny'/'snapshot.json'
LOCK=threading.Lock()
NAMES={'kino':'Кинотеатр «Художественный»','kozlov':'Клуб Алексея Козлова','butman':'Джаз-клуб Игоря Бутмана'}
mode='PostgreSQL' if db.DSN else 'Локальный каталог'


def load():
    global catalog,snapshot,points,flowers,rows
    if db.DSN:
        db.init()
        catalog,snapshot,points,flowers=db.load()
    else:
        catalog,snapshot,points,flowers=db.files()
        try:
            extra=json.loads(CACHE.read_text('utf8'))
            for k,old in snapshot.items():
                entry=extra.get(k,{})
                if entry.get('stamp','')>old['stamp']:
                    planner.cards(catalog,{**snapshot,k:entry})
                    snapshot[k]=entry
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            pass
    from urllib.parse import quote
    links=db.read('place_links')
    for point in points:
        point['url']='https://yandex.ru/maps/?text='+quote(point['name']+' Москва')
        point.setdefault('official_url',links.get(point['name']))
    NAMES.update({x['id']:x['venue'] for x in catalog})
    rebuild()


def rebuild():
    global rows
    photos=db.read('photos')
    fresh=planner.cards(catalog,snapshot)
    by_id={x['id']:x for x in fresh}
    for p in points:
        card=by_id.get(p.get('idea'))
        if card:
            p['avg_check_2']=card['price']
            card.update(coords=p['coords'],opens=p['hours'].get('2','').split('-')[0])
    for card in fresh:
        card['photo']=photos.get(str(card['pic']))
    rows=fresh


def refresh():
    global snapshot,rows
    data,failed=sources.refresh(catalog,snapshot,db.update if db.DSN else None)
    warning=''
    if not db.DSN and len(failed)<len(data):
        try:
            CACHE.parent.mkdir(parents=True,exist_ok=True)
            tmp=CACHE.with_suffix('.tmp')
            tmp.write_text(json.dumps(data,ensure_ascii=False),'utf8')
            tmp.replace(CACHE)
        except OSError:
            warning='Новые данные доступны до закрытия приложения.'
    snapshot=data
    rebuild()
    return dict(total=len(data),errors=[NAMES[k] for k in failed],warning=warning)


def info():
    out=[]
    for key,v in snapshot.items():
        data=v['data']
        events=isinstance(data,list)
        count=sum(x['date']+'T'+x['time']>sources.now().isoformat() for x in data) if events else data['sample']
        out.append(dict(name=NAMES[key],url=sources.urls(catalog)[key],stamp=v['stamp'],count=count,events=events))
    return out


def page(offline=False):
    html=(WEB/'index.html').read_text('utf8')
    if offline:
        def uri(f):
            return 'data:'+mimetypes.guess_type(f.name)[0]+';base64,'+base64.b64encode(f.read_bytes()).decode()
        css=(WEB/'style.css').read_text('utf8').replace('manrope.ttf',uri(WEB/'manrope.ttf'))
        html=html.replace('<link rel="stylesheet" href="style.css">','<style>'+css+'</style>')
        payload=dict(rows=rows,info=info(),images={f.stem:uri(f) for f in WEB.iterdir() if f.suffix in ('.webp','.jpg')})
        html=html.replace('src="icon.svg"','src="'+uri(WEB/'icon.svg')+'"').replace('href="icon.svg"','href="'+uri(WEB/'icon.svg')+'"')
        html=html.replace('<script src="ui.js"></script>','<script>window.offline='+
                          json.dumps(payload,ensure_ascii=False).replace('<',r'\u003c')+';\n'+
                          (WEB/'ui.js').read_text('utf8')+'</script>')
        html+='<!--'+(WEB/'OFL.txt').read_text('utf8')+'-->'
    return html.encode()


def generate(q):
    from datetime import datetime
    if not isinstance(q,dict) or type(q.get('budget'))!=int or not 0<=q['budget']<=9999999:
        raise ValueError('Проверьте бюджет.')
    if datetime.fromisoformat(q['date']+'T'+q['time'])<=sources.now():
        raise ValueError('Начало маршрута должно быть в будущем.')
    q={k:q[k] for k in ('date','time','district','mood','budget','taxi','wants_flowers','count','first') if k in q}
    q.setdefault('taxi',False)
    q['excluded_ids']=[]
    plans=[]
    for _ in range(3):
        route=planner.build_evening(q,points,flowers)
        if 'error' in route:
            break
        q['excluded_ids'].append(route['chosen_id'])
        plans.append(dict(evening=route,invite=planner.generate_invitation(route,q)))
    return dict(plans=plans,error=None if plans else route['error'])


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send(self,value,code=200,mime='application/json; charset=utf-8',download=False):
        body=value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        if download:
            self.send_header('Content-Disposition','attachment; filename="Vdvoem.html"')
        self.end_headers()
        self.wfile.write(body)

    def handle_api(self):
        if self.headers.get_all('Host')!=[f'{HOST}:{self.server.server_port}']:
            return self.send({'error':'Неверный адрес'},403)
        url=urlsplit(self.path)
        path=url.path
        if self.command=='POST':
            if self.headers.get('X-Vdvoem')!='1':
                return self.send({'error':'Запрос отклонён'},403)
            if path=='/refresh':
                if not LOCK.acquire(False):
                    return self.send({'error':'Обновление уже выполняется.'},409)
                try:
                    return self.send(refresh())
                finally:
                    LOCK.release()
            length=int(self.headers.get('Content-Length',0))
            if length<1 or length>4_000_000:
                raise ValueError
            q=json.loads(self.rfile.read(length))
            if path=='/api/generate':
                return self.send(generate(q))
            if path=='/personal' and db.DSN:
                return self.send(db.personal(q['profile'],q.get('state')))
        else:
            self.server.last=time.monotonic()
            if path=='/':
                return self.send(page(),200,'text/html; charset=utf-8')
            if path=='/mobile':
                return self.send(page(True),200,'text/html; charset=utf-8',True)
            if path=='/clock':
                return self.send(dict(app='Vdvoem-MK',day=str(sources.now().date()),time=sources.now().strftime('%H:%M'),now=sources.now().isoformat(timespec='minutes'),mode=mode))
            if path=='/ideas':
                args=parse_qs(url.query,keep_blank_values=True,max_num_fields=4)
                if any(len(v)!=1 for v in args.values()):
                    raise ValueError
                return self.send(planner.recommend(rows,sources.now(),**{k:v[0] for k,v in args.items()}))
            if path=='/sources':
                return self.send(info())
            if path=='/api/catalog':
                return self.send(points)
            if path=='/api/flowers':
                return self.send(flowers)
            if path in ('/api/tips','/api/events'):
                return self.send(dict(events=[x for x in rows if x.get('start','')>sources.now().isoformat()]) if path=='/api/events' else db.read('tips'))
            if path.startswith(('/place/','/api/place/')):
                point=next((x for x in points if x['id']==path.split('/')[-1]),None)
                if point and path.startswith('/api'):
                    return self.send(point)
                if point:
                    path='/place.html'
            f=WEB/path[1:]
            if f.parent==WEB and f.suffix in ('.js','.css','.html','.svg','.webp','.jpg','.ttf','.ico') and f.is_file():
                return self.send(f.read_bytes(),200,mimetypes.guess_type(f.name)[0] or 'application/octet-stream')
        self.send({'error':'Нет такой страницы'},404)

    def do_GET(self):
        try:
            self.handle_api()
        except (ValueError,KeyError,TypeError,AttributeError) as err:
            self.send({'error':str(err) if isinstance(err,ValueError) and str(err) else 'Проверьте параметры запроса.'},400)
        except Exception:
            self.send({'error':'Не удалось выполнить операцию. Проверьте подключение к базе.'},503)
    do_POST=do_GET


class PlannerServer(ThreadingHTTPServer):
    # На Windows SO_REUSEADDR разрешает разным процессам слушать один порт.
    allow_reuse_address = False
    allow_reuse_port = False

    def server_bind(self):
        import socket
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def main():
    global mode
    import portable
    if '--local' in sys.argv:
        db.DSN=None
    elif not db.DSN and (portable.binaries()/'pg_ctl.exe').is_file():
        db.DSN=portable.start()
    mode='PostgreSQL' if db.DSN else 'Локальный каталог'
    load()
    if '--export' not in sys.argv and snapshot['kino']['stamp'][:10]<str(sources.now().date()):
        def daily_movies():
            with LOCK:
                try:
                    value=sources.fetch('kino',sources.CLUBS['kino'])
                    if db.DSN:
                        db.update('kino',value,sources.CLUBS['kino'])
                    snapshot['kino']=value
                    rebuild()
                except Exception:
                    pass  # Последние опубликованные сеансы остаются доступны.
        threading.Thread(target=daily_movies,daemon=True).start()
    if '--export' in sys.argv:
        Path('Vdvoem.html').write_bytes(page(True))
        return
    manual='--no-browser' in sys.argv
    for port in PORTS:
        url=f'http://{HOST}:{port}/'
        try:
            server=PlannerServer((HOST,port),Handler)
        except OSError:
            if manual:
                continue
            try:
                conn=http.client.HTTPConnection(HOST,port,timeout=.4)
                conn.request('GET','/clock')
                clock=json.loads(conn.getresponse().read(1024))
                if clock.get('app')!='Vdvoem-MK' or clock.get('mode')!=mode:
                    continue
                server=None
            except Exception:
                continue
        if sys.stdout:
            print(url,flush=True)
        if not manual:
            webbrowser.open(url)
        if server:
            with server:
                server.timeout=1
                server.last=time.monotonic()
                while manual or time.monotonic()-server.last<600:
                    server.handle_request()
        return
    raise OSError('Все порты заняты.')


if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception:
        if sys.stderr:
            raise
        import ctypes
        ctypes.windll.user32.MessageBoxW(0,'Не удалось запустить «Вдвоём». Проверьте PostgreSQL и журнал setup.log. Если в пути профиля есть кириллица, укажите VDVOEM_HOME на доступный каталог с латинским именем. Для работы без БД запустите Vdvoem.exe --local.','Вдвоём',16)
