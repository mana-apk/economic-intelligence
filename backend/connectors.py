import json,csv,io,math,datetime as dt,os,hashlib,email.utils,re
from urllib.parse import urlencode,urlsplit,urlunsplit,parse_qsl
from contextvars import ContextVar
from defusedxml import ElementTree as ET
from . import db,security,quality

_evidence=ContextVar('source_evidence',default=None)
def fetch_payload(url,headers=None):
 raw=security.fetch(url,headers) if headers else security.fetch(url)
 p=urlsplit(url);qs=urlencode([(k,v) for k,v in parse_qsl(p.query) if k.casefold() not in {'api_key','apikey','token','key'}])
 _evidence.set((hashlib.sha256(raw).hexdigest(),urlunsplit((p.scheme,p.netloc,p.path,qs,''))))
 return raw

def point(cat,metric,en,fa,unit,value,date,source,published=None):
 if isinstance(value,bool):raise ValueError('boolean value')
 v=float(value)
 date=quality.stamp(quality.parse(date)) if source in quality.MARKET_SOURCES else dt.date.fromisoformat(date).isoformat()
 evidence=_evidence.get()
 if not evidence:raise ValueError('Missing source evidence')
 row=dict(evidence_hash=evidence[0],evidence_url=evidence[1],category=cat,metric=metric,en=en,fa=fa,unit=unit,value=v,date=date,source=source,received=db.now(),published=published,validation='source_checked')
 return quality.validate(row)
WB=[('iran','IRN','FP.CPI.TOTL.ZG','inflation','Inflation (annual)','تورم سالانه','%'),('iran','IRN','NY.GDP.MKTP.KD.ZG','gdp','GDP growth','رشد اقتصادی','%'),('iran','IRN','SL.UEM.TOTL.ZS','unemployment','Unemployment (modeled ILO)','بیکاری (برآورد سازمان کار)','%'),('global','WLD','NY.GDP.MKTP.KD.ZG','world-gdp','World GDP growth','رشد اقتصادی جهان','%'),('global','WLD','FP.CPI.TOTL.ZG','world-inflation','World inflation','تورم جهانی','%'),('trade','IRN','NE.EXP.GNFS.CD','exports','Exports of goods and services','صادرات کالا و خدمات','USD'),('trade','IRN','NE.IMP.GNFS.CD','imports','Imports of goods and services','واردات کالا و خدمات','USD'),('currency','IRN','PA.NUS.FCRF','official-usd','Official exchange rate (annual average)','نرخ رسمی دلار (میانگین سالانه)','IRR/USD'),('banking','IRN','FM.LBL.BMNY.GD.ZS','broad-money','Broad money (% GDP)','نقدینگی نسبت به تولید ناخالص','%')]
WB += [('iran','IRN','NY.GDP.MKTP.CD','iran-gdp-current-usd','Iran GDP (current US dollars)','تولید ناخالص داخلی ایران (دلار جاری)','USD'),('iran','IRN','NY.GDP.PCAP.CD','iran-gdp-per-capita','Iran GDP per capita (current US dollars)','تولید ناخالص داخلی سرانه ایران (دلار جاری)','USD/person'),('iran','IRN','SP.POP.TOTL','iran-population','Iran population','جمعیت ایران','persons'),('iran','IRN','GC.DOD.TOTL.GD.ZS','iran-central-government-debt','Iran central government debt (% GDP)','بدهی دولت مرکزی ایران نسبت به تولید ناخالص داخلی','%')]

def worldbank(source):
 rows=[]; errors=[]
 for cat,country,code,m,en,fa,unit in WB:
  try:
   data=json.loads(fetch_payload(f'https://api.worldbank.org/v2/country/{country}/indicator/{code}?format=json&per_page=80'))
   if not isinstance(data,list) or len(data)!=2 or not isinstance(data[1],list):raise ValueError('unexpected WB payload')
   batch=[]
   for item in data[1]:
    if item.get('indicator',{}).get('id')!=code or item.get('countryiso3code')!=country:raise ValueError('World Bank series identity mismatch')
    if item.get('value') is not None:batch.append(point(cat,m,en,fa,unit,item['value'],item['date']+'-01-01',source))
   rows.extend(batch)
  except Exception as e:errors.append(code+': '+type(e).__name__)
 if not rows:raise ValueError('No valid World Bank observations')
 return rows,[],errors

# Daily ECB reference rates, not streaming FX prices. Exact series identity checked.
ECB=[('USD','usd-per-eur','US dollar','دلار'),('GBP','gbp-per-eur','Pound sterling','پوند'),('JPY','jpy-per-eur','Japanese yen','ین'),('CHF','chf-per-eur','Swiss franc','فرانک سوئیس'),('TRY','try-per-eur','Turkish lira','لیر ترکیه'),('CNY','cny-per-eur','Chinese yuan','یوان چین')]
def ecb(source):
 rows=[];errors=[]
 for cur,metric,en,fa in ECB:
  try:
   url=f'https://data-api.ecb.europa.eu/service/data/EXR/D.{cur}.EUR.SP00.A?format=csvdata&lastNObservations=365'
   batch=[];seen=set()
   for x in csv.DictReader(io.StringIO(fetch_payload(url).decode('utf-8-sig'))):
    if (x.get('FREQ'),x.get('CURRENCY'),x.get('CURRENCY_DENOM'),x.get('EXR_TYPE'),x.get('EXR_SUFFIX'))!=('D',cur,'EUR','SP00','A'):raise ValueError('ECB series identity mismatch')
    if not x.get('OBS_VALUE'):continue
    day=x['TIME_PERIOD']
    if day in seen:raise ValueError('duplicate ECB observation')
    seen.add(day)
    batch.append(point('currency',metric,en+' per EUR (ECB reference)',fa+' به ازای یورو (مرجع اروپا)',cur+'/EUR',x['OBS_VALUE'],day,source))
   if not batch:raise ValueError('empty ECB series')
   rows.extend(batch)
  except Exception as e:errors.append(cur+': '+type(e).__name__)
 if not rows:raise ValueError('No valid ECB observations')
 return rows,[],errors

# BLS v1 public API. Monthly observations, not live or release timestamps.
BLS=[('global','CUUR0000SA0','us-cpi-nsa','US CPI-U (not seasonally adjusted)','شاخص قیمت مصرف‌کننده آمریکا (تعدیل‌نشده)','index 1982-84=100'),('global','CUUR0000SA0L1E','us-core-cpi-nsa','US core CPI-U (not seasonally adjusted)','شاخص تورم هسته آمریکا (تعدیل‌نشده)','index 1982-84=100'),('global','LNS14000000','us-unemployment-bls','US unemployment rate (seasonally adjusted)','نرخ بیکاری آمریکا (تعدیل فصلی)','%'),('global','CES0000000001','us-nonfarm-payroll-level','US nonfarm payroll employment (seasonally adjusted, level)','سطح اشتغال غیرکشاورزی آمریکا (تعدیل فصلی)','thousand persons'),('global','CES0500000003','us-hourly-earnings','US private average hourly earnings (seasonally adjusted)','میانگین دستمزد ساعتی بخش خصوصی آمریکا (تعدیل فصلی)','USD/hour')]
def bls(source):
 rows=[];errors=[]
 for cat,code,metric,en,fa,unit in BLS:
  try:
   data=json.loads(fetch_payload('https://api.bls.gov/publicAPI/v1/timeseries/data/'+code))
   if data.get('status')!='REQUEST_SUCCEEDED':raise ValueError('BLS request failed')
   series=data['Results']['series']
   if not isinstance(series,list) or len(series)!=1 or series[0].get('seriesID')!=code:raise ValueError('BLS series identity mismatch')
   seen=set();batch=[]
   for x in series[0]['data']:
    period=x['period'];year=x['year']
    if period=='M13':continue # annual average, not month 13
    if not re.fullmatch(r'M(0[1-9]|1[0-2])',period) or not re.fullmatch(r'[0-9]{4}',year):raise ValueError('BLS period invalid')
    if x['value']=='-':continue
    date=year+'-'+period[1:]+'-01'
    if date in seen:raise ValueError('duplicate BLS observation')
    seen.add(date)
    batch.append(point(cat,metric,en,fa,unit,x['value'],date,source))
   if not batch:raise ValueError('empty BLS series')
   rows.extend(batch)
  except Exception as e:errors.append(code+': '+type(e).__name__)
 if not rows:raise ValueError('No valid BLS observations')
 return rows,[],errors

def coingecko(source):
 key=os.getenv('COINGECKO_API_KEY');
 if not key:raise ValueError('Missing API key')
 pro=os.getenv('COINGECKO_PLAN')=='pro'; host='pro-api.coingecko.com' if pro else 'api.coingecko.com'; header='x-cg-pro-api-key' if pro else 'x-cg-demo-api-key'
 data=json.loads(fetch_payload(f'https://{host}/api/v3/simple/price?ids=bitcoin,ethereum,solana&vs_currencies=usd&include_last_updated_at=true',{header:key})); rows=[]
 for name,m,fa in [('bitcoin','btc','بیت‌کوین'),('ethereum','eth','اتریوم'),('solana','sol','سولانا')]:
  x=data[name]; day=dt.datetime.fromtimestamp(x['last_updated_at'],dt.timezone.utc).isoformat();rows.append(point('crypto',m,name.title()+' (CoinGecko aggregate)',fa+' (میانگین تجمیعی کوین‌گکو)','USD',x['usd'],day,source))
 return rows,[],[]
def coinbase(source):
 rows=[]
 for symbol,metric,fa in [('BTC','btc','بیت‌کوین'),('ETH','eth','اتریوم'),('SOL','sol','سولانا')]:
  x=json.loads(fetch_payload(f'https://api.exchange.coinbase.com/products/{symbol}-USD/ticker'))
  rows.append(point('crypto',metric,symbol+' Coinbase last trade',fa+' (کوین‌بیس)','USD',x['price'],x['time'],source))
 return rows,[],[]

IRAN_ASSETS={'usd':('currency','usd-iran','Iran open-market USD','دلار بازار ایران','TOMAN/USD'),'eur':('currency','eur-iran','Iran open-market EUR','یورو بازار ایران','TOMAN/EUR'),'aed':('currency','aed-iran','Iran open-market AED','درهم بازار ایران','TOMAN/AED'),'gold_18':('gold','gold18-iran','18K gold per gram','طلای ۱۸ عیار هر گرم','TOMAN/gram'),'coin_emami':('gold','emami-iran','Emami coin','سکه امامی','TOMAN/coin')}
def arzhaam(source):
 key=os.getenv('ARZHAM_API_KEY')
 if not key:raise ValueError('Missing API key')
 data=json.loads(fetch_payload('https://arzhaam.ir/api/rates/latest?'+urlencode({'assets':','.join(IRAN_ASSETS)}),{'X-App-Key':key}))
 meta=data['meta']; age=meta['cacheAgeMs']
 if meta['currency']!='toman' or meta['source']!='live' or isinstance(age,bool) or not isinstance(age,(int,float)) or not 0<=age<=300000:raise ValueError('stale or invalid provider data')
 entries={}
 for x in data['rates']:
  k=x['assetId']
  if k not in IRAN_ASSETS or k in entries:raise ValueError('unexpected asset')
  entries[k]=x
 if set(entries)!=set(IRAN_ASSETS):raise ValueError('missing asset')
 return [point(*IRAN_ASSETS[k],x['price'],x['updatedAt'],source) for k,x in entries.items()],[],[]

FRED=[('global','CPIAUCSL','us-cpi','US CPI (seasonally adjusted index)','شاخص قیمت مصرف‌کننده آمریکا','index 1982-84=100'),('global','UNRATE','us-unemployment','US unemployment rate','نرخ بیکاری آمریکا','%'),('banking','FEDFUNDS','us-fed-funds','Effective federal funds rate (monthly)','نرخ مؤثر وجوه فدرال (ماهانه)','%'),('energy','DCOILWTICO','wti-spot','WTI spot price (daily)','قیمت نقدی نفت WTI (روزانه)','USD/barrel'),('energy','DCOILBRENTEU','brent-spot','Brent spot price (daily)','قیمت نقدی نفت برنت (روزانه)','USD/barrel')]
def fred(source):
 key=os.getenv('FRED_API_KEY')
 if not key:raise ValueError('Missing API key')
 rows=[];errors=[]
 for cat,code,metric,en,fa,unit in FRED:
  try:
   data=json.loads(fetch_payload('https://api.stlouisfed.org/fred/series/observations?'+urlencode({'series_id':code,'api_key':key,'file_type':'json','sort_order':'desc','limit':365})))
   batch=[]
   for x in data['observations']:
    if x['value']!='.':batch.append(point(cat,metric,en,fa,unit,x['value'],x['date'],source))
   rows.extend(batch)
  except Exception as e:errors.append(code+': '+type(e).__name__)
 if not rows:raise ValueError('No valid FRED observations')
 return rows,[],errors
CONNECTORS={k:lambda s,f=f:f(s['id']) for k,f in {'worldbank':worldbank,'ecb':ecb,'bls':bls,'coingecko':coingecko,'coinbase':coinbase,'arzhaam':arzhaam,'fred':fred}.items()}

# Official announcements and release calendar; only source-provided titles and dates.
def fed_news(source):
 from urllib.parse import urlsplit
 root=ET.fromstring(fetch_payload('https://www.federalreserve.gov/feeds/press_monetary.xml'))
 channel=root.find('channel')
 if root.tag!='rss' or channel is None:raise ValueError('Invalid RSS feed')
 out={}
 for x in channel.findall('item')[:100]:
  title=x.findtext('title');link=x.findtext('link');published=x.findtext('pubDate')
  if not title or not link or not published:continue
  p=urlsplit(link)
  if p.scheme!='https' or p.hostname!='www.federalreserve.gov' or p.username or p.password:continue
  d=email.utils.parsedate_to_datetime(published)
  if d.tzinfo is None or d>quality.clock():continue
  id=hashlib.sha256(link.encode()).hexdigest()
  out[id]={'id':id,'title':title[:400],'source':'Federal Reserve Board','sourceId':source,'date':quality.stamp(d),'link':link}
 return [],list(out.values()),[]

def bls_calendar(source):
 from zoneinfo import ZoneInfo
 raw=fetch_payload('https://www.bls.gov/schedule/news_release/bls.ics').decode('utf-8-sig')
 lines=[]
 for line in raw.splitlines():
  if line.startswith((' ','\t')) and lines:lines[-1]+=line[1:]
  else:lines.append(line)
 if not lines or lines[0]!='BEGIN:VCALENDAR' or 'END:VCALENDAR' not in lines:raise ValueError('Invalid calendar')
 current=None;events={}
 for line in lines:
  if line=='BEGIN:VEVENT':current={};continue
  if line=='END:VEVENT' and current is not None:
   x=current;current=None
   if 'RRULE' in x or x.get('STATUS',('', ''))[1]=='CANCELLED' or not all(k in x for k in ('UID','SUMMARY','DTSTART')):continue
   key,value=x['DTSTART'];title=x['SUMMARY'][1]
   try:
    if value.endswith('Z'):d=dt.datetime.strptime(value,'%Y%m%dT%H%M%SZ').replace(tzinfo=dt.timezone.utc)
    elif key in ('DTSTART;TZID=America/New_York','DTSTART;TZID=US/Eastern'):d=dt.datetime.strptime(value,'%Y%m%dT%H%M%S').replace(tzinfo=ZoneInfo('America/New_York'))
    else:continue # no guessing floating/all-day event times
   except ValueError:continue
   if not quality.clock()<d<=quality.clock()+dt.timedelta(days=365):continue
   id=hashlib.sha256(x['UID'][1].encode()).hexdigest()
   events[id]={'id':id,'title':title.replace('\\,',',').replace('\\;',';').replace('\\n',' ')[:400],'source':'U.S. Bureau of Labor Statistics','sourceId':source,'date':quality.stamp(d),'link':'https://www.bls.gov/schedule/','scheduled':True}
   continue
  if current is not None and ':' in line:
   k,v=line.split(':',1);current[k.split(';',1)[0]]=(k,v)
 return [],list(events.values()),[]
CONNECTORS.update({'fed_news':lambda s:fed_news(s['id']),'bls_calendar':lambda s:bls_calendar(s['id'])})

# Licensed market data. The provider timestamp, not retrieval time, determines freshness.
STOCKS={'AAPL':('aapl','Apple','اپل'),'MSFT':('msft','Microsoft','مایکروسافت'),'SPY':('spy','SPDR S&P 500 ETF','صندوق SPDR S&P 500')}
FX_PAIRS=(('EUR','USD'),('GBP','USD'))
EXTRA_STOCKS={'NVDA':('nvda','NVIDIA','انویدیا'),'AMZN':('amzn','Amazon','آمازون'),'GOOGL':('googl','Alphabet','آلفابت'),'META':('meta','Meta','متا'),'TSLA':('tsla','Tesla','تسلا'),'QQQ':('qqq','Invesco QQQ','صندوق QQQ'),'JPM':('jpm','JPMorgan','جی پی مورگان'),'XOM':('xom','Exxon Mobil','اکسون موبیل')}
if os.getenv('EIP_EXTENDED_MARKETS')=='1':
 STOCKS.update(EXTRA_STOCKS);FX_PAIRS+=(('USD','JPY'),('USD','CHF'),('AUD','USD'),('USD','CAD'),('NZD','USD'),('EUR','GBP'))
# Explicit operator watchlist; symbols still verified by upstream response.
extra=tuple(dict.fromkeys(x.strip().upper() for x in os.getenv('EIP_US_STOCK_SYMBOLS','').split(',') if x.strip()))
if len(extra)>20 or any(not re.fullmatch(r'[A-Z][A-Z0-9.]{0,9}',x) for x in extra):raise ValueError('Invalid US symbol list')
for symbol in extra:STOCKS.setdefault(symbol,(symbol.lower(),symbol,symbol))
extra_fx=tuple(dict.fromkeys(x.strip().upper() for x in os.getenv('EIP_FX_PAIRS','').split(',') if x.strip()))
if len(extra_fx)>12 or any(not re.fullmatch(r'[A-Z]{3}/[A-Z]{3}',x) or x[:3]==x[4:] for x in extra_fx):raise ValueError('Invalid FX pairs')
FX_PAIRS=tuple(dict.fromkeys((*FX_PAIRS,*(tuple(x.split('/')) for x in extra_fx))))
def massive_key():
 key=os.getenv('MASSIVE_API_KEY')
 if not key:raise ValueError('Missing API key')
 return urlencode({'apiKey':key})
def massive_stock(source):
 rows=[];errors=[]
 for symbol,(metric,en,fa) in STOCKS.items():
  try:
   x=json.loads(fetch_payload('https://api.massive.com/v2/last/trade/'+symbol+'?'+massive_key()))
   r=x['results'];ns=r['y']
   if x['status']!='OK' or r['T']!=symbol or type(ns)!=int or ns<=0:raise ValueError('Invalid stock trade identity or timestamp')
   d=dt.datetime.fromtimestamp(ns//1_000_000_000,dt.timezone.utc).replace(microsecond=(ns%1_000_000_000)//1000)
   rows.append(point('stock',metric,en+' (last trade)',fa+' (آخرین معامله)','USD/share',r['p'],d.isoformat(),source))
  except Exception as e:errors.append(symbol+': '+type(e).__name__)
 return rows,[],errors
def massive_fx(source):
 rows=[];errors=[]
 for base,quote in FX_PAIRS:
  try:
   x=json.loads(fetch_payload(f'https://api.massive.com/v1/last_quote/currencies/{base}/{quote}?'+massive_key()));r=x['last'];ms=r['timestamp']
   if x['status']!='success' or x['symbol']!=f'{base}/{quote}' or type(ms)!=int or ms<=0 or isinstance(r['bid'],bool) or isinstance(r['ask'],bool) or not 0<float(r['bid'])<=float(r['ask']):raise ValueError('Invalid FX identity, spread or timestamp')
   d=dt.datetime.fromtimestamp(ms//1000,dt.timezone.utc).replace(microsecond=(ms%1000)*1000)
   batch=[]
   for side in ('bid','ask'):
    batch.append(point('currency',f'{base.lower()}-{quote.lower()}-{side}',f'{base}/{quote} {side}',f'{base}/{quote} '+('خرید' if side=='bid' else 'فروش'),f'{quote}/{base}',r[side],d.isoformat(),source))
   rows.extend(batch)
  except Exception as e:errors.append(base+'/'+quote+': '+type(e).__name__)
 return rows,[],errors
CONNECTORS.update({'massive_stock':lambda s:massive_stock(s['id']),'massive_fx':lambda s:massive_fx(s['id'])})

def _finance_connector(name):
 def run(s):
  from . import finance
  return getattr(finance,name)(s['id'])
 return run
CONNECTORS.update({'tsetmc':_finance_connector('tsetmc'),'twelve':_finance_connector('twelve'),'alpaca':_finance_connector('alpaca')})


def kraken(source):
 # Public post-trade endpoint; only exact requested spot USD pair and source trade timestamp.
 rows=[]; errors=[]
 for asset,fa in [('BTC','بیت‌کوین'),('ETH','اتریوم'),('SOL','سولانا')]:
  symbol=asset+'/USD'
  try:
   data=json.loads(fetch_payload('https://api.kraken.com/0/public/PostTrade?'+urlencode({'symbol':symbol,'count':1})))
   if data.get('error'):raise ValueError('Provider error')
   result=data['result']; trades=result['trades']
   if not isinstance(trades,list) or len(trades)!=1 or result['count']!=1:raise ValueError('Unexpected trade count')
   t=trades[0]
   if t['symbol']!=symbol or t['base_asset']!=asset or t['quote_asset']!='USD':raise ValueError('Wrong asset identity')
   when=quality.parse(t['trade_ts']); pub=quality.parse(t['publication_ts'])
   if quality.parse(result['last_ts'])!=when:raise ValueError('Trade cursor mismatch')
   if not when<=pub<=quality.clock():raise ValueError('Invalid publication timestamp')
   rows.append(point('crypto',asset.lower(),asset+' Kraken last trade',fa+' (کراکن)','USD',t['price'],quality.stamp(when),source,quality.stamp(pub)))
  except Exception as e:errors.append(asset+': '+type(e).__name__)
 if not rows:raise ValueError('No valid Kraken trades')
 return rows,[],errors
CONNECTORS['kraken']=lambda s:kraken(s['id'])
