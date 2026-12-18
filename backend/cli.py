import argparse,os,json,sqlite3
from . import db,registry,security,worker
p=argparse.ArgumentParser();p.add_argument('command',choices=['init','collect','backup','restore','registry']);p.add_argument('path',nargs='?');a=p.parse_args()
if a.command=='init':db.init();registry.seed();security.bootstrap();print('Initialized')
elif a.command=='registry':print(json.dumps(registry.entries(),ensure_ascii=False,indent=2))
elif a.command=='collect':
 db.init();registry.seed();j=worker.enqueue();worker.process(j);j=db.get('jobs',j['id']);print(json.dumps(j,ensure_ascii=False));raise SystemExit(0 if j['status']=='completed' else 1)
elif a.command in ('backup','restore'):
 if not db.URL.startswith('sqlite:///') or not a.path:raise SystemExit('SQLite path required; use pg_dump/pg_restore for PostgreSQL')
 src=db.URL[len('sqlite:///'):]; db.engine.dispose()
 if a.command=='restore':src,a.path=a.path,src
 with sqlite3.connect(src) as source,sqlite3.connect(a.path) as dest:source.backup(dest)
 print('Done (stop server before restore)')
