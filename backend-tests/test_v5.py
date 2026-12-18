"""Synthetic, isolated checks for v0.5. No live market claims."""
import datetime as dt,json,os,pytest
from test_backend import client,admin,status,quote
from backend import db,security,quality,registry,connectors,worker

def test_kraken_public_bundle_and_schema(monkeypatch):
 monkeypatch.setenv('EIP_APPROVE_PUBLIC_MARKETS','1'); monkeypatch.delenv('EIP_APPROVE_KRAKEN',raising=False)
 s=next(x for x in registry.entries() if x['id']=='kraken');assert registry.approved(s) and not s['keyRequired']
 now=quality.stamp(quality.clock()-dt.timedelta(seconds=1))
 from urllib.parse import parse_qs,urlsplit
 def fixture(url,*a):
  pair=parse_qs(urlsplit(url).query)['symbol'][0];assert urlsplit(url).hostname=='api.kraken.com'
  return json.dumps({'result':{'count':1,'last_ts':now,'trades':[{'symbol':pair,'base_asset':pair.split('/')[0],'quote_asset':'USD','price':'100','trade_ts':now,'publication_ts':now}]}}).encode()
 monkeypatch.setattr(security,'fetch',fixture);rows,_,errors=connectors.kraken('kraken');assert len(rows)==3 and not errors and all(x['date']==now for x in rows)
 monkeypatch.setattr(security,'fetch',lambda *a:json.dumps({'result':{'count':1,'last_ts':now,'trades':[{'symbol':'INVALID','base_asset':'BTC','quote_asset':'USD','price':'100','trade_ts':now,'publication_ts':now}]}}).encode())
 with pytest.raises(ValueError):connectors.kraken('kraken')

def test_three_feeds_only_comparable_pairs(monkeypatch):
 monkeypatch.setenv('EIP_APPROVE_KRAKEN','1');monkeypatch.setenv('EIP_REQUIRE_CORROBORATION','1')
 # isolated rows injected into selector, not persisted as observations
 now=quality.clock();a=quote(100,'coinbase',now-dt.timedelta(seconds=5));b=quote(101,'coingecko',now-dt.timedelta(seconds=10));connectors._evidence.set(('c'*64,'https://api.kraken.com/fixture'))
 k=connectors.point('crypto','btc','BTC','BTC','USD',500,quality.stamp(now-dt.timedelta(seconds=100)),'kraken')
 a_saved=a
 monkeypatch.setattr(db,'latest_observations',lambda *args:[a_saved,b,k])
 monkeypatch.setattr(db,'allrows',lambda *args,**kw:[{**x,'active':True,'status':'operational','lastUpdated':quality.stamp(now)} for x in registry.entries() if x['id'] in ('coinbase','coingecko','kraken')])
 monkeypatch.setattr(db,'get',lambda *args,**kw:None)
 rows=quality.current_rows('crypto');assert {x['source'] for x in rows}=={'coinbase','coingecko'}
 k['date']=quality.stamp(now-dt.timedelta(seconds=8));assert not quality.current_rows('crypto')

def test_workflow_selection_and_pause(client,admin):
 for j in db.active_jobs():worker.cancel(j['id'])
 body={'type':'collect_selected','sourceIds':['world-bank']}
 r=client.post('/api/v1/jobs',headers=admin,json=body);assert r.status_code==202 and r.json()['sourceIds']==['world-bank']
 assert client.post('/api/v1/jobs',headers=admin,json=body).json()['id']==r.json()['id']
 s=client.post('/api/v1/jobs',headers=admin,json={'type':'collect_selected','sourceIds':['ecb']});assert s.status_code==202 and s.json()['id']!=r.json()['id']
 assert client.post('/api/v1/jobs',headers=admin,json={'type':'collect_selected','sourceIds':['https://evil.example']}).status_code==422
 assert client.post('/api/v1/automation/sources/world-bank/pause',headers=admin,json={'paused':True}).status_code==200
 assert not registry.enabled(db.get('sources','world-bank'))
 assert client.post('/api/v1/jobs',headers=admin,json=body).status_code==422
 assert client.post('/api/v1/automation/sources/world-bank/pause',headers=admin,json={'paused':False}).status_code==200
 assert db.get('sources','world-bank')['status']=='untested' and registry.enabled(db.get('sources','world-bank'))
 for j in db.active_jobs():worker.cancel(j['id'])

def test_pause_viewer_forbidden_and_secret_not_echoed(client,admin):
 r=client.post('/api/v1/auth/users',headers=admin,json={'username':'view5','password':'long-viewer-password','role':'viewer'});assert r.status_code==200
 token=client.post('/api/v1/auth/login',json={'username':'view5','password':'long-viewer-password'}).json()['access_token']
 assert client.post('/api/v1/automation/sources/ecb/pause',headers={'Authorization':'Bearer '+token},json={'paused':True}).status_code==403
 secret='secret-'+('x'*300);r=client.post('/api/v1/auth/login',json={'username':'admin','password':secret});assert r.status_code==422 and secret not in r.text

def test_monitor_reports_missing_live_source(client,monkeypatch):
 monkeypatch.setenv('EIP_REQUIRED_LIVE_SOURCES','nonexistent')
 r=client.get('/api/v1/finance/monitor');assert r.status_code==503 and r.json()['requiredSourcesWithoutQuotes']==1 and 'failedSources' in r.json()

def test_strict_production_default(monkeypatch):
 monkeypatch.delenv('EIP_REQUIRE_CORROBORATION',raising=False);monkeypatch.setenv('EIP_PRODUCTION','1');assert quality.strict_mode()
