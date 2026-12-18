"""Research API; all upstream calls administrator-only, rate bounded, no order execution."""
import os,re,time,datetime as dt,threading,math
from fastapi import APIRouter,Depends,HTTPException,Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel,ConfigDict,Field
from . import finance as f, db,quality,security,registry
router=APIRouter(prefix='/api/v1/finance')
class Model(BaseModel):model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
class Series(Model):instrument:str=Field(max_length=100);interval:int
class Backtest(Series):fast:int=Field(ge=2,le=99);slow:int=Field(ge=3,le=100);feeBps:float=Field(ge=0,le=1000)
class Holding(Model):metric:str=Field(min_length=1,max_length=100);source:str=Field(max_length=128);unit:str=Field(max_length=50);quantity:float=Field(gt=0,le=1e12);costPerUnit:float=Field(gt=0,le=1e12)
class Filing(Model):identifier:str=Field(min_length=1,max_length=30)
REFRESH_LOCK=threading.Lock()
def refresh(kind,key,fn,actor,period=300):
 if not REFRESH_LOCK.acquire(blocking=False):raise HTTPException(429,'Research refresh busy')
 try:
  old=db.get('finance_attempt_v4','global')
  if old and time.time()-old['time']<10:raise HTTPException(429,'Wait before another upstream request')
  old=db.get('finance_attempt_v4',kind+':'+key)
  if old and time.time()-old['time']<period:raise HTTPException(429,'Refresh interval not reached')
  for id in ('global',kind+':'+key):db.put('finance_attempt_v4',{'id':id,'time':time.time()})
  try:
   data=fn();db.put(kind,data);db.put('finance_status_v4',{'id':kind+':'+key,'status':'operational','date':db.now()});db.audit('finance_refresh',actor,{'dataset':kind,'key':key});return data
  except PermissionError:
   db.put('finance_status_v4',{'id':kind+':'+key,'status':'unapproved','date':db.now()});raise HTTPException(403,'Source approval or entitlement required')
  except Exception as e:
   db.put('finance_status_v4',{'id':kind+':'+key,'status':'error','date':db.now(),'error':type(e).__name__});raise HTTPException(503,'Source unavailable or invalid response: '+type(e).__name__)
 finally:REFRESH_LOCK.release()
@router.get('/instruments',dependencies=[Depends(security.data_access)])
def instruments():return {'items':[{**x,'approved':f.approved(x['source'])} for x in f.specs()]}
def series(id,interval):
 try:s=f.spec(id)
 except ValueError:raise HTTPException(422,'Unknown instrument')
 if interval not in s['intervals']:raise HTTPException(422,'Unsupported interval')
 if not f.approved(s['source']):raise HTTPException(403,'Source approval required')
 return db.get('bars_v4',id+':'+str(interval))
@router.post('/bars/refresh')
def bars_refresh(b:Series,u=Depends(security.admin)):
 series(b.instrument,b.interval)
 return refresh('bars_v4',b.instrument+':'+str(b.interval),lambda:f.get_bars(b.instrument,b.interval),u['id'])
@router.get('/bars',dependencies=[Depends(security.data_access)])
def bars(instrument:str=Query(max_length=100),interval:int=300):
 data=series(instrument,interval)
 return {**data,'refreshStatus':db.get('finance_status_v4','bars_v4:'+instrument+':'+str(interval)),'indicators':f.indicators(data['items'])} if data else {'historical':True,'items':[],'indicators':None}
@router.post('/backtest')
def backtest(b:Backtest,u=Depends(security.current)):
 # Scope to continuously traded Coinbase USD series; no overnight gaps, splits, or corporate actions.
 if not b.instrument.startswith('coinbase:'):raise HTTPException(422,'Only continuous Coinbase series supported')
 data=series(b.instrument,b.interval)
 if not data:raise HTTPException(409,'Historical bars unavailable')
 try:return {**f.backtest(data['items'],b.interval,b.fast,b.slow,b.feeBps),'instrument':b.instrument,'evidenceHash':data['evidenceHash'],'received':data['received']}
 except ValueError as e:raise HTTPException(422,str(e))
@router.post('/fundamentals/refresh')
def fundamentals_refresh(b:Filing,u=Depends(security.admin)):
 if not re.fullmatch(r'\d{10}',b.identifier):raise HTTPException(422,'Ten-digit SEC CIK required')
 return refresh('sec_v4',b.identifier,lambda:f.sec_facts(b.identifier),u['id'],3600)
@router.get('/fundamentals',dependencies=[Depends(security.data_access)])
def fundamentals(identifier:str=Query(pattern=r'^\d{10}$')):
 if os.getenv('EIP_APPROVE_SEC')!='1':raise HTTPException(403,'SEC approval required')
 return {**(db.get('sec_v4',identifier) or {'historical':True,'items':[]}), 'refreshStatus':db.get('finance_status_v4','sec_v4:'+identifier)}
@router.post('/codal/refresh')
def codal_refresh(b:Filing,u=Depends(security.admin)):
 if not re.fullmatch(r'[\w\u0600-\u06ff]{1,30}',b.identifier):raise HTTPException(422,'Invalid symbol')
 return refresh('codal_v4',b.identifier,lambda:f.codal(b.identifier),u['id'])
@router.get('/codal',dependencies=[Depends(security.data_access)])
def codal(identifier:str=Query(min_length=1,max_length=30)):
 if os.getenv('EIP_APPROVE_CODAL')!='1':raise HTTPException(403,'Codal approval required')
 return {**(db.get('codal_v4',identifier) or {'historical':True,'items':[]}), 'refreshStatus':db.get('finance_status_v4','codal_v4:'+identifier)}
@router.post('/holdings',status_code=201)
def holding(b:Holding,u=Depends(security.current)):
 # Require known, currently published exact series. No implicit FX conversion.
 if not any((r['metric'],r['source'],r['unit'])==(b.metric,b.source,b.unit) for r in quality.current_rows()):raise HTTPException(422,'Select an eligible current series')
 with f.LOCK:
  if len(db.allrows('holdings_v4',u['id'],limit=100))>=100:raise HTTPException(429,'Holding limit reached')
  return db.put('holdings_v4',{**b.model_dump(),'id':db.uid(),'createdAt':db.now()},u['id'])
@router.delete('/holdings/{id}')
def remove_holding(id:str,u=Depends(security.current)):
 with f.LOCK:
  if not db.get('holdings_v4',id,u['id']):raise HTTPException(404,'Holding not found')
  db.remove('holdings_v4',id)
 return {'status':'ok'}
@router.get('/holdings')
def holdings(u=Depends(security.current)):
 rows={(r['metric'],r['source'],r['unit']):r for r in quality.current_rows()};out=[]
 for h in db.allrows('holdings_v4',u['id'],limit=100):
  r=rows.get((h['metric'],h['source'],h['unit']));x={**h,'cost':h['quantity']*h['costPerUnit'],'currentValue':None,'unrealizedPnL':None,'status':'no_current_data'}
  if r:x.update(currentValue=h['quantity']*r['value'],unrealizedPnL=h['quantity']*(r['value']-h['costPerUnit']),observationDate=r['date'],expiresAt=r['expiresAt'],corroboration=r['corroboration'],comparisonExpiresAt=r.get('comparisonExpiresAt'),status='current')
  out.append(x)
 return {'items':out,'asOf':db.now(),'note':'User-entered holdings; source-specific units; no cross-currency totals or realized P&L'}
@router.get('/monitor')
def monitor():
 # Public minimal liveness; no user or source details. Independent observer checks this endpoint.
 h=db.get('monitor_v4','worker');now=quality.clock();enabled=os.getenv('EIP_WORKER','1')=='1';scheduled=(db.get('settings','schedule_v3') or {}).get('enabled',True)
 alive=bool(h and 0<=(now-quality.parse(h['date'])).total_seconds()<60)
 overdue=0; failed=0; missing=0
 required={x.strip() for x in os.getenv('EIP_REQUIRED_LIVE_SOURCES','coinbase,kraken' if os.getenv('EIP_APPROVE_PUBLIC_MARKETS')=='1' else '').split(',') if x.strip()}
 valid={r['source'] for r in quality.current_rows()} if required else set()
 missing=len(required-valid)
 from .worker import PERIOD
 for src in db.allrows('sources'):
  if not registry.enabled(src) or not src.get('connector'):continue
  if src.get('status') not in ('operational','checking') or not src.get('lastUpdated'):failed+=1
  try:
   if not src.get('lastAttempt') or (now-quality.parse(src['lastAttempt'])).total_seconds()>PERIOD[src['frequency']]+120:overdue+=1
  except (ValueError,TypeError,KeyError):overdue+=1
 ok=enabled and scheduled and alive and overdue==0 and failed==0 and missing==0
 return JSONResponse({'status':'ok' if ok else 'degraded','workerAlive':alive,'scheduleEnabled':scheduled,'overdueSources':overdue,'failedSources':failed,'requiredSourcesWithoutQuotes':missing,'checkedAt':db.now()},status_code=200 if ok else 503)
