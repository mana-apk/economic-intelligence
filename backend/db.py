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
obs=Table('observations',meta,Column('category',String(40),primary_key=True),Column('metric',String(100),primary_key=True),Column('source',String(128),primary_key=True),Column('date',String(40),primary_key=True),Column('en',String(200),nullable=False),Column('fa',String(200),nullable=False),Column('unit',String(50),nullable=False),Column('value',Float,nullable=False),Column('received',String(40),nullable=False),Column('published',String(40)),Column('validation',String(40),nullable=False))
Index('ix_observations_metric_date',obs.c.metric,obs.c.date)
def now(): return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
def uid(): return uuid.uuid4().hex
def init(): meta.create_all(engine)
def get(kind,id,owner=None):
 q=select(records).where(records.c.kind==kind,records.c.id==id)
 if owner is not None:q=q.where(records.c.owner==owner)
 with engine.connect() as c:r=c.execute(q).mappings().first()
 return json.loads(r['payload']) if r else None
def allrows(kind,owner=None):
 q=select(records.c.payload).where(records.c.kind==kind)
 if owner is not None:q=q.where(records.c.owner==owner)
 with engine.connect() as c:return [json.loads(x[0]) for x in c.execute(q.order_by(records.c.updated.desc()))]
def put(kind,obj,owner=''):
 key=obj['id']; data={'kind':kind,'id':key,'owner':owner,'payload':json.dumps(obj,ensure_ascii=False,allow_nan=False),'updated':now()}
 with engine.begin() as c:
  r=c.execute(update(records).where(records.c.kind==kind,records.c.id==key).values(**data))
  if not r.rowcount:c.execute(insert(records).values(**data))
 return obj
def remove(kind,id):
 with engine.begin() as c:c.execute(delete(records).where(records.c.kind==kind,records.c.id==id))
def insert_obs(rows):
 with engine.begin() as c:
  for r in rows:
   key=[obs.c[k]==r[k] for k in ('category','metric','source','date')]
   if not c.execute(update(obs).where(*key).values(**r)).rowcount:c.execute(insert(obs).values(**r))
def observations(category=None,metric=None,start=None,end=None,sources=None,metrics=None,limit=20000):
 q=select(obs)
 if category and category not in ('overview','history'):q=q.where(obs.c.category==category)
 if metric:q=q.where(obs.c.metric==metric)
 if start:q=q.where(obs.c.date>=start)
 if end:q=q.where(obs.c.date<=end+'T23:59:59Z')
 if sources:q=q.where(obs.c.source.in_(sources))
 if metrics:q=q.where(obs.c.metric.in_(metrics))
 with engine.connect() as c:return [dict(r) for r in c.execute(q.order_by(obs.c.date.desc(),obs.c.source).limit(limit)).mappings()]
