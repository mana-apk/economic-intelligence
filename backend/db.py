import os, uuid, datetime as dt, json
from sqlalchemy import create_engine, MetaData, Table, Column, String, Float, Text, Index, select, insert, update, delete, event
from sqlalchemy.exc import IntegrityError
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
from dotenv import load_dotenv
load_dotenv(ROOT/'.env',override=False)
DATA=Path(os.getenv('EIP_DATA_DIR',str(ROOT/'runtime'))); DATA.mkdir(parents=True,exist_ok=True)
URL=os.getenv('DATABASE_URL',f'sqlite:///{DATA}/eip.db')
if URL.startswith('postgres://'): URL=URL.replace('postgres://','postgresql+psycopg://',1)
if URL.startswith('postgresql://'): URL=URL.replace('postgresql://','postgresql+psycopg://',1)
engine=create_engine(URL,pool_pre_ping=True,connect_args={'check_same_thread':False,'timeout':30} if URL.startswith('sqlite') else {})
if URL.startswith('sqlite'):
 @event.listens_for(engine,'connect')
 def setup(conn,_):
  conn.execute('PRAGMA journal_mode=WAL'); conn.execute('PRAGMA foreign_keys=ON')
meta=MetaData()
records=Table('records',meta,Column('kind',String(40),primary_key=True),Column('id',String(128),primary_key=True),Column('owner',String(128),nullable=False,index=True),Column('payload',Text,nullable=False),Column('updated',String(40),nullable=False))
Index('ix_records_kind_owner',records.c.kind,records.c.owner)
obs=Table('observations_v3',meta,Column('category',String(40),primary_key=True),Column('metric',String(100),primary_key=True),Column('source',String(128),primary_key=True),Column('date',String(40),primary_key=True),Column('en',String(200),nullable=False),Column('fa',String(200),nullable=False),Column('unit',String(50),nullable=False),Column('value',Float,nullable=False),Column('received',String(40),nullable=False),Column('published',String(40)),Column('validation',String(40),nullable=False),Column('evidence_hash',String(64),nullable=False),Column('evidence_url',Text,nullable=False))
Index('ix_v3_observations_metric_date',obs.c.metric,obs.c.date)
def now(): return dt.datetime.now(dt.timezone.utc).isoformat(timespec='microseconds')
def uid(): return uuid.uuid4().hex
latest=Table('latest_observations_v3',meta,*[c._copy() for c in obs.columns if c.name!='date'],Column('date',String(40),nullable=False))
revisions=Table('observation_revisions_v3',meta,Column('digest',String(64),primary_key=True),Column('payload',Text,nullable=False),Column('recorded',String(40),nullable=False))
Index('ix_v3_series',obs.c.category,obs.c.metric,obs.c.source,obs.c.date)
def init(): meta.create_all(engine)
def get(kind,id,owner=None):
 q=select(records).where(records.c.kind==kind,records.c.id==id)
 if owner is not None:q=q.where(records.c.owner==owner)
 with engine.connect() as c:r=c.execute(q).mappings().first()
 return json.loads(r['payload']) if r else None
def allrows(kind,owner=None,limit=None):
 q=select(records.c.payload).where(records.c.kind==kind)
 if owner is not None:q=q.where(records.c.owner==owner)
 q=q.order_by(records.c.updated.desc())
 if limit is not None:q=q.limit(limit)
 with engine.connect() as c:return [json.loads(x[0]) for x in c.execute(q)]
def put(kind,obj,owner=''):
 if kind=='jobs_v3':owner=obj['status']
 key=obj['id']; data={'kind':kind,'id':key,'owner':owner,'payload':json.dumps(obj,ensure_ascii=False,allow_nan=False),'updated':now()}
 if URL.startswith('sqlite'):
  from sqlalchemy.dialects.sqlite import insert as upsert
 else:
  from sqlalchemy.dialects.postgresql import insert as upsert
 stmt=upsert(records).values(**data)
 with engine.begin() as c:c.execute(stmt.on_conflict_do_update(index_elements=['kind','id'],set_={k:data[k] for k in ('owner','payload','updated')}))
 return obj
def remove(kind,id):
 with engine.begin() as c:c.execute(delete(records).where(records.c.kind==kind,records.c.id==id))
def insert_obs(rows):
 import hashlib
 from .quality import validate,MARKET_SOURCES
 with engine.begin() as c:
  for r in rows:
   validate(r)
   if r['validation']!='source_checked':raise ValueError('untrusted validation status')
   key=[obs.c[k]==r[k] for k in ('category','metric','source','date')]
   latest_key=[latest.c[k]==r[k] for k in ('category','metric','source')]
   old=c.execute(select(obs).where(*key)).mappings().first()
   prev=c.execute(select(latest).where(*latest_key)).mappings().first()
   if prev and prev['unit']!=r['unit']:raise ValueError('unit mismatch')
   if r['source'] in MARKET_SOURCES and prev:
    if r['date']<prev['date']:raise ValueError('source timestamp regressed')
    if old and old['value']!=r['value']:raise ValueError('source changed quote at identical timestamp')
   if old and old['value']==r['value'] and old['published']==r['published']:continue
   payload=json.dumps(r,sort_keys=True,ensure_ascii=False,allow_nan=False)
   digest=hashlib.sha256(payload.encode()).hexdigest()
   c.execute(insert(revisions).values(digest=digest,payload=payload,recorded=now()))
   if old:c.execute(update(obs).where(*key).values(**r))
   else:c.execute(insert(obs).values(**r))
   if not prev:c.execute(insert(latest).values(**r))
   elif r['date']>=prev['date']:c.execute(update(latest).where(*latest_key).values(**r))
def latest_observations(category=None):
 q=select(latest)
 if category and category not in ('overview','history'):q=q.where(latest.c.category==category)
 with engine.connect() as c:return [dict(r) for r in c.execute(q.order_by(latest.c.category,latest.c.metric,latest.c.source)).mappings()]
def observations(category=None,metric=None,start=None,end=None,sources=None,metrics=None,limit=20000):
 q=select(obs).where(obs.c.validation=='source_checked')
 if category and category not in ('overview','history'):q=q.where(obs.c.category==category)
 if metric:q=q.where(obs.c.metric==metric)
 if start:q=q.where(obs.c.date>=start)
 if end:q=q.where(obs.c.date< (dt.date.fromisoformat(end)+dt.timedelta(days=1)).isoformat())
 if sources:q=q.where(obs.c.source.in_(sources))
 if metrics:q=q.where(obs.c.metric.in_(metrics))
 with engine.connect() as c:return [dict(r) for r in c.execute(q.order_by(obs.c.date.desc(),obs.c.source).limit(limit)).mappings()]

def audit(action,actor,details=None):
 put('audit_v3',{'id':uid(),'action':action,'actor':actor,'date':now(),'details':details or {}},actor)

def acquire_instance():
 if URL.startswith('postgresql'):
  conn=engine.connect()
  if not conn.exec_driver_sql('SELECT pg_try_advisory_lock(80203003)').scalar():conn.close();raise RuntimeError('Another EIP instance is running')
  class Lock:
   def close(self):
    try:conn.exec_driver_sql('SELECT pg_advisory_unlock(80203003)')
    finally:conn.close()
  return Lock()
 import sys
 if sys.platform=='win32':
  import msvcrt
  f=open(DATA/'instance.lock','a+b');f.seek(0);f.write(b'0');f.flush();f.seek(0)
  try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
  except OSError:f.close();raise RuntimeError('Another EIP instance is running')
 else:
  import fcntl
  f=open(DATA/'instance.lock','a+b')
  try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except OSError:f.close();raise RuntimeError('Another EIP instance is running')
 return f


def active_jobs():
 q=select(records.c.payload).where(records.c.kind=='jobs_v3',records.c.owner.in_(['queued','running','cancelling'])).order_by(records.c.updated.desc())
 with engine.connect() as c:return [json.loads(x[0]) for x in c.execute(q)]


def prune_jobs(days=30):
 cutoff=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=days)).isoformat(timespec='microseconds')
 with engine.begin() as c:c.execute(delete(records).where(records.c.kind=='jobs_v3',records.c.owner.not_in(['queued','running','cancelling']),records.c.updated<cutoff))
