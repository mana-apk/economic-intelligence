import os,tempfile, pathlib, json, socket,datetime as dt
os.environ['EIP_DATA_DIR']=tempfile.mkdtemp(prefix='eip-tests-');os.environ['EIP_ADMIN_PASSWORD']='test-admin-long-password';os.environ['EIP_WORKER']='0';os.environ['EIP_AI_ENABLED']='0';os.environ.pop('DATABASE_URL',None)
from fastapi.testclient import TestClient
from backend.main import app
from backend import db,security,connectors,worker,registry,reports,ai
import pytest
@pytest.fixture(scope='module')
def client():
 with TestClient(app) as c:yield c
@pytest.fixture(scope='module')
def admin(client):
 return {'Authorization':'Bearer '+client.post('/api/v1/auth/login',json={'username':'admin','password':'test-admin-long-password'}).json()['access_token']}
@pytest.fixture(scope='module')
def viewer(client,admin):
 assert client.post('/api/v1/auth/users',headers=admin,json={'username':'viewer','password':'long-viewer-password','role':'viewer'}).status_code==200
 return {'Authorization':'Bearer '+client.post('/api/v1/auth/login',json={'username':'viewer','password':'long-viewer-password'}).json()['access_token']}
@pytest.fixture(scope='module')
def observations(client):
 # Synthetic test fixtures in an isolated temporary database. Never included in delivered database.
 rows=[connectors.point('iran','inflation','Inflation','تورم','%',v,d,'world-bank') for d,v in [('2024-01-01',20),('2025-01-01',25)]];db.insert_obs(rows);db.insert_obs(rows);return rows

def test_health(client):assert client.get('/api/v1/health').json()['dataMode']=='real_only'
def test_empty_initial(client):assert client.get('/api/v1/markets/gold').json()['items']==[]
def test_login_and_permissions(client,admin,viewer):
 assert client.post('/api/v1/auth/login',json={'username':'admin','password':'bad'}).status_code==401
 assert client.get('/api/v1/sources').status_code==401
 assert client.post('/api/v1/jobs',headers=viewer,json={'type':'collect_all'}).status_code==403
 assert client.get('/api/v1/sources',headers=admin).status_code==200

def test_registry(client,admin):
 r=client.get('/api/v1/sources',headers=admin).json();assert r['total']>=120;assert len(r['items'])==r['total'];assert sum(x['active'] for x in r['items'])==2
 assert client.get('/api/v1/sources?limit=5',headers=admin).json()['nextCursor']=='5'
 x=next(x for x in r['items'] if not x['connector']);assert client.patch('/api/v1/sources/'+x['id'],headers=admin,json={'active':True}).status_code==409

def test_markets_history(client,observations):
 d=client.get('/api/v1/markets/iran').json();assert len(d['items'])==1;assert d['items'][0]['value']==25;assert d['items'][0]['change']==25
 h=client.get('/api/v1/history?category=iran&metric=inflation&days=36500').json()['items'];assert [x['value'] for x in h]==[20,25]
 assert len(db.observations('iran','inflation'))==2
 assert client.get('/api/v1/markets/unknown').status_code==404

def test_all_read_routes(client,admin):
 for cat in ['overview','iran','global','currency','gold','stock','crypto','real-estate','energy','banking','trade','budget','history']:assert client.get('/api/v1/markets/'+cat).status_code==200
 for path in ['news','analysis','calendar','reports','alerts','jobs','sources','chat/history','automation/status']:assert client.get('/api/v1/'+path,headers=admin).status_code==200

def test_ssrf(monkeypatch):
 for url in ['http://example.org','https://user:pass@example.org','https://example.org:8443']:
  with pytest.raises(ValueError):security.url_parts(url)
 for ip in ['127.0.0.1','169.254.169.254','10.0.0.1','::1','::ffff:127.0.0.1']:
  monkeypatch.setattr(socket,'getaddrinfo',lambda *a,ip=ip,**k:[(0,0,0,'',(ip,443))])
  with pytest.raises(ValueError):security.resolve_public('bad.example')

def test_worldbank_adapter(monkeypatch):
 monkeypatch.setattr(security,'fetch',lambda *a,**k:json.dumps([{'total':2},[{'date':'2024','value':2.5},{'date':'2023','value':None}]]).encode())
 rows,news,err=connectors.worldbank('world-bank');assert len(rows)==len(connectors.WB);assert not news and not err;assert all(r['published'] is None for r in rows)

def test_ecb_adapter(monkeypatch):
 monkeypatch.setattr(security,'fetch',lambda *a,**k:b'TIME_PERIOD,OBS_VALUE\n2026-01-02,1.1\n');assert connectors.ecb('ecb')[0][0]['value']==1.1

def test_rss_and_json(monkeypatch):
 monkeypatch.setattr(security,'fetch',lambda *a,**k:b'<rss><channel><item><title>Test headline</title><pubDate>Fri, 02 Jan 2026 10:00:00 GMT</pubDate></item></channel></rss>');assert connectors.rss({'id':'test','name':'Test','endpoint':'https://example.org'})[1][0]['title']=='Test headline'
 monkeypatch.setattr(security,'fetch',lambda *a,**k:json.dumps({'items':[dict(category='iran',metric='test',en='Test',fa='تست',unit='index',value=1,date='2026-01-01')]}).encode());assert connectors.generic({'id':'test','endpoint':'https://example.org'})[0][0]['value']==1

def test_job_failure_retry_and_dedup(client,admin,monkeypatch):
 counts={};monkeypatch.setattr(worker.time,'sleep',lambda _:None)
 def mock(s):
  counts[s['id']]=counts.get(s['id'],0)+1
  if s['id']=='ecb':raise ValueError('test failure')
  return [],[],[]
 monkeypatch.setitem(connectors.CONNECTORS,'worldbank',mock);monkeypatch.setitem(connectors.CONNECTORS,'ecb',mock)
 j=client.post('/api/v1/jobs',headers=admin,json={'type':'collect_all'}).json();assert client.post('/api/v1/jobs',headers=admin,json={'type':'collect_all'}).json()['id']==j['id'];worker.process(j);res=db.get('jobs',j['id']);assert res['status']=='partial';assert res['progress']==100;assert counts['ecb']==2
 retry=client.post('/api/v1/jobs/'+j['id']+'/retry',headers=admin,json={}).json();assert retry['sourceIds']==['ecb'];assert client.post('/api/v1/jobs/'+retry['id']+'/cancel',headers=admin,json={}).json()['status']=='cancelled'

def test_schedule(client,admin):
 assert client.post('/api/v1/automation/schedule',headers=admin,json={'frequency':'weekly','enabled':False}).status_code==200
 assert db.get('settings','schedule')['enabled'] is False

def test_alerts_and_chat(client,admin,observations):
 r=client.post('/api/v1/alerts',headers=admin,json={'metric':'inflation','threshold':23,'operator':'gt'}).json();assert r['status']=='triggered'
 x=client.post('/api/v1/chat',headers=admin,json={'message':'inflation','model':'OpenAI'}).json();assert '25' in x['content'] and x['sources'] and x['mode']=='deterministic'
 assert client.post('/api/v1/chat',headers=admin,json={'message':'unmatched query','model':'Local'}).json()['uncertainty']=='insufficient_data'

@pytest.mark.parametrize('fmt,magic',[('PDF',b'%PDF'),('CSV',b'\xef\xbb\xbf'),('XLSX',b'PK'),('JSON',b'{')])
def test_reports(client,admin,viewer,observations,fmt,magic):
 x=client.post('/api/v1/reports',headers=admin,json={'from':'2020-01-01','to':'2026-01-01','category':'iran','format':fmt,'metrics':[],'sources':[]});assert x.status_code==202;id=x.json()['id'];assert db.get('reports',id)['status']=='ready'
 assert client.get('/api/v1/reports/'+id+'/download',headers=viewer).status_code==404
 link=client.get('/api/v1/reports/'+id+'/download',headers=admin).json()['url'];r=client.get(link);assert r.status_code==200 and r.content.startswith(magic)

def test_logout(client,viewer):
 assert client.post('/api/v1/auth/logout',headers=viewer).status_code==200;assert client.get('/api/v1/reports',headers=viewer).status_code==401
