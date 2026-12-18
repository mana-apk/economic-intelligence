"""All data below are isolated test fixtures, never shipped as market data."""
import datetime as dt, json, os, time, pytest
from test_backend import client,admin,viewer,status,quote
from backend import finance as f,finance_api as api,db,quality,security,connectors,worker,registry

def rows(n=40,seconds=300):
 end=int(quality.clock().timestamp())//seconds*seconds
 return [f.bar(dt.datetime.fromtimestamp(end-(n-i)*seconds,dt.timezone.utc).isoformat(),seconds,100+i,101+i,99+i,100+i,10) for i in range(n)]

def test_ohlc_invalid():
 stamp=(quality.clock()-dt.timedelta(hours=1)).isoformat()
 for v in [(10,9,8,10,1),(10,12,11,10,1),(10,12,8,10,-1),(True,12,8,10,1)]:
  with pytest.raises(ValueError):f.bar(stamp,300,*v)
 with pytest.raises(ValueError):f.bar(quality.clock().isoformat(),300,10,12,8,10,1)

def test_indicators_backtest():
 data=rows();i=f.indicators(data);assert i['sma20']==129.5 and i['rsi14']==100 and i['sma50'] is None
 r=f.backtest(data,300,5,20,10);assert r['historicalSimulation'] and r['tradeEvents']==1 and r['returnPct']>0
 with pytest.raises(ValueError):f.backtest(data[:10]+data[11:],300,5,20,10)
 with pytest.raises(ValueError):f.backtest(data,300,20,5,10)
 assert f.indicators(data[:5])['rsi14'] is None

def test_no_lookahead():
 data=rows(30);res=f.backtest(data,300,2,5,0)
 expected=(data[-1]['close']/data[5]['open']-1)*100
 assert res['returnPct']==pytest.approx(expected)

def test_twelve_fresh_and_stale(monkeypatch):
 monkeypatch.setenv('TWELVE_DATA_API_KEY','fixture-secret');monkeypatch.setenv('EIP_APPROVE_TWELVE','1')
 from urllib.parse import urlsplit,parse_qs
 def fetch(url,*a):
  symbol=parse_qs(urlsplit(url).query)['symbol'][0];return json.dumps({'symbol':symbol,'timestamp':int(time.time()) if symbol!='WTI/USD' else int(time.time())-301,'rate':100}).encode()
 monkeypatch.setattr(security,'fetch',fetch);r,_,err=f.twelve('twelve');assert len(r)==2 and len(err)==1 and all('fixture-secret' not in x['evidence_url'] for x in r)

def test_tsetmc_identity(monkeypatch):
 monkeypatch.setenv('EIP_TSETMC_CODES','123');monkeypatch.setenv('EIP_APPROVE_TSETMC','1');now=quality.clock().astimezone(f.ZoneInfo('Asia/Tehran'))
 x={'insCode':'123','dEven':int(now.strftime('%Y%m%d')),'hEven':int(now.strftime('%H%M%S')),'pDrCotVal':1234}
 monkeypatch.setattr(security,'fetch',lambda *a:json.dumps({'closingPriceInfo':x}).encode());r,_,e=f.tsetmc('tsetmc');assert len(r)==1 and r[0]['unit']=='IRR/share' and not e
 x['insCode']='456';assert not f.tsetmc('tsetmc')[0]

def test_codal_no_external_links(monkeypatch):
 monkeypatch.setenv('EIP_APPROVE_CODAL','1');x={'Symbol':'فولاد','TracingNo':123,'CompanyName':'Fixture','Title':'Fixture','PublishDateTime':'۱۴۰۵/۰۱/۰۱ ۱۲:۰۰:۰۰','Url':'/Reports/Decision.aspx?LetterSerial=abc'}
 monkeypatch.setattr(security,'fetch',lambda *a:json.dumps({'Letters':[x,{**x,'Url':'https://evil.example/Reports/a'}]}).encode());r=f.codal('فولاد');assert len(r['items'])==1 and r['historical']

def test_sec_facts_identity(monkeypatch):
 monkeypatch.setenv('EIP_APPROVE_SEC','1');monkeypatch.setenv('EIP_SEC_USER_AGENT','Research ops@example.org')
 fact={'val':123,'end':'2024-12-31','filed':'2025-02-01','form':'10-K','accn':'0000000001-25-000001'}
 x={'cik':1,'entityName':'Fixture','facts':{'us-gaap':{'Assets':{'units':{'USD':[fact,{**fact,'filed':'2099-01-01'}]}}}}}
 monkeypatch.setattr(security,'fetch',lambda *a:json.dumps(x).encode());assert len(f.sec_facts('0000000001')['items'])==1
 with pytest.raises(ValueError):f.sec_facts('0000000002')

def test_bars_source_fixture(client,admin,monkeypatch):
 end=int(quality.clock().timestamp())//300*300
 raw=[[end-300,9,11,10,10,1],[end-600,8,10,9,9,2]]
 monkeypatch.setattr(security,'fetch',lambda *a:json.dumps(raw).encode())
 data=f.get_bars('coinbase:BTC-USD',300);assert len(data['items'])==2 and data['historical'];assert data['items'][0]['close']==9
 raw.append(raw[0]);
 with pytest.raises(ValueError):f.get_bars('coinbase:BTC-USD',300)
 assert client.get('/api/v1/finance/bars?instrument=bad&interval=300').status_code==422

def test_strict_corroboration(client,monkeypatch):
 # Existing test suite may have prior observations; create new timestamp.
 t=quality.clock();db.insert_obs([quote(100,when=t)]);status('coinbase');status('coingecko','error')
 monkeypatch.setenv('EIP_REQUIRE_CORROBORATION','1');assert not quality.current_rows('crypto')
 monkeypatch.setenv('EIP_REQUIRE_CORROBORATION','0');assert quality.current_rows('crypto')[0]['corroboration']=='single_source'

def test_holdings_permissions_and_expiry(client,admin):
 t=quality.clock();db.insert_obs([quote(100,when=t)]);status('coinbase');status('coingecko','error')
 body={'metric':'btc','source':'coinbase','unit':'USD','quantity':2,'costPerUnit':90}
 r=client.post('/api/v1/finance/holdings',headers=admin,json=body);assert r.status_code==201,r.text;id=r.json()['id'];assert client.get('/api/v1/finance/holdings',headers=admin).json()['items'][0]['unrealizedPnL']==20
 assert client.get('/api/v1/finance/holdings').status_code==401
 status('coinbase','error');assert client.get('/api/v1/finance/holdings',headers=admin).json()['items'][0]['currentValue'] is None
 assert client.delete('/api/v1/finance/holdings/'+id,headers=admin).status_code==200

def test_monitor_disabled(client):assert client.get('/api/v1/finance/monitor').status_code==503

def test_refresh_admin_required(client):assert client.post('/api/v1/finance/bars/refresh',json={'instrument':'coinbase:BTC-USD','interval':300}).status_code==401

def test_alpaca_and_equity_conflicts(client,monkeypatch):
 monkeypatch.setenv('EIP_APPROVE_ALPACA','1');monkeypatch.setenv('ALPACA_API_KEY','fixture');monkeypatch.setenv('ALPACA_API_SECRET','fixture');monkeypatch.setenv('EIP_APPROVE_MASSIVE_STOCK','1');monkeypatch.setenv('MASSIVE_API_KEY','fixture')
 stamp=quality.stamp(quality.clock());monkeypatch.setattr(security,'fetch',lambda *a:json.dumps({'trades':{'AAPL':{'p':100,'t':stamp}}}).encode());r,_,err=f.alpaca('alpaca-stock');assert len(r)==1 and err
 db.insert_obs(r);status('alpaca-stock');connectors._evidence.set(('a'*64,'https://api.massive.com/fixture'));db.insert_obs([connectors.point('stock','aapl','Apple','Apple','USD/share',100.1,stamp,'massive-stock')]);status('massive-stock');rs=quality.current_rows('stock');assert len(rs)==2 and all(x['corroboration']=='compared' for x in rs)
 db.insert_obs([connectors.point('stock','aapl','Apple','Apple','USD/share',120,quality.stamp(quality.clock()),'massive-stock')]);assert not quality.current_rows('stock')
 status('alpaca-stock','error');status('massive-stock','error')

def test_ratios_require_same_period_and_filing():
 a={'unit':'USD','accession':'a','start':None,'end':'2024-12-31','filed':'2025-01-31'}
 facts=[{**a,'tag':'Assets','value':100},{**a,'tag':'Liabilities','value':40},{**a,'tag':'StockholdersEquity','value':60,'accession':'b'}]
 r=f.financial_ratios(facts);assert len(r)==1 and r[0]['value']==40
 facts.append({**a,'tag':'Liabilities','value':41});assert not f.financial_ratios(facts)

def test_indicators_warmup_and_atr():
 x=f.indicators(rows(40));assert x['ema12'] is not None and x['macdSignal'] is not None and x['atr14']==2
 assert f.indicators(rows(5))['ema26'] is None
