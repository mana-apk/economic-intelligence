import os,time,datetime as dt,math,threading,collections,hashlib,secrets,re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from fastapi import FastAPI,APIRouter,HTTPException,Depends,Query,BackgroundTasks,Request
from fastapi.responses import FileResponse,JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from urllib.parse import urlsplit
from pydantic import BaseModel,Field,ConfigDict
from . import db,registry,security,worker,reports,ai,connectors,quality
@asynccontextmanager
async def lifespan(app):
 db.init();lock=db.acquire_instance();thread=None;research=None
 try:
  security.bootstrap();registry.seed()
  if os.getenv('EIP_WORKER','1')=='1':
   from . import research_worker
   thread=worker.start();research=research_worker.start()
  yield
 finally:
  if research:research_worker.STOP.set();research.join()
  if thread:worker.STOP.set();thread.join()
  lock.close()
app=FastAPI(title='Economic Intelligence Platform',version='0.6.0',lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
@app.exception_handler(RequestValidationError)
async def validation_error(req,exc):
 return JSONResponse({'detail':'Invalid request fields'},status_code=422,headers={'Cache-Control':'no-store'})
# Same-origin only; no cross-origin credential flow.
if security.production():
 origin=urlsplit(os.environ.get('EIP_PUBLIC_ORIGIN',''));hosts=[origin.hostname] if origin.hostname else []
 app.add_middleware(TrustedHostMiddleware,allowed_hosts=hosts)
rate={}; rate_lock=threading.Lock()
@app.middleware('http')
async def guard(req:Request,call_next):
 if req.url.path.startswith('/api/'):
  key=(req.client.host if req.client else 'unknown',req.url.path.endswith('/auth/login')); now=time.monotonic(); maxreq=10 if key[1] else 240
  with rate_lock:
   if len(rate)>10000:
    for k in list(rate):
     if not rate[k] or rate[k][-1]<now-60:del rate[k]
    if len(rate)>10000 and key not in rate:return JSONResponse({'detail':'Rate limited'},429,headers={'Cache-Control':'no-store','Retry-After':'60'})
   queue=rate.setdefault(key,collections.deque());
   while queue and queue[0]<now-60:queue.popleft()
   if len(queue)>=maxreq:return JSONResponse({'detail':'Rate limited'},429,headers={'Retry-After':'60'})
   queue.append(now)
  try:
   if int(req.headers.get('content-length','0'))>1_000_000:return JSONResponse({'detail':'Payload too large'},413)
  except ValueError:return JSONResponse({'detail':'Invalid length'},400)
 if req.url.path.startswith('/api/') and req.method in ('POST','PATCH'):
  # ASGI server/proxy also cap request body; reject chunked/no length instead of unbounded buffering.
  if req.headers.get('transfer-encoding') or req.headers.get('content-length') is None:return JSONResponse({'detail':'Content-Length required'},411,headers={'Cache-Control':'no-store'})
 r=await call_next(req);r.headers['X-Content-Type-Options']='nosniff';r.headers['Referrer-Policy']='no-referrer';r.headers['X-Frame-Options']='DENY';r.headers['Permissions-Policy']='camera=(), microphone=(), geolocation=()';r.headers['Cross-Origin-Opener-Policy']='same-origin';r.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
 if security.production():r.headers['Strict-Transport-Security']='max-age=31536000'
 r.headers['Cache-Control']='no-store'
 if req.url.path.startswith('/api/'):r.headers['Cache-Control']='no-store'
 return r
api=APIRouter(prefix='/api/v1'); CATS={'overview','iran','global','currency','gold','stock','crypto','real-estate','energy','banking','trade','budget','history'}
class Model(BaseModel):model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
class Login(Model):username:str=Field(min_length=1,max_length=128);password:str=Field(min_length=1,max_length=256);otp:str|None=Field(default=None,max_length=6)
class NewUser(Login):role:Literal['viewer']='viewer'
class Source(Model):name:str=Field(min_length=1,max_length=150);url:str=Field(max_length=2000);access:Literal['API','RSS'];frequency:Literal['hourly','daily','weekly']='daily';active:bool=False
class SourcePatch(Model):active:bool;frequency:Literal['hourly','daily','weekly']|None=None
class Job(Model):
 type:Literal['collect_all','collect_selected']='collect_all'
 sourceIds:list[str]=Field(default_factory=list,max_length=20)
class Schedule(Model):enabled:bool=True
class SourcePause(Model):paused:bool
class Report(Model):from_:dt.date=Field(alias='from');to:dt.date;category:str;format:Literal['PDF','CSV','XLSX','JSON'];metrics:list[str]=Field(default_factory=list,max_length=100);sources:list[str]=Field(default_factory=list,max_length=150)
class Alert(Model):metric:str=Field(min_length=1,max_length=100);source:str=Field(min_length=1,max_length=128);unit:str=Field(min_length=1,max_length=50);operator:Literal['gt','lt'];threshold:float
class Chat(Model):message:str=Field(min_length=1,max_length=3000);model:Literal['OpenAI','Gemini','Claude','DeepSeek','Local']='Local'
def page(rows,cursor:int=0,limit:int=200,q:str='',sort:str=''):
 if q:rows=[r for r in rows if q.casefold() in str(r).casefold()]
 if sort=='name':rows=sorted(rows,key=lambda r:r.get('name',''))
 return {'items':rows[cursor:cursor+limit],'nextCursor':str(cursor+limit) if cursor+limit<len(rows) else None,'total':len(rows)}
def pagination(cursor:int=Query(0,ge=0),limit:int=Query(200,ge=1,le=500),q:str=Query('',max_length=200),sort:str=''):return dict(cursor=cursor,limit=limit,q=q,sort=sort)
def find(kind,id,owner=None):
 row=db.get(kind,id,owner)
 if not row:raise HTTPException(404,'Not found')
 return row
@api.get('/health')
def health():
 with db.engine.connect() as c:c.exec_driver_sql('SELECT 1')
 return {'status':'ok','version':'0.6.0','dataMode':'strict_real_only','marketMaxAgeSeconds':300,'adminConfigured':bool(db.allrows('users'))}
@api.post('/auth/login')
def login(body:Login):
 with security.AUTH_LOCK:
  u=security.authenticate(body.username,body.password,body.otp)
  return {'access_token':security.issue(u),'token_type':'bearer','expires_in':security.SESSION_TTL,'role':u['role']}
@api.post('/auth/logout')
def logout(u=Depends(security.current)):db.remove('sessions_v3',u['session']);return {'status':'ok'}
@api.post('/auth/users')
def create_user(body:NewUser,u=Depends(security.admin)):
 if len(body.password)<16 or not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',body.username):raise HTTPException(422,'Invalid username or password (minimum 16 characters)')
 if db.get('users',body.username):raise HTTPException(409,'User exists')
 db.put('users',{'id':body.username,'role':body.role,'password':security.password_hash(body.password)});db.audit('create_user',u['id'],{'username':body.username});return {'id':body.username,'role':body.role}
def market_item(r,archived=False):
 period_type='year' if r['source']=='world-bank' else ('month' if (r['source']=='bls' or (r['source']=='fred' and r['metric'] in {'us-cpi','us-unemployment','us-fed-funds'})) else ('day' if r['source'] in quality.ARCHIVE_SOURCES else 'instant'))
 return dict(id=r['metric'],en=r['en'],fa=r['fa'],unit=r['unit'],value=r['value'],source=r['source'],sourceUrl=quality.SOURCE_URLS[r['source']],category=r['category'],observationDate=r['date'],periodType=period_type,periodLabel=r['date'][:4] if period_type=='year' else r['date'][:7] if period_type=='month' else r['date'],received=r['received'],published=r['published'],expiresAt=r.get('expiresAt'),historical=archived,validation=r['validation'],evidenceHash=r['evidence_hash'],evidenceUrl=r['evidence_url'],corroboration=r.get('corroboration'),comparisonExpiresAt=r.get('comparisonExpiresAt'))
@api.get('/markets/{category}',dependencies=[Depends(security.data_access)])
def market(category:str):
 if category not in CATS:raise HTTPException(404,'Unknown category')
 items=[market_item(r) for r in quality.current_rows(category)]
 return {'items':items,'asOf':db.now(),'dataMode':'strict_real_only','maxAgeSeconds':300}
@api.get('/archive/{category}',dependencies=[Depends(security.data_access)])
def archive(category:str):
 if category not in CATS:raise HTTPException(404,'Unknown category')
 return {'items':[market_item(r,True) for r in quality.archive_rows(category)],'historical':True}
@api.get('/history',dependencies=[Depends(security.data_access)])
def history(category:str,metric:str,source:str,days:int=Query(30,ge=1,le=36500),start:dt.date|None=None,end:dt.date|None=None):
 if category not in CATS or source not in quality.SOURCE_URLS:raise HTTPException(422,'Unknown series')
 if (start and end and start>end) or (end and end>quality.clock().date()) or (start and start>quality.clock().date()):raise HTTPException(422,'Invalid dates')
 if not registry.approved(db.get('sources',source) or {}):raise HTTPException(403,'Source approval required')
 rs=db.observations(category,metric,start=start.isoformat() if start else (quality.clock().date()-dt.timedelta(days=days)).isoformat(),end=end.isoformat() if end else None,sources=[source],limit=10001)
 if len(rs)>10000:raise HTTPException(422,'Select a shorter interval')
 if rs and len({(r['category'],r['unit']) for r in rs})>1:raise HTTPException(409,'Ambiguous series')
 return {'historical':True,'items':[dict(date=r['date'],value=r['value'],source=r['source'],unit=r['unit'],evidenceHash=r['evidence_hash']) for r in reversed(rs)]}
@api.get('/news',dependencies=[Depends(security.data_access)])
def news(p=Depends(pagination)):return {**page(quality.feed('fed-news','news'),**p),'asOf':db.now()}
@api.get('/calendar',dependencies=[Depends(security.data_access)])
def calendar(p=Depends(pagination)):return {**page(quality.feed('bls-calendar','calendar'),**p),'asOf':db.now()}
@api.get('/analysis',dependencies=[Depends(security.data_access)])
def analysis(p=Depends(pagination)):return page([],**p)
@api.get('/data-quality',dependencies=[Depends(security.data_access)])
def data_quality():
 active=[s for s in db.allrows('sources') if s.get('connector')]
 rows,conflicts=quality.current_rows(include_conflicts=True);valid=quality.current_rows()
 return {'checkedAt':db.now(),'marketMaxAgeSeconds':300,'currentQuotes':len(valid),'comparedQuotes':sum(r['corroboration']=='compared' for r in valid),'singleSourceQuotes':sum(r['corroboration']=='single_source' for r in valid),'strictCorroboration':quality.strict_mode(),'conflicts':[{'metric':m,'unit':u} for m,u in conflicts],'sources':[{**{k:s.get(k) for k in ('id','name','url','active','status','frequency','lastUpdated','lastAttempt','errors')},'active':registry.enabled(s),'currentQuotes':sum(r['source']==s['id'] for r in valid) if s['id'] in quality.MARKET_SOURCES else None} for s in active]}
@api.get('/sources')
def sources(p=Depends(pagination),u=Depends(security.current)):return page([{**s,'active':registry.enabled(s)} for s in db.allrows('sources') if s.get('connector')],**p)
@api.post('/sources')
def add_source(body:Source,u=Depends(security.admin)):
 raise HTTPException(409,'New feeds require a reviewed connector and deployment approval')
@api.patch('/sources/{id}')
def patch_source(id:str,body:SourcePatch,u=Depends(security.admin)):
 raise HTTPException(409,'Source configuration is deployment-controlled')
@api.get('/jobs')
def jobs(p=Depends(pagination),u=Depends(security.current)):return page(db.allrows('jobs_v3'),**p)
@api.post('/jobs',status_code=202)
def job(body:Job,u=Depends(security.admin)):
 ids=None
 if body.type=='collect_selected':
  allowed={s['id'] for s in db.allrows('sources') if registry.enabled(s)}
  if not body.sourceIds or not set(body.sourceIds)<=allowed:raise HTTPException(422,'Select approved active sources')
  ids=sorted(set(body.sourceIds))
 elif body.sourceIds:raise HTTPException(422,'Unexpected source selection')
 db.audit('collect',u['id'],{'sourceIds':ids})
 try:return worker.enqueue(ids)
 except ValueError:raise HTTPException(429,'Job queue full')
@api.post('/jobs/{id}/cancel')
def cancel(id:str,u=Depends(security.admin)):
 find('jobs_v3',id);db.audit('cancel_job',u['id'],{'id':id});return worker.cancel(id)
@api.post('/jobs/{id}/retry',status_code=202)
def retry(id:str,u=Depends(security.admin)):
 j=find('jobs_v3',id)
 if j['status'] in worker.ACTIVE:raise HTTPException(409,'Job still active')
 ids=sorted({r['source'] for r in j['results'] if r['status'] in ('error','partial','unavailable')})
 if not ids:raise HTTPException(409,'No failed sources to retry')
 try:return worker.enqueue(ids,'retry')
 except ValueError:raise HTTPException(429,'Job queue full')
@api.post('/automation/schedule')
def schedule(body:Schedule,u=Depends(security.admin)):
 db.put('settings',{'id':'schedule_v3','enabled':body.enabled,'frequency':'source_specific'});db.audit('schedule',u['id'],{'enabled':body.enabled});return {'status':'ok'}
@api.post('/automation/sources/{id}/pause')
def pause_source(id:str,body:SourcePause,u=Depends(security.admin)):
 s=db.get('sources',id)
 if not s or not s.get('connector') or not registry.approved(s):raise HTTPException(422,'Approved connector required')
 # Resume cannot reuse an old successful observation; force a new source check.
 with worker.LOCK:
  s=db.get('sources',id)
  if not body.paused and s.get('status')=='checking':raise HTTPException(409,'Wait for in-flight source check to finish')
  db.put('source_pause_v5',{'id':id,'paused':body.paused})
  if not body.paused:
   s.update(status='untested');db.put('sources',s)
 db.audit('source_pause',u['id'],{'source':id,'paused':body.paused});return {'status':'ok','paused':body.paused}
@api.get('/automation/status')
def status(u=Depends(security.current)):
 return {'schedule':db.get('settings','schedule_v3'),'role':u['role'],'sources':[{**{k:s.get(k) for k in ('id','name','status','frequency','keyRequired','lastAttempt','lastUpdated','errors')},'active':registry.enabled(s),'approved':registry.approved(s),'paused':(db.get('source_pause_v5',s['id']) or {}).get('paused',False)} for s in db.allrows('sources') if s.get('connector')],'jobs':db.allrows('jobs_v3',limit=20),'worker':db.get('monitor_v4','worker')}
@api.get('/reports')
def list_reports(p=Depends(pagination),u=Depends(security.current)):return page(db.allrows('reports_v3',u['id']),**p)
@api.post('/reports',status_code=202)
def create_report(body:Report,bg:BackgroundTasks,u=Depends(security.current)):
 if body.from_>body.to or body.to>quality.clock().date() or body.category not in CATS:raise HTTPException(422,'Invalid date range or category')
 if len(db.allrows('reports_v3',u['id'],limit=100))>=100:raise HTTPException(429,'Report quota reached')
 r=db.put('reports_v3',{**body.model_dump(mode='json',by_alias=True),'id':db.uid(),'owner':u['id'],'status':'queued','createdAt':db.now()},u['id']);bg.add_task(reports.generate_safe,r);return r
@api.get('/reports/{id}/download')
def download(id:str,u=Depends(security.current)):
 r=find('reports_v3',id,u['id'])
 if r['status']!='ready':raise HTTPException(409,'Report not ready')
 path=db.DATA/'reports_v3'/(r['id']+'.'+r['format'].lower())
 if not path.is_file():raise HTTPException(410,'Report file unavailable')
 db.audit('download_report',u['id'],{'id':id});return FileResponse(path,filename=path.name,media_type='application/octet-stream')
@api.get('/alerts')
def alerts(p=Depends(pagination),u=Depends(security.current)):
 worker.evaluate_alerts();return page(db.allrows('alerts_v3',u['id']),**p)
@api.post('/alerts')
def alert(body:Alert,u=Depends(security.current)):
 if not any((r['metric'],r['source'],r['unit'])==(body.metric,body.source,body.unit) for r in quality.current_rows()):raise HTTPException(422,'Select a current valid series')
 a=db.put('alerts_v3',dict(**body.model_dump(),id=db.uid(),owner=u['id'],status='no_data'),u['id']);worker.evaluate_alerts();return db.get('alerts_v3',a['id'])
@api.get('/chat/history')
def chat_history(p=Depends(pagination),u=Depends(security.current)):return page([],**p)
@api.post('/chat')
def chat(body:Chat,u=Depends(security.current)):
 return dict(id=db.uid(),role='assistant',**ai.answer(body.message,body.model))
@api.get('/audit')
def audit(p=Depends(pagination),u=Depends(security.admin)):return page(db.allrows('audit_v3'),**p)
app.include_router(api)
from .finance_api import router as finance_router
app.include_router(finance_router)
@app.get('/health',include_in_schema=False)
def health_root():return health()
if (db.ROOT/'dist').is_dir():app.mount('/',StaticFiles(directory=db.ROOT/'dist',html=True),name='frontend')
