import argparse,os,json,sqlite3,base64,secrets,getpass
from . import db,registry,security
p=argparse.ArgumentParser();p.add_argument('command',choices=['init','backup','restore','registry','generate-totp','reset-admin']);p.add_argument('path',nargs='?');a=p.parse_args()
if a.command=='generate-totp':print(base64.b32encode(secrets.token_bytes(20)).decode())
elif a.command=='init':
 db.init();lock=db.acquire_instance()
 try:security.bootstrap();registry.seed();print('Initialized')
 finally:lock.close()
elif a.command=='registry':print(json.dumps(registry.entries(),ensure_ascii=False,indent=2))
elif a.command=='reset-admin':
 db.init();lock=db.acquire_instance()
 try:
  pw=getpass.getpass('New admin password (minimum 16 characters): ')
  if len(pw)<16 or len(pw)>256 or pw!=getpass.getpass('Repeat: '):raise SystemExit('Invalid or different password')
  user=os.getenv('EIP_ADMIN_USER','admin');db.put('users',{'id':user,'role':'admin','password':security.password_hash(pw)})
  for s in db.allrows('sessions_v3',user):db.remove('sessions_v3',s['id'])
  db.remove('login_v3',user);db.audit('offline_reset_admin',user);print('Admin password replaced; sessions revoked.')
 finally:lock.close()
elif a.command in ('backup','restore'):
 if not db.URL.startswith('sqlite:///') or not a.path:raise SystemExit('SQLite path required; use pg_dump/pg_restore for PostgreSQL')
 lock=db.acquire_instance()
 try:
  src=db.URL[len('sqlite:///'):]; db.engine.dispose();dst=a.path
  if a.command=='restore':src,dst=dst,src
  if not os.path.isfile(src) or os.path.abspath(src)==os.path.abspath(dst):raise SystemExit('Invalid source/destination')
  with sqlite3.connect(src) as source,sqlite3.connect(dst) as dest:source.backup(dest)
  print('Done')
 finally:lock.close()
