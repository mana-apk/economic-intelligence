"""Fail-closed publication policy; no value is inferred or carried forward."""
import datetime as dt, math, os, re
from urllib.parse import urlsplit
from . import db
UTC=dt.timezone.utc
MAX_AGE=300
MARKET_SOURCES={'kraken','coingecko','coinbase','arzhaam','massive-stock','massive-fx','tsetmc','twelve','alpaca-stock'}
ARCHIVE_SOURCES={'world-bank','ecb','fred','bls'}
SOURCE_URLS={'bls':'https://www.bls.gov/','kraken':'https://www.kraken.com/','world-bank':'https://data.worldbank.org/','ecb':'https://data.ecb.europa.eu/','fred':'https://fred.stlouisfed.org/','coingecko':'https://www.coingecko.com/','coinbase':'https://exchange.coinbase.com/','arzhaam':'https://arzhaam.ir/','massive-stock':'https://massive.com/','massive-fx':'https://massive.com/','tsetmc':'https://www.tsetmc.com/','twelve':'https://twelvedata.com/','alpaca-stock':'https://alpaca.markets/'}
def parse(value):
 if not isinstance(value,str):raise ValueError('timestamp required')
 d=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
 if d.tzinfo is None:raise ValueError('timezone required')
 return d.astimezone(UTC)
def clock():return dt.datetime.now(UTC)
def stamp(d):return d.astimezone(UTC).isoformat(timespec='microseconds')
def validate(row):
 source=row['source']; value=row['value']; date=row['date']
 if source not in MARKET_SOURCES|ARCHIVE_SOURCES:raise ValueError('unapproved source')
 if isinstance(value,bool) or not math.isfinite(value) or abs(value)>1e18:raise ValueError('invalid numeric value')
 if not re.fullmatch(r'[0-9a-f]{64}',row.get('evidence_hash','')):raise ValueError('missing source evidence')
 from .security import HOSTS
 p=urlsplit(row.get('evidence_url',''))
 source_hosts={'bls':{'api.bls.gov'},'kraken':{'api.kraken.com'},'world-bank':{'api.worldbank.org'},'ecb':{'data-api.ecb.europa.eu'},'fred':{'api.stlouisfed.org'},'coinbase':{'api.exchange.coinbase.com'},'coingecko':{'api.coingecko.com','pro-api.coingecko.com'},'arzhaam':{'arzhaam.ir'},'massive-stock':{'api.massive.com'},'massive-fx':{'api.massive.com'},'tsetmc':{'cdn.tsetmc.com'},'twelve':{'api.twelvedata.com'},'alpaca-stock':{'data.alpaca.markets'}}
 if p.scheme!='https' or p.hostname not in source_hosts[source] or p.username or p.password:raise ValueError('invalid evidence URL')
 if source in MARKET_SOURCES:
  when=parse(date); age=(clock()-when).total_seconds()
  if not 0<=age<=MAX_AGE or value<=0:raise ValueError('expired, future or nonpositive quote')
  if source in {'coinbase','coingecko','kraken'}:
   if row['category']!='crypto' or row['metric'] not in {'btc','eth','sol'} or row['unit']!='USD':raise ValueError('wrong crypto identity/unit')
  elif source in {'massive-stock','alpaca-stock'}:
   from .connectors import STOCKS
   if row['category']!='stock' or row['metric'] not in {x[0] for x in STOCKS.values()} or row['unit']!='USD/share':raise ValueError('wrong stock identity/unit')
  elif source=='massive-fx':
   from .connectors import FX_PAIRS
   if (row['category'],row['metric'],row['unit']) not in {('currency',f'{a.lower()}-{b.lower()}-{side}',f'{b}/{a}') for a,b in FX_PAIRS for side in ('bid','ask')}:raise ValueError('wrong FX identity/unit')
  elif source=='tsetmc':
   from .finance import iran_codes
   if row['category']!='stock' or row['unit']!='IRR/share' or row['metric'] not in {'tse-'+c for c in iran_codes()}:raise ValueError('TSETMC identity')
  elif source=='twelve':
   from .finance import COMMODITIES
   if (row['category'],row['metric'],row['unit']) not in set(COMMODITIES.values()):raise ValueError('commodity identity')
  else:
   from .connectors import IRAN_ASSETS
   if (row['category'],row['metric'],row['unit']) not in {(x[0],x[1],x[4]) for x in IRAN_ASSETS.values()}:raise ValueError('wrong Iran quote identity/unit')
 else:
  from .connectors import WB,FRED,ECB,BLS
  allowed=({(x[0],x[3],x[6]) for x in WB} if source=='world-bank' else {(x[0],x[2],x[5]) for x in FRED} if source=='fred' else {(x[0],x[2],x[5]) for x in BLS} if source=='bls' else {('currency',x[1],x[0]+'/EUR') for x in ECB})
  if (row['category'],row['metric'],row['unit']) not in allowed:raise ValueError('wrong official series identity/unit')
  when=dt.date.fromisoformat(date)
  if when>clock().date():raise ValueError('future period')
  if row['metric'] in ('unemployment','us-unemployment','us-unemployment-bls') and not 0<=value<=100:raise ValueError('invalid unemployment rate')
  if (source=='ecb' or row['metric'] in ('official-usd','us-cpi','us-cpi-nsa','us-core-cpi-nsa','us-hourly-earnings','us-nonfarm-payroll-level','iran-population')) and value<=0:raise ValueError('invalid positive series')
 if row.get('published') and parse(row['published'])>clock():raise ValueError('future publication')
 return row

def strict_mode():
 return os.getenv('EIP_REQUIRE_CORROBORATION','1' if os.getenv('EIP_PRODUCTION')=='1' else '0')=='1'

def current_rows(category=None,include_conflicts=False):
 sources={s['id']:s for s in db.allrows('sources')}
 rows=[]; now=clock()
 for r in db.latest_observations(category):
  s=sources.get(r['source'],{})
  if r['source'] not in MARKET_SOURCES or not s.get('active') or s.get('status') not in ('operational','partial'):continue
  from . import registry
  if not registry.enabled(s):continue
  # Partial batches may not republish a failed instrument from an older poll.
  if s.get('status')=='partial' and (not s.get('lastAttempt') or r['received']<s['lastAttempt']):continue
  try:
   expires=parse(r['date'])+dt.timedelta(seconds=MAX_AGE)
   # A successful recent poll cannot make an old observation fresh.
   if not parse(r['date'])<=now<expires or not 0<=(now-parse(s['lastUpdated'])).total_seconds()<MAX_AGE:continue
   if r['validation']!='source_checked':continue
   validate(r)
  except (ValueError,TypeError,KeyError):continue
  rows.append({**r,'expiresAt':stamp(expires),'sourceUrl':SOURCE_URLS[r['source']]})
 # Explicit comparable groups. Never compare a futures contract with spot, or bid with ask.
 # Crypto aggregate vs last trade and US eligible trades are comparisons, not independent proof.
 groups={}; policies={'crypto':({'coinbase','coingecko','kraken'},0.03),'stock':({'massive-stock','alpaca-stock'},0.01)}
 for r in rows:
  policy=policies.get(r['category'])
  if policy and r['source'] in policy[0]:groups.setdefault((r['category'],r['metric'],r['unit']),[]).append(r)
 conflicts=set(); matched={}
 for key,rs in groups.items():
  for i,a in enumerate(rs):
   for b in rs[i+1:]:
    if a['source']==b['source'] or abs((parse(a['date'])-parse(b['date'])).total_seconds())>60:continue
    if abs(a['value']-b['value'])/min(a['value'],b['value'])>policies[key[0]][1]:conflicts.add(key);continue
    until=stamp(min(parse(a['date']),parse(b['date']))+dt.timedelta(seconds=MAX_AGE))
    for r in (a,b):
     k=(*key,r['source']);matched[k]=max(matched.get(k,''),until)
 for r in rows:
  key=(r['category'],r['metric'],r['unit']);k=(*key,r['source']);r['corroboration']='conflict' if key in conflicts else 'compared' if k in matched else 'single_source'
  if r['corroboration']=='compared':r['comparisonExpiresAt']=matched[k]
 if include_conflicts:return rows,sorted({(m,u) for _,m,u in conflicts})
 return [r for r in rows if (r['category'],r['metric'],r['unit']) not in conflicts and (not strict_mode() or r['corroboration']=='compared')]

def archive_rows(category=None):
 from . import registry
 allowed={s['id'] for s in db.allrows('sources') if registry.approved(s)}
 # Historical market values only on the explicit history page.
 eligible=ARCHIVE_SOURCES | (MARKET_SOURCES if category=='history' else set())
 return [r for r in db.latest_observations(category) if r['source'] in eligible&allowed and r['validation']=='source_checked']

def feed(source,kind):
 from . import registry
 s=db.get('sources',source) or {};snapshot=db.get('feed_snapshots_v3',source)
 now=clock()
 if not registry.enabled(s) or s.get('status')!='operational' or not snapshot:return []
 try:
  expires=parse(snapshot['received'])+dt.timedelta(seconds=300)
  if not now<expires:return []
  items=[]
  for x in snapshot['items']:
   d=parse(x['date'])
   if (kind=='calendar' and d>now) or (kind=='news' and now-dt.timedelta(hours=24)<=d<=now):items.append({**x,'expiresAt':stamp(min(expires,d if kind=='calendar' else d+dt.timedelta(hours=24)))})
  return sorted(items,key=lambda x:x['date'],reverse=kind=='news')
 except (KeyError,ValueError,TypeError):return []
