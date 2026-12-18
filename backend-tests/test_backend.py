"""Synthetic fixtures isolated in temporary database; never live data."""
import os,tempfile,json,socket,datetime as dt,hashlib,hmac,base64,struct,time
os.environ.update(EIP_DATA_DIR=tempfile.mkdtemp(prefix='eip-v3-test-'),EIP_ADMIN_PASSWORD='test-admin-long-password',EIP_WORKER='0',EIP_PRODUCTION='0',EIP_APPROVE_COINBASE='1',EIP_APPROVE_COINGECKO='1',COINGECKO_API_KEY='fixture-key',EIP_PRIVATE_DATA='0')
os.environ.pop('DATABASE_URL',None);os.environ.pop('EIP_ADMIN_TOTP_SECRET',None)
from fastapi.testclient import TestClient
from backend.main import app
from backend import db,security,connectors,worker,quality
import pytest
@pytest.fixture(scope='module')
def client():
 with TestClient(app) as c:yield c
@pytest.fixture(scope='module')
def admin(client):
 r=client.post('/api/v1/auth/login',json={'username':'admin','password':'test-admin-long-password'});assert r.status_code==200,r.text
 return {'Authorization':'Bearer '+r.json()['access_token']}
@pytest.fixture(scope='module')
def viewer(client,admin):
 assert client.post('/api/v1/auth/users',headers=admin,json={'username':'viewer','password':'long-viewer-password','role':'viewer'}).status_code==200
 return {'Authorization':'Bearer '+client.post('/api/v1/auth/login',json={'username':'viewer','password':'long-viewer-password'}).json()['access_token']}
def status(source,state='operational'):
 s=db.get('sources',source);s.update(active=True,status=state,lastUpdated=db.now());db.put('sources',s)
def quote(value=100,source='coinbase',when=None,unit='USD'):
 host={'coinbase':'api.exchange.coinbase.com','coingecko':'api.coingecko.com'}[source];connectors._evidence.set(('a'*64,'https://'+host+'/fixture'))
 return connectors.point('crypto','btc','BTC','آزمایشی',unit,value,quality.stamp(when or quality.clock()),source)
def test_health(client):
 r=client.get('/api/v1/health');assert r.json()['dataMode']=='strict_real_only';assert r.headers['Cache-Control']=='no-store';assert "frame-ancestors 'none'" in r.headers['Content-Security-Policy']
def test_empty_initial(client):assert client.get('/api/v1/markets/overview').json()['items']==[]
def test_login_permissions(client,admin,viewer):
 assert client.post('/api/v1/auth/login',json={'username':'admin','password':'bad'}).status_code==401
 assert client.get('/api/v1/sources').status_code==401
 assert client.post('/api/v1/jobs',headers=viewer,json={'type':'collect_all'}).status_code==403
 assert client.get('/api/v1/sources',headers=admin).status_code==200
 assert db.get('sessions_v3',admin['Authorization'].split()[1]) is None
 assert db.get('sessions_v3',hashlib.sha256(admin['Authorization'].split()[1].encode()).hexdigest())
def test_private_data(client,admin,monkeypatch):
 monkeypatch.setenv('EIP_PRIVATE_DATA','1');assert client.get('/api/v1/markets/overview').status_code==401;assert client.get('/api/v1/markets/overview',headers=admin).status_code==200
@pytest.mark.parametrize('bad',[float('nan'),float('inf'),0,-1,True])
def test_bad_price(bad):
 with pytest.raises(ValueError):quote(bad)
@pytest.mark.parametrize('delta',[-301,1])
def test_bad_timestamp(delta):
 with pytest.raises(ValueError):quote(when=quality.clock()+dt.timedelta(seconds=delta))
def test_wrong_unit():
 with pytest.raises(ValueError):quote(unit='TOMAN')
def test_freshness_conflicts(client,monkeypatch):
 t=quality.clock();db.insert_obs([quote(when=t)]);status('coinbase');x=client.get('/api/v1/markets/crypto').json()['items'];assert len(x)==1 and x[0]['value']==100 and not x[0]['historical'];assert quality.parse(x[0]['expiresAt'])==t+dt.timedelta(seconds=300)
 with pytest.raises(ValueError):db.insert_obs([quote(101,when=t)])
 with pytest.raises(ValueError):db.insert_obs([quote(99,when=t-dt.timedelta(seconds=1))])
 db.insert_obs([quote(100,when=t)]);db.insert_obs([quote(120,source='coingecko')]);status('coingecko');assert not client.get('/api/v1/markets/crypto').json()['items'];assert client.get('/api/v1/data-quality').json()['conflicts']==[{'metric':'btc','unit':'USD'}]
 status('coingecko','error');assert len(quality.current_rows('crypto'))==1;status('coinbase','error');assert not quality.current_rows('crypto');status('coinbase');monkeypatch.setattr(quality,'clock',lambda:t+dt.timedelta(seconds=301));assert not quality.current_rows('crypto');assert len(client.get('/api/v1/history?category=crypto&metric=btc&source=coinbase').json()['items'])==1;status('coinbase','error')
def test_archive(client):
 connectors._evidence.set(('b'*64,'https://api.worldbank.org/v2/fixture'));r=connectors.point('iran','inflation','Inflation','تورم','%',20,'2024-01-01','world-bank');db.insert_obs([r]);db.insert_obs([r]);assert not client.get('/api/v1/markets/iran').json()['items'];a=client.get('/api/v1/archive/iran').json()['items'];assert len(a)==1 and a[0]['historical'] and a[0]['published'] is None
@pytest.mark.parametrize('fmt,magic',[('PDF',b'%PDF'),('CSV',b'\xef\xbb\xbf'),('XLSX',b'PK'),('JSON',b'{')])
def test_reports(client,admin,viewer,fmt,magic):
 x=client.post('/api/v1/reports',headers=admin,json={'from':'2020-01-01','to':'2025-01-01','category':'iran','format':fmt});assert x.status_code==202,x.text;id=x.json()['id'];assert db.get('reports_v3',id)['status']=='ready';assert client.get('/api/v1/reports/'+id+'/download',headers=viewer).status_code==404;r=client.get('/api/v1/reports/'+id+'/download',headers=admin);assert r.status_code==200 and r.content.startswith(magic)
def test_ssrf(monkeypatch):
 for url in ['http://example.org','https://user:pass@example.org','https://example.org:8443']:
  with pytest.raises(ValueError):security.url_parts(url)
 for ip in ['127.0.0.1','169.254.169.254','10.0.0.1','::1','::ffff:127.0.0.1']:
  monkeypatch.setattr(socket,'getaddrinfo',lambda *a,ip=ip,**k:[(0,0,0,'',(ip,443))])
  with pytest.raises(ValueError):security.resolve_public('bad.example')
 with pytest.raises(ValueError):security.fetch('https://example.org')
def test_worldbank(monkeypatch):
 def fetch(url,*a):
  country,code=url.split('/country/')[1].split('?')[0].split('/indicator/');return json.dumps([{},[{'indicator':{'id':code},'countryiso3code':country,'date':'2024','value':2.5}]]).encode()
 monkeypatch.setattr(security,'fetch',fetch);rows,_,err=connectors.worldbank('world-bank');assert len(rows)==len(connectors.WB) and not err
def test_ecb(monkeypatch):
 def fixture(url,*a):
  cur=url.split('/EXR/D.')[1].split('.')[0];return f'FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\nD,{cur},EUR,SP00,A,2024-01-02,1.1\n'.encode()
 monkeypatch.setattr(security,'fetch',fixture);rows,_,errors=connectors.ecb('ecb');assert len(rows)==len(connectors.ECB) and rows[0]['value']==1.1 and not errors
def test_coinbase(monkeypatch):
 monkeypatch.setattr(security,'fetch',lambda *a:json.dumps({'time':quality.stamp(quality.clock()),'price':'100'}).encode());assert len(connectors.coinbase('coinbase')[0])==3
 monkeypatch.setattr(security,'fetch',lambda *a:json.dumps({'time':'2020-01-01T00:00:00Z','price':'100'}).encode());
 with pytest.raises(ValueError):connectors.coinbase('coinbase')
def test_massive_stock(monkeypatch):
 monkeypatch.setenv('MASSIVE_API_KEY','secret-test-key');monkeypatch.setattr(security,'fetch',lambda url:json.dumps({'status':'OK','results':{'T':url.split('/trade/')[1].split('?')[0],'p':10,'y':time.time_ns()}}).encode());rs=connectors.massive_stock('massive-stock')[0];assert len(rs)==3 and all('secret-test-key' not in r['evidence_url'] for r in rs)
def test_massive_fx(monkeypatch):
 monkeypatch.setenv('MASSIVE_API_KEY','secret-test-key');monkeypatch.setattr(security,'fetch',lambda url:json.dumps({'status':'success','symbol':url.split('/currencies/')[1].split('?')[0],'last':{'bid':1,'ask':1.01,'timestamp':int(time.time()*1000)}}).encode());assert len(connectors.massive_fx('massive-fx')[0])==4
def test_totp_replay(monkeypatch):
 secret=base64.b32encode(b'fixture-only-secret!1234').decode();monkeypatch.setenv('EIP_ADMIN_TOTP_SECRET',secret);mac=hmac.new(base64.b32decode(secret),struct.pack('>Q',int(time.time())//30),hashlib.sha1).digest();code=f'{(struct.unpack(">I",mac[mac[-1]&15:(mac[-1]&15)+4])[0]&0x7fffffff)%1000000:06d}';u=db.get('users','admin');assert security.check_totp(u,code);assert not security.check_totp(u,code)
def test_single_instance(client):
 with pytest.raises(RuntimeError):db.acquire_instance()
def test_jobs_and_schedule(client,admin):
 x=client.post('/api/v1/jobs',headers=admin,json={'type':'collect_all'}).json();assert client.post('/api/v1/jobs',headers=admin,json={'type':'collect_all'}).json()['id']==x['id'];assert client.post('/api/v1/jobs/'+x['id']+'/cancel',headers=admin,json={}).json()['status']=='cancelled';assert client.post('/api/v1/automation/schedule',headers=admin,json={'enabled':False}).status_code==200
 assert db.get('settings','schedule_v3')['enabled'] is False

def test_lookup_no_invented_answer(client,admin):
 r=client.post('/api/v1/chat',headers=admin,json={'message':'unknown','model':'OpenAI'}).json();assert r['mode']=='deterministic' and r['uncertainty']=='insufficient_data'
def test_logout(client,viewer):
 assert client.post('/api/v1/auth/logout',headers=viewer,json={}).status_code==200;assert client.get('/api/v1/reports',headers=viewer).status_code==401

def test_arzhaam_schema(monkeypatch):
 monkeypatch.setenv('ARZHAM_API_KEY','fixture-key');now=quality.stamp(quality.clock());payload={'meta':{'currency':'toman','source':'live','cacheAgeMs':0},'rates':[{'assetId':k,'price':100,'updatedAt':now} for k in connectors.IRAN_ASSETS]}
 monkeypatch.setattr(security,'fetch',lambda *a:json.dumps(payload).encode());assert len(connectors.arzhaam('arzhaam')[0])==5
 payload['meta']['currency']='rial'
 with pytest.raises(ValueError):connectors.arzhaam('arzhaam')
 payload['meta']['currency']='toman';payload['meta']['cacheAgeMs']=300001
 with pytest.raises(ValueError):connectors.arzhaam('arzhaam')
def test_feed_expiry(client,monkeypatch):
 from email.utils import format_datetime
 date=format_datetime(quality.clock());monkeypatch.setattr(security,'fetch',lambda *a:f'<rss><channel><item><title>Fixture only</title><link>https://www.federalreserve.gov/newsevents/test.htm</link><pubDate>{date}</pubDate></item></channel></rss>'.encode());assert worker.fetch_one(db.get('sources','fed-news'))['status']=='operational';assert len(client.get('/api/v1/news').json()['items'])==1
 now=quality.clock();monkeypatch.setattr(quality,'clock',lambda:now+dt.timedelta(seconds=301));assert not client.get('/api/v1/news').json()['items']
def test_source_failure(client,monkeypatch):
 def fail(s):raise ValueError('fixture failure')
 monkeypatch.setitem(connectors.CONNECTORS,'coinbase',fail);assert worker.fetch_one(db.get('sources','coinbase'))['status']=='error';assert not quality.current_rows('crypto')
def test_schedule_interval():
 assert worker.PERIOD['five_minutes']==300
 assert all(s['frequency']=='five_minutes' for s in db.allrows('sources') if s['id'] in quality.MARKET_SOURCES)
