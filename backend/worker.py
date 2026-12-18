import time,threading,datetime as dt,concurrent.futures,logging
from . import db,connectors
LOCK=threading.RLock(); STOP=threading.Event(); LOG=logging.getLogger('eip.worker'); PERIOD={'hourly':3600,'daily':86400,'weekly':604800}
def enqueue(ids=None,kind='manual'):
 with LOCK:
  for j in db.allrows('jobs'):
   if j['status'] in ('queued','running','cancelling'):return j
  return db.put('jobs',dict(id=db.uid(),status='queued',progress=0,createdAt=db.now(),sourceIds=ids,trigger=kind,results=[]))
def cancel(id):
 with LOCK:
  j=db.get('jobs',id)
  if j and j['status'] in ('queued','running'):j['status']='cancelled' if j['status']=='queued' else 'cancelling';db.put('jobs',j)
  return j
def fetch_one(s):
 for attempt in range(2):
  try:
   rows,news,errors=connectors.CONNECTORS[s['connector']](s)
   db.insert_obs(rows)
   for n in news:db.put('news',n)
   s.update(status='partial' if errors else 'operational',lastUpdated=db.now(),lastAttempt=db.now(),errors=errors)
   db.put('sources',s);return dict(source=s['id'],status=s['status'],observations=len(rows),news=len(news),errors=errors)
  except Exception as e:
   error=type(e).__name__
   if attempt==0:time.sleep(2)
 s.update(status='error',lastAttempt=db.now(),errors=[error]);db.put('sources',s);return dict(source=s['id'],status='error',error=error)
def process(j):
 with LOCK:
  if db.get('jobs',j['id'])['status']!='queued':return
  j.update(status='running',startedAt=db.now());db.put('jobs',j)
 sources=[s for s in db.allrows('sources') if s['active'] and s.get('connector') in connectors.CONNECTORS and (j['sourceIds'] is None or s['id'] in j['sourceIds'])]
 try:
  with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
   # schedule at most three at once; cancellation prevents dispatching remaining sources.
   for i in range(0,len(sources),3):
    if db.get('jobs',j['id'])['status']=='cancelling':break
    for f in concurrent.futures.as_completed([pool.submit(fetch_one,s) for s in sources[i:i+3]]):
     j['results'].append(f.result())
     with LOCK:
      j['status']=db.get('jobs',j['id'])['status'];j['progress']=round(100*len(j['results'])/max(len(sources),1));db.put('jobs',j)
  with LOCK:
   cancelled=db.get('jobs',j['id'])['status']=='cancelling'; bad=sum(x['status']!='operational' for x in j['results'])
   j.update(status='cancelled' if cancelled else ('no_sources' if not sources else ('failed' if bad==len(sources) and all(x['status']=='error' for x in j['results']) else 'partial' if bad else 'completed')),finishedAt=db.now())
   if not cancelled:j['progress']=100
   db.put('jobs',j)
  evaluate_alerts()
 except Exception:
  LOG.exception('Job processing failed');j.update(status='failed',finishedAt=db.now());db.put('jobs',j)
def evaluate_alerts():
 for a in db.allrows('alerts'):
  rows=db.observations(metric=a['metric'],limit=1)
  if rows:
   r=rows[0]; a.update(status='triggered' if (r['value']>a['threshold'] if a['operator']=='gt' else r['value']<a['threshold']) else 'watching',lastValue=r['value'],source=r['source'],date=r['date']);db.put('alerts',a,a['owner'])
def tick():
 if not any(j['status'] in ('queued','running','cancelling') for j in db.allrows('jobs')):
  schedule=db.get('settings','schedule')
  if schedule and schedule.get('enabled'):
   due=[]
   for s in db.allrows('sources'):
    if not s['active'] or not s.get('connector'):continue
    last=s.get('lastAttempt')
    if not last or time.time()-dt.datetime.fromisoformat(last).timestamp()>=PERIOD[s.get('frequency','daily')]:due.append(s['id'])
   if due:enqueue(due,'scheduled')
 for j in reversed(db.allrows('jobs')):
  if j['status']=='queued':process(j);break
def loop():
 while not STOP.is_set():
  try:tick()
  except Exception:LOG.exception('Worker tick failed')
  STOP.wait(3)
def start():
 STOP.clear()
 for j in db.allrows('jobs'):
  if j['status'] in ('running','cancelling'):j['status']='interrupted';db.put('jobs',j)
 thread=threading.Thread(target=loop,daemon=True);thread.start();return thread
