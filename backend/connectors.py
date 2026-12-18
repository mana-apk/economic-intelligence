import json,csv,io,math,datetime as dt,os,hashlib,email.utils
from urllib.parse import urlencode
from defusedxml import ElementTree as ET
from . import db,security

def point(cat,metric,en,fa,unit,value,date,source,published=None):
 v=float(value)
 if not math.isfinite(v):raise ValueError('non-finite value')
 date=dt.date.fromisoformat(date[:10]).isoformat()
 return dict(category=cat,metric=metric,en=en,fa=fa,unit=unit,value=v,date=date,source=source,received=db.now(),published=published,validation='format_checked')
WB=[('iran','IRN','FP.CPI.TOTL.ZG','inflation','Inflation (annual)','تورم سالانه','%'),('iran','IRN','NY.GDP.MKTP.KD.ZG','gdp','GDP growth','رشد اقتصادی','%'),('iran','IRN','SL.UEM.TOTL.ZS','unemployment','Unemployment (modeled ILO)','بیکاری (برآورد سازمان کار)','%'),('global','WLD','NY.GDP.MKTP.KD.ZG','world-gdp','World GDP growth','رشد اقتصادی جهان','%'),('global','WLD','FP.CPI.TOTL.ZG','world-inflation','World inflation','تورم جهانی','%'),('trade','IRN','NE.EXP.GNFS.CD','exports','Exports of goods and services','صادرات کالا و خدمات','USD'),('trade','IRN','NE.IMP.GNFS.CD','imports','Imports of goods and services','واردات کالا و خدمات','USD'),('currency','IRN','PA.NUS.FCRF','official-usd','Official exchange rate (annual average)','نرخ رسمی دلار (میانگین سالانه)','IRR/USD'),('banking','IRN','FM.LBL.BMNY.GD.ZS','broad-money','Broad money (% GDP)','نقدینگی نسبت به تولید ناخالص','%')]
def worldbank(source):
 rows=[]; errors=[]
 for cat,country,code,m,en,fa,unit in WB:
  try:
   data=json.loads(security.fetch(f'https://api.worldbank.org/v2/country/{country}/indicator/{code}?format=json&per_page=80'))
   if not isinstance(data,list) or len(data)!=2 or not isinstance(data[1],list):raise ValueError('unexpected WB payload')
   for item in data[1]:
    if item.get('value') is not None:rows.append(point(cat,m,en,fa,unit,item['value'],item['date']+'-01-01',source))
  except Exception as e:errors.append(code+': '+type(e).__name__)
 if not rows:raise ValueError('No valid World Bank observations')
 return rows,[],errors

def ecb(source):
 url='https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?format=csvdata&lastNObservations=365'
 rows=[point('currency','usd-per-eur','USD per EUR (ECB reference)','دلار به ازای یورو (مرجع اروپا)','USD/EUR',x['OBS_VALUE'],x['TIME_PERIOD'],source) for x in csv.DictReader(io.StringIO(security.fetch(url).decode('utf-8-sig'))) if x.get('OBS_VALUE')]
 if not rows:raise ValueError('No ECB observations')
 return rows,[],[]
def coingecko(source):
 key=os.getenv('COINGECKO_API_KEY');
 if not key:raise ValueError('Missing API key')
 data=json.loads(security.fetch('https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum,solana&vs_currencies=usd&include_last_updated_at=true',{'x-cg-demo-api-key':key})); rows=[]
 for name,m,fa in [('bitcoin','btc','بیت‌کوین'),('ethereum','eth','اتریوم'),('solana','sol','سولانا')]:
  x=data[name]; day=dt.datetime.fromtimestamp(x['last_updated_at'],dt.timezone.utc).date().isoformat();rows.append(point('crypto',m,name.title(),fa,'USD',x['usd'],day,source))
 return rows,[],[]
def rss(source):
 root=ET.fromstring(security.fetch(source['endpoint'])); news=[]
 for x in root.findall('.//item')[:100]+root.findall('{http://www.w3.org/2005/Atom}entry')[:100]:
  atom='{http://www.w3.org/2005/Atom}'; title=x.findtext('title') or x.findtext(atom+'title'); link=x.findtext('link') or ''; date=x.findtext('pubDate') or x.findtext(atom+'updated'); summary=x.findtext('description') or x.findtext(atom+'summary') or ''
  if not title or not date:continue
  try:
   try:d=email.utils.parsedate_to_datetime(date)
   except (ValueError,TypeError):d=dt.datetime.fromisoformat(date.replace('Z','+00:00'))
   if d.tzinfo is None:continue
  except Exception:continue
  # only metadata/headlines; no full-text republication
  news.append(dict(id=hashlib.sha256((source['id']+title+date).encode()).hexdigest(),title=title[:350],summary='',source=source['name'],sourceId=source['id'],date=d.astimezone(dt.timezone.utc).isoformat(),received=db.now(),link=link[:1000]))
 return [],news,[]
def generic(source):
 # Explicit canonical JSON schema: {items:[{category,metric,en,fa,unit,value,date}]}.
 raw=json.loads(security.fetch(source['endpoint'])); items=raw['items']; rows=[]
 if not isinstance(items,list) or len(items)>10000:raise ValueError('Invalid items')
 for x in items:
  vals=[str(x[k]) for k in ('category','metric','en','fa','unit')]
  if any(not v or len(v)>maxlen for v,maxlen in zip(vals,(40,100,200,200,50))):raise ValueError('Invalid metadata')
  rows.append(point(*vals,x['value'],x['date'],source['id']))
 return rows,[],[]
CONNECTORS={'worldbank':lambda s:worldbank(s['id']),'ecb':lambda s:ecb(s['id']),'coingecko':lambda s:coingecko(s['id']),'rss':rss,'json':generic}
