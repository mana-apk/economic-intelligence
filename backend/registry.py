import os
from . import db
# Candidates are not represented as verified or usable feeds. No guessed API endpoints.
CATALOG='''
World Bank|worldbank.org|global
European Central Bank|ecb.europa.eu|banking
Federal Reserve Bank of St Louis FRED|fred.stlouisfed.org|global
CoinGecko|coingecko.com|crypto
'''
def entries():
 rows=[]
 for i,line in enumerate(CATALOG.strip().splitlines()):
  name,domain,cat=line.split('|'); rows.append(dict(id=f'ref-{i+1:03}',name=name,url='https://'+domain,category=cat,access='unreviewed',status='unverified',credibility='candidate',frequency='daily',keyRequired=None,active=False,cost='unreviewed',rateLimit='unreviewed',terms='Permission and terms must be reviewed before activation',endpoint=None,publicationSchedule='unreviewed',connector=None))
 # Documented connectors, not network-verified in build environment.
 for r in rows:
  if r['name']=='World Bank':r.update(id='world-bank',access='API',connector='worldbank',active=True,status='untested',credibility='official',keyRequired=False,endpoint='https://api.worldbank.org/v2/',cost='public API; dataset-specific terms',rateLimit='not verified',terms='https://www.worldbank.org/en/about/legal/terms-of-use-for-datasets',publicationSchedule='annual indicators; publication varies')
  if r['name']=='European Central Bank':r.update(id='ecb',access='API',connector='ecb',active=True,status='untested',credibility='official',keyRequired=False,endpoint='https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A',cost='public API',rateLimit='not verified',terms='https://www.ecb.europa.eu/home/disclaimer/html/index.en.html',publicationSchedule='business days')
  if r['name']=='CoinGecko':r.update(id='coingecko',access='API',connector='coingecko',active=False,status='key_required',credibility='provider',keyRequired=True,endpoint='https://api.coingecko.com/api/v3/simple/price',cost='demo or paid depending on plan',terms='https://www.coingecko.com/en/api_terms')
  if r['name'] in ('US Energy Information Administration','Federal Reserve Bank of St Louis FRED'):r.update(access='API',keyRequired=True,status='key_required',credibility='official')
  if r['name']=='Federal Reserve Bank of St Louis FRED':r.update(id='fred',connector='fred',endpoint='https://api.stlouisfed.org/fred/series/observations',publicationSchedule='daily/monthly official series',terms='https://fred.stlouisfed.org/legal/')
 for id,name,url,connector,key in [('coinbase','Coinbase Exchange','https://exchange.coinbase.com/','coinbase',False),('arzhaam','Arzhaam','https://arzhaam.ir/','arzhaam',True)]:
  rows.append(dict(id=id,name=name,url=url,category='crypto' if id=='coinbase' else 'currency',access='API',status='untested',credibility='provider',frequency='five_minutes',keyRequired=key,active=False,cost='check subscription',rateLimit='check provider quota',terms='Operator must approve data rights',endpoint=url,publicationSchedule='market quotes',connector=connector))
 for id,name,c,cat in [('massive-stock','Massive US equities','massive_stock','stock'),('massive-fx','Massive FX','massive_fx','currency')]:
  rows.append(dict(id=id,name=name,url='https://massive.com/',category=cat,access='API',status='approval_or_key_required',credibility='provider',frequency='five_minutes',keyRequired=True,active=False,cost='licensed real-time plan required',rateLimit='check provider quota',terms='Operator must approve data display and storage rights',endpoint='https://api.massive.com/',publicationSchedule='market quotes',connector=c))
 for id,name,url,c in [('fed-news','Federal Reserve monetary releases','https://www.federalreserve.gov/feeds/press_monetary.xml','fed_news'),('bls-calendar','BLS release calendar','https://www.bls.gov/schedule/news_release/bls.ics','bls_calendar')]:
  rows.append(dict(id=id,name=name,url=url,category='news' if c=='fed_news' else 'calendar',access='RSS' if c=='fed_news' else 'ICS',status='untested',credibility='official',frequency='five_minutes',keyRequired=False,active=True,cost='public',rateLimit='not verified',terms='Official publication metadata only',endpoint=url,publicationSchedule='source-defined',connector=c))
 for id,name,url,c,cat in [('alpaca-stock','Alpaca US SIP','https://alpaca.markets/','alpaca','stock'),('tsetmc','TSETMC (candidate adapter)','https://www.tsetmc.com/','tsetmc','stock'),('twelve','Twelve Data commodity rates','https://twelvedata.com/','twelve','energy')]:
  rows.append(dict(id=id,name=name,url=url,category=cat,access='API',status='approval_or_key_required',credibility='candidate' if id=='tsetmc' else 'provider',frequency='five_minutes',keyRequired=id!='tsetmc',active=False,cost='review access and data rights',rateLimit='review quota',terms='Operator approval and live schema verification required',endpoint=url,publicationSchedule='provider observation time',connector=c))
 rows.append(dict(id='kraken',name='Kraken spot trades',url='https://www.kraken.com/',category='crypto',access='Public HTTP',status='untested',credibility='provider',frequency='five_minutes',keyRequired=False,active=False,cost='public endpoint; review redistribution rights',rateLimit='review quota',terms='Operator approval required',endpoint='https://api.kraken.com/0/public/PostTrade',publicationSchedule='trade timestamp',connector='kraken'))
 rows.append(dict(id='bls',name='BLS monthly statistics',url='https://www.bls.gov/',category='global',access='API',status='untested',credibility='official',frequency='daily',keyRequired=False,active=True,cost='public API v1',rateLimit='daily budget: five GET requests per scheduled run',terms='Official statistical data; see provider terms',endpoint='https://api.bls.gov/publicAPI/v1/timeseries/data',publicationSchedule='monthly; release date not inferred',connector='bls'))
 return rows

def approved(r):
 c=r.get('connector')
 if c in {'worldbank','ecb','fed_news','bls_calendar','bls'}:return True
 if c not in {'kraken','coinbase','coingecko','fred','arzhaam','massive_stock','massive_fx','tsetmc','twelve','alpaca'}:return False
 if not (c in {'coinbase','kraken'} and os.getenv('EIP_APPROVE_PUBLIC_MARKETS')=='1') and os.getenv('EIP_APPROVE_'+c.upper())!='1':return False
 if c=='alpaca':return bool(os.getenv('ALPACA_API_KEY') and os.getenv('ALPACA_API_SECRET'))
 if c=='tsetmc':
  from .finance import iran_codes
  return bool(iran_codes())
 key={'twelve':'TWELVE_DATA_API_KEY','coingecko':'COINGECKO_API_KEY','fred':'FRED_API_KEY','arzhaam':'ARZHAM_API_KEY','massive_stock':'MASSIVE_API_KEY','massive_fx':'MASSIVE_API_KEY'}.get(c)
 return not key or bool(os.getenv(key))
def seed():
 # Legacy custom sources cannot publish; fresh registry controls all executable endpoints.
 catalog=entries(); ids={x['id'] for x in catalog}
 for r in db.allrows('sources'):
  if r['id'].startswith('ref-') and r['id'] not in ids:
   db.remove('sources',r['id']);continue
  if r['id'] not in ids:
   r.update(active=False,connector=None,status='unapproved');db.put('sources',r)
 for r in catalog:
  if r.get('connector'):
   r['frequency']='five_minutes' if r['connector'] in {'kraken','coinbase','coingecko','arzhaam','massive_stock','massive_fx','fed_news','bls_calendar','tsetmc','twelve','alpaca'} else ('hourly' if r['connector']=='ecb' else 'daily')
   r['active']=approved(r)
   r['status']='untested' if r['active'] else 'approval_or_key_required'
  db.put('sources',r)
 if not db.get('settings','schedule_v3'):db.put('settings',{'id':'schedule_v3','enabled':True,'frequency':'source_specific'})



def enabled(r):
 return bool(r.get('active') and approved(r) and not (db.get('source_pause_v5',r['id']) or {}).get('paused',False))
