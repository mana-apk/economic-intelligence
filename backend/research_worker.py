"""Optional bounded research refresh; runs independently of the current quote worker."""
import os,threading,time,logging
from . import db,finance as f,finance_api as api,quality
from fastapi import HTTPException
STOP=threading.Event();LOG=logging.getLogger('eip.research')
def tasks():
 out=[]
 bars=[x.strip() for x in os.getenv('EIP_AUTO_BARS','').split(',') if x.strip()]
 codal=[x.strip() for x in os.getenv('EIP_AUTO_CODAL','').split(',') if x.strip()]
 sec=[x.strip() for x in os.getenv('EIP_AUTO_SEC','').split(',') if x.strip()]
 if len(bars)>5 or len(codal)>5 or len(sec)>5:raise ValueError('Maximum five configured research targets per category')
 for item in dict.fromkeys(bars):
  id,interval=item.rsplit(':',1);interval=int(interval);s=f.spec(id)
  if interval not in s['intervals']:raise ValueError('Unsupported bar interval')
  if f.approved(s['source']):out.append(('bars_v4',item,lambda id=id,interval=interval:f.get_bars(id,interval),300))
 if os.getenv('EIP_APPROVE_CODAL')=='1':
  for id in dict.fromkeys(codal):out.append(('codal_v4',id,lambda id=id:f.codal(id),300))
 if os.getenv('EIP_APPROVE_SEC')=='1':
  for id in dict.fromkeys(sec):out.append(('sec_v4',id,lambda id=id:f.sec_facts(id),3600))
 return out

def start():
 jobs=tasks()
 if not jobs:return None
 STOP.clear()
 def run():
  while not STOP.is_set():
   for kind,key,fn,period in jobs:
    if STOP.is_set():break
    if kind=='bars_v4' and not f.registry.enabled(db.get('sources',key.split(':',1)[0]) or {}):continue
    if not (db.get('settings','schedule_v3') or {}).get('enabled',True):break
    old=db.get('finance_attempt_v4',kind+':'+key)
    if old and time.time()-old['time']<period:continue
    try:api.refresh(kind,key,fn,'research-worker',period)
    except HTTPException as e:
     if e.status_code!=429:LOG.warning('Research refresh failed: %s %s',kind,e.status_code)
    except Exception:LOG.exception('Research worker failed')
   STOP.wait(10)
 thread=threading.Thread(target=run,daemon=True);thread.start();return thread
