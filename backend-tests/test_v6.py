"""Isolated synthetic fixture tests; not evidence of live source availability."""
import json,pytest
from backend import connectors,security,quality,registry
from backend.main import market_item

def test_bls_monthly_period_and_source_identity(monkeypatch):
 def payload(url,*args):
  code=url.rsplit('/',1)[1]
  return json.dumps({'status':'REQUEST_SUCCEEDED','Results':{'series':[{'seriesID':code,'data':[{'year':'2024','period':'M02','value':'2.5'},{'year':'2024','period':'M13','value':'2.5'}]}]}}).encode()
 monkeypatch.setattr(security,'fetch',payload)
 rows,_,errors=connectors.bls('bls');assert len(rows)==5 and not errors
 assert all(r['published'] is None and r['date']=='2024-02-01' for r in rows)
 assert all(market_item(r,True)['periodType']=='month' for r in rows)
 assert registry.approved(next(x for x in registry.entries() if x['id']=='bls'))
 assert 'bls' not in quality.MARKET_SOURCES

def test_bls_wrong_series_rejected(monkeypatch):
 monkeypatch.setattr(security,'fetch',lambda *a:json.dumps({'status':'REQUEST_SUCCEEDED','Results':{'series':[{'seriesID':'WRONG','data':[]}]}}).encode())
 with pytest.raises(ValueError):connectors.bls('bls')

def test_ecb_wrong_currency_rejected(monkeypatch):
 monkeypatch.setattr(security,'fetch',lambda *a:b'FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\nD,XXX,EUR,SP00,A,2024-01-02,1.1\n')
 with pytest.raises(ValueError):connectors.ecb('ecb')
