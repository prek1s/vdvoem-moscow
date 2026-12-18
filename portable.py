"""Отдельный кластер для демонстрации на Windows. Системные службы не изменяются."""
import os
from pathlib import Path
import secrets
import subprocess
import sys


def binaries():
    root = Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
    return root/'postgres'/'bin'


def start():
    import psycopg
    home = Path(os.environ['LOCALAPPDATA'])/'Vdvoem'/'mirny'/'pg19'
    home.mkdir(parents=True,exist_ok=True)
    data = home/'data'
    key = home/'local.pass'
    def run(command,*args):
        with (home/'setup.log').open('ab') as log:
            return subprocess.run([str(binaries()/(command+'.exe')),*map(str,args)],
                                  stdout=log,stderr=log,stdin=subprocess.DEVNULL,
                                  creationflags=subprocess.CREATE_NO_WINDOW).returncode
    if not (data/'PG_VERSION').exists():
        if not key.exists():
            key.write_text(secrets.token_hex(24),encoding='ascii')
        if run('initdb','-D',data,'-U','vdvoem','-E','UTF8','--locale=C','-A','scram-sha-256','--pwfile',key):
            raise RuntimeError('Не удалось создать локальный кластер. См. setup.log')
    if run('pg_ctl','-D',data,'status'):
        if run('pg_ctl','-D',data,'-l',home/'postgres.log','-o','-h 127.0.0.1 -p 54837','-w','start'):
            raise RuntimeError('Не удалось запустить PostgreSQL на порту 54837.')
    dsn='host=127.0.0.1 port=54837 user=vdvoem password='+key.read_text('ascii').strip()
    with psycopg.connect(dsn,dbname='postgres',autocommit=True) as db:
        if not db.execute("SELECT 1 FROM pg_database WHERE datname='vdvoem'").fetchone():
            db.execute('CREATE DATABASE vdvoem')
    return dsn+' dbname=vdvoem'
