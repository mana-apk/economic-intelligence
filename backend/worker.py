"""Bounded in-process workers, persistent job journal; one application instance required."""
import time,threading,datetime as dt,concurrent.futures,logging
from . import db,connectors,quality,registry
LOCK=threading.RLock(); STOP=threading.Event(); LOG=logging.getLogger('eip.worker'); PERIOD={'five_minutes':300,'hourly':3600,'daily':86400,'weekly':604800}
ACTIVE={'queued','running','cancelling'}
def enqueue(ids=None,kind='manual'):
 with LOCK:
  for j in db.active_jobs():
   if j['status'] in ACTIVE and j.get('trigger')==kind and j.get('sourceIds')==ids:return j
  if len(db.active_jobs())>=32:raise ValueError('Job queue full')
  return db.put('jobs_v3',dict(id=db.uid(),status='queued',progress=0,createdAt=db.now(),sourceIds=ids,trigger=kind,results=[]))
def cancel(id):
 with LOCK:
  j=db.get('jobs_v3',id)
  if j and j['status'] in ('queued','running'):j['status']='cancelled' if j['status']=='queued' else 'cancelling';db.put('jobs_v3',j)
  return j

def fetch_one(s):
 with LOCK:
  s=db.get('sources',s['id']) or s
  if not registry.enabled(s):return dict(source=s['id'],status='unavailable')
  started=db.now();s.update(lastAttempt=started,status='checking');db.put('sources',s)
 try:
  rows,news,errors=connectors.CONNECTORS[s['connector']](s)
  if s['connector'] in {'fed_news','bls_calendar'}:
   db.put('feed_snapshots_v3',{'id':s['id'],'items':news,'received':db.now()})
  elif not rows:raise ValueError('empty source response')
  if errors and s['id'] in quality.MARKET_SOURCES and s['id'] not in {'kraken','tsetmc','twelve','massive-stock','massive-fx','alpaca-stock'}:raise ValueError('incomplete market response')
  db.insert_obs(rows)
  s.update(status='partial' if errors else 'operational',lastUpdated=db.now(),errors=errors)
  db.put('sources',s);return dict(source=s['id'],status=s['status'],observations=len(rows),errors=errors)
 except Exception as e:
  # No upstream response content, URL, credentials or exception message in logs.
  s.update(status='error',errors=[type(e).__name__]);db.put('sources',s)
  return dict(source=s['id'],status='error',error=type(e).__name__)

def evaluate_alerts():
 current={(r['metric'],r['source'],r['unit']):r for r in quality.current_rows()}
 for a in db.allrows('alerts_v3'):
  r=current.get((a['metric'],a['source'],a['unit']))
  old=dict(a)
  if not r:
   a.update(status='no_current_data');[a.pop(k,None) for k in ('lastValue','date','expiresAt')]
  else:a.update(status='triggered' if (r['value']>a['threshold'] if a['operator']=='gt' else r['value']<a['threshold']) else 'watching',lastValue=r['value'],date=r['date'],expiresAt=min(r['expiresAt'],r.get('comparisonExpiresAt',r['expiresAt'])))
  if a!=old:db.put('alerts_v3',a,a['owner'])

def loop():
 # Independent futures for each source: slow macro jobs cannot monopolize market lane.
 running={}; jobs={}; last_prune=0; last_heartbeat=0; market_pool=concurrent.futures.ThreadPoolExecutor(max_workers=5); macro_pool=concurrent.futures.ThreadPoolExecutor(max_workers=2); feed_pool=concurrent.futures.ThreadPoolExecutor(max_workers=2)
 try:
  while not STOP.is_set():
   try:
    for id,(future,jid) in list(running.items()):
     if not future.done():continue
     del running[id]
     try:res=future.result()
     except Exception:res={'source':id,'status':'error','error':'worker_failure'}
     if jid in jobs:jobs[jid]['results'].append(res)
    sources={s['id']:s for s in db.allrows('sources') if s.get('active') and s.get('connector') in connectors.CONNECTORS and registry.enabled(s)}
    with LOCK:
     for j in reversed(db.active_jobs()):
      if j['status']=='queued':
       ids=[id for id in sources if j['sourceIds'] is None or id in j['sourceIds']]
       j.update(status='running',startedAt=db.now());db.put('jobs_v3',j);jobs[j['id']]={'pending':ids,'results':[],'total':len(ids)}
     for jid,state in list(jobs.items()):
      j=db.get('jobs_v3',jid)
      if j['status']=='cancelling':state['pending'].clear()
      for id in list(state['pending']):
       if id not in sources:state['pending'].remove(id);state['results'].append({'source':id,'status':'unavailable'});continue
       if id in running:continue
       s=sources[id];pool=market_pool if id in quality.MARKET_SOURCES else feed_pool if s['connector'] in {'fed_news','bls_calendar'} else macro_pool
       last=s.get('lastAttempt')
       if last and (quality.clock()-quality.parse(last)).total_seconds()<PERIOD[s['frequency']]:
        state['pending'].remove(id);state['results'].append({'source':id,'status':'not_due'});continue
       running[id]=(pool.submit(fetch_one,s),jid);state['pending'].remove(id)
      old=dict(j);j['results']=list(state['results']);j['progress']=round(100*len(state['results'])/max(state['total'],1))
      if not state['pending'] and not any(owner==jid for _,owner in running.values()):
       bad=sum(x['status'] not in ('operational','not_due') for x in state['results']);skipped=sum(x['status']=='not_due' for x in state['results']);j.update(status='cancelled' if j['status']=='cancelling' else ('no_sources' if not state['total'] else 'skipped' if skipped==state['total'] else 'failed' if bad==state['total'] else 'partial' if bad else 'completed'),finishedAt=db.now());del jobs[jid]
      if old!=j:db.put('jobs_v3',j)
     schedule=db.get('settings','schedule_v3') or {}
     if schedule.get('enabled',True):
      due=[]
      pending={id for state in jobs.values() for id in state['pending']}
      for id,s in sources.items():
       if id in running or id in pending:continue
       last=s.get('lastAttempt');period=PERIOD[s['frequency']]
       if not last or (quality.clock()-quality.parse(last)).total_seconds()>=period:due.append(id)
      if due and len(db.active_jobs())<32:
       j=db.put('jobs_v3',dict(id=db.uid(),status='queued',progress=0,createdAt=db.now(),sourceIds=due,trigger='scheduled',results=[]))
    if time.monotonic()-last_heartbeat>=15:
     db.put('monitor_v4',{'id':'worker','date':db.now(),'runningSources':len(running)});last_heartbeat=time.monotonic()
    if time.monotonic()-last_prune>3600:db.prune_jobs();last_prune=time.monotonic()
    if db.allrows('alerts_v3',limit=1):evaluate_alerts()
   except Exception:LOG.exception('Worker tick failed')
   STOP.wait(2)
 finally:
  market_pool.shutdown(wait=True,cancel_futures=True);macro_pool.shutdown(wait=True,cancel_futures=True);feed_pool.shutdown(wait=True,cancel_futures=True)
def start():
 STOP.clear()
 db.remove('monitor_v4','worker')
 for j in db.active_jobs():
  if j['status'] in ('running','cancelling'):j['status']='interrupted';db.put('jobs_v3',j)
 thread=threading.Thread(target=loop,daemon=True);thread.start();return thread
