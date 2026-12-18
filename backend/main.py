import os,time,datetime as dt,math,threading,collections,hashlib,secrets,re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from fastapi import FastAPI,APIRouter,HTTPException,Depends,Query,BackgroundTasks,Request
from fastapi.responses import FileResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel,Field,ConfigDict
from . import db,registry,security,worker,reports,ai,connectors
@asynccontextmanager
async def lifespan(app):
 db.init();security.bootstrap();registry.seed();thread=None
 if os.getenv('EIP_WORKER','1')=='1':thread=worker.start()
 yield
 if thread:worker.STOP.set();thread.join(timeout=2)
app=FastAPI(title='Economic Intelligence Platform',version='0.2.0',lifespan=lifespan)
origins=[x.strip() for x in os.getenv('EIP_CORS_ORIGINS','https://localhost').split(',') if x.strip() and x.strip()!='*']
app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=['GET','POST','PATCH'],allow_headers=['Content-Type','Authorization'],allow_credentials=False)
rate={}; rate_lock=threading.Lock()
@app.middleware('http')
async def guard(req:Request,call_next):
 if req.url.path.startswith('/api/'):
  key=(req.client.host if req.client else 'unknown',req.url.path.endswith('/auth/login')); now=time.monotonic(); maxreq=10 if key[1] else 240
  with rate_lock:
   if len(rate)>10000:rate.clear()
   queue=rate.setdefault(key,collections.deque());
   while queue and queue[0]<now-60:queue.popleft()
   if len(queue)>=maxreq:return JSONResponse({'detail':'Rate limited'},429,headers={'Retry-After':'60'})
   queue.append(now)
  try:
   if int(req.headers.get('content-length','0'))>1_000_000:return JSONResponse({'detail':'Payload too large'},413)
  except ValueError:return JSONResponse({'detail':'Invalid length'},400)
 r=await call_next(req);r.headers['X-Content-Type-Options']='nosniff';r.headers['Referrer-Policy']='no-referrer';r.headers['X-Frame-Options']='DENY'
 if req.url.path.startswith('/api/'):r.headers['Cache-Control']='no-store'
 return r
api=APIRouter(prefix='/api/v1'); CATS={'overview','iran','global','currency','gold','stock','crypto','real-estate','energy','banking','trade','budget','history'}
class Model(BaseModel):model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
class Login(Model):username:str=Field(max_length=128);password:str=Field(max_length=256)
class NewUser(Login):role:Literal['admin','viewer']='viewer'
class Source(Model):name:str=Field(min_length=1,max_length=150);url:str=Field(max_length=2000);access:Literal['API','RSS'];frequency:Literal['hourly','daily','weekly']='daily';active:bool=False
class SourcePatch(Model):active:bool;frequency:Literal['hourly','daily','weekly']|None=None
class Job(Model):type:Literal['collect_all']='collect_all'
class Schedule(Model):frequency:Literal['hourly','daily','weekly'];enabled:bool=True
class Report(Model):from_:dt.date=Field(alias='from');to:dt.date;category:str;format:Literal['PDF','CSV','XLSX','JSON'];metrics:list[str]=Field(default_factory=list,max_length=100);sources:list[str]=Field(default_factory=list,max_length=150)
class Alert(Model):metric:str=Field(min_length=1,max_length=100);operator:Literal['gt','lt'];threshold:float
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
 return {'status':'ok','version':'0.2.0','dataMode':'real_only','adminConfigured':bool(db.allrows('users'))}
@api.post('/auth/login')
def login(body:Login):
 u=db.get('users',body.username)
 if not u or not security.verify(body.password,u['password']):raise HTTPException(401,'Invalid credentials')
 return {'access_token':security.issue(u),'token_type':'bearer','expires_in':3600,'role':u['role']}
@api.post('/auth/logout')
def logout(u=Depends(security.current)):db.remove('sessions',u['session']);return {'status':'ok'}
@api.post('/auth/users')
def create_user(body:NewUser,u=Depends(security.admin)):
 if len(body.password)<12 or not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',body.username):raise HTTPException(422,'Invalid username or password (minimum 12 characters)')
 if db.get('users',body.username):raise HTTPException(409,'User exists')
 db.put('users',{'id':body.username,'role':body.role,'password':security.password_hash(body.password)});return {'id':body.username,'role':body.role}
@api.get('/markets/{category}')
def market(category:str):
 if category not in CATS:raise HTTPException(404,'Unknown category')
 groups={}
 for r in db.observations(category):groups.setdefault((r['category'],r['metric'],r['source']),[]).append(r)
 items=[]
 for (_,m,s),rs in groups.items():
  a=rs[0]; prev=rs[1]['value'] if len(rs)>1 else None; change=100*(a['value']-prev)/abs(prev) if prev not in (0,None) else 0
  items.append(dict(id=m,en=a['en'],fa=a['fa'],unit=a['unit'],value=a['value'],change=change,changeAvailable=prev not in (0,None),source=s,category=a['category'],observationDate=a['date'],received=a['received'],published=a['published'],stale=(dt.date.today()-dt.date.fromisoformat(a['date'])).days>(7 if s in ('ecb','coingecko') else 400),validation=a['validation']))
 return {'items':items,'asOf':max((x['received'] for x in items),default=None),'public':True,'dataMode':'real_only'}
@api.get('/history')
def history(category:str,metric:str,days:int=Query(30,ge=1,le=36500),source:str|None=None,start:dt.date|None=None,end:dt.date|None=None):
 rs=db.observations(category,metric,start=start.isoformat() if start else (dt.date.today()-dt.timedelta(days=days)).isoformat(),end=end.isoformat() if end else None,sources=[source] if source else None)
 # Never mix sources for a single plotted series.
 if rs:rs=[r for r in rs if r['source']==rs[0]['source'] and r['category']==rs[0]['category']]
 return {'items':[dict(date=r['date']+'T00:00:00Z',value=r['value'],source=r['source'],unit=r['unit']) for r in reversed(rs)]}
@api.get('/news')
def news(p=Depends(pagination)):return page(db.allrows('news'),**p)
@api.get('/calendar')
def calendar(p=Depends(pagination)):return page(db.allrows('calendar'),**p)
@api.get('/analysis')
def analysis(p=Depends(pagination)):return page(ai.analyses(),**p)
@api.get('/sources')
def sources(p=Depends(pagination),u=Depends(security.current)):return page(db.allrows('sources'),**p)
@api.post('/sources')
def add_source(body:Source,u=Depends(security.admin)):
 try:security.url_parts(body.url)
 except Exception:raise HTTPException(422,'Public HTTPS URL required')
 return db.put('sources',dict(id=db.uid(),name=body.name,url=body.url,endpoint=body.url,category='news' if body.access=='RSS' else 'custom',access=body.access,frequency=body.frequency,active=body.active,status='untested',credibility='user_defined',keyRequired=False,connector='rss' if body.access=='RSS' else 'json',terms='Admin is responsible for permission; RSS metadata only',cost='unknown',rateLimit='unknown'))
@api.patch('/sources/{id}')
def patch_source(id:str,body:SourcePatch,u=Depends(security.admin)):
 s=find('sources',id)
 if body.active and not s.get('connector'):raise HTTPException(409,'Connector not implemented; source cannot be enabled')
 s['active']=body.active
 if body.frequency:s['frequency']=body.frequency
 return db.put('sources',s)
@api.get('/jobs')
def jobs(p=Depends(pagination),u=Depends(security.current)):return page(db.allrows('jobs'),**p)
@api.post('/jobs',status_code=202)
def job(body:Job,u=Depends(security.admin)):return worker.enqueue()
@api.post('/jobs/{id}/cancel')
def cancel(id:str,u=Depends(security.admin)):
 find('jobs',id);return worker.cancel(id)
@api.post('/jobs/{id}/retry',status_code=202)
def retry(id:str,u=Depends(security.admin)):
 j=find('jobs',id);ids=[r['source'] for r in j['results'] if r['status']!='operational'];return worker.enqueue(ids or j['sourceIds'],'retry')
@api.post('/automation/schedule')
def schedule(body:Schedule,u=Depends(security.admin)):
 for s in db.allrows('sources'):
  if s.get('connector'):s['frequency']=body.frequency;db.put('sources',s)
 db.put('settings',{'id':'schedule','enabled':body.enabled,'frequency':body.frequency});return {'status':'ok'}
@api.get('/automation/status')
def status(u=Depends(security.current)):
 return {'schedule':db.get('settings','schedule'),'sources':len(db.allrows('sources')),'jobs':db.allrows('jobs')[:10]}
@api.get('/reports')
def list_reports(p=Depends(pagination),u=Depends(security.current)):return page(db.allrows('reports',u['id']),**p)
@api.post('/reports',status_code=202)
def create_report(body:Report,bg:BackgroundTasks,u=Depends(security.current)):
 if body.from_>body.to or body.category not in CATS:raise HTTPException(422,'Invalid date range or category')
 r=db.put('reports',{**body.model_dump(mode='json',by_alias=True),'id':db.uid(),'owner':u['id'],'status':'queued','createdAt':db.now()},u['id']);bg.add_task(reports.generate_safe,r);return r
@api.get('/reports/{id}/download')
def download(id:str,req:Request,u=Depends(security.current)):
 r=find('reports',id,u['id'])
 if r['status']!='ready':raise HTTPException(409,'Report not ready')
 token=secrets.token_urlsafe(32);db.put('downloads',{'id':hashlib.sha256(token.encode()).hexdigest(),'report':id,'expires':time.time()+120},u['id']);base=os.getenv('PUBLIC_BASE_URL','').rstrip('/') or str(req.base_url).rstrip('/')
 return {'url':base+'/api/v1/files/'+token}
@api.get('/files/{token}')
def file(token:str):
 key=hashlib.sha256(token.encode()).hexdigest();d=find('downloads',key)
 if d['expires']<time.time():raise HTTPException(410,'Link expired')
 r=find('reports',d['report']);path=db.DATA/'reports'/(r['id']+'.'+r['format'].lower());return FileResponse(path,filename=path.name)
@api.get('/alerts')
def alerts(p=Depends(pagination),u=Depends(security.current)):return page(db.allrows('alerts',u['id']),**p)
@api.post('/alerts')
def alert(body:Alert,u=Depends(security.current)):
 a=db.put('alerts',dict(**body.model_dump(),id=db.uid(),owner=u['id'],status='no_data'),u['id']);worker.evaluate_alerts();return db.get('alerts',a['id'])
@api.get('/chat/history')
def chat_history(p=Depends(pagination),u=Depends(security.current)):return page(list(reversed(db.allrows('chat',u['id']))),**p)
@api.post('/chat')
def chat(body:Chat,u=Depends(security.current)):
 db.put('chat',dict(id=db.uid(),role='user',content=body.message,date=db.now()),u['id']);a=dict(id=db.uid(),role='assistant',**ai.answer(body.message,body.model));return db.put('chat',a,u['id'])
app.include_router(api)
@app.get('/health',include_in_schema=False)
def health_root():return health()
if (db.ROOT/'dist').is_dir():app.mount('/',StaticFiles(directory=db.ROOT/'dist',html=True),name='frontend')
