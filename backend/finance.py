"""Bounded financial research features. No synthetic bars, execution or investment signals."""
import datetime as dt, math, os, re, json, statistics, threading, time
from urllib.parse import urlencode,urljoin,urlsplit
from zoneinfo import ZoneInfo
from defusedxml import ElementTree as ET
from . import db,quality,security,connectors,registry
UTC=dt.timezone.utc
LOCK=threading.RLock()
# Instruments, not prices. Provider coverage is conditional on entitlement.
COMMODITIES={'WTI/USD':('energy','wti-provider','USD/barrel'),'XAU/USD':('gold','xau-spot','USD/troy oz'),'XBR/USD':('energy','brent-provider','USD/barrel')}
def iran_codes():
 codes=tuple(dict.fromkeys(x.strip() for x in os.getenv('EIP_TSETMC_CODES','').split(',') if x.strip()))
 if len(codes)>20 or any(not re.fullmatch(r'[0-9]{1,20}',x) for x in codes):raise ValueError('Invalid TSETMC instrument codes')
 return codes

def number(v,positive=False):
 if isinstance(v,bool):raise ValueError('boolean number')
 x=float(v)
 if not math.isfinite(x) or abs(x)>1e18 or (positive and x<=0):raise ValueError('invalid number')
 return x

def twelve(source):
 # exchange_rate timestamp is provider observation time, not an OHLC interval start.
 rows=[]; errors=[]
 for symbol,(cat,metric,unit) in COMMODITIES.items():
  try:
   x=json.loads(connectors.fetch_payload('https://api.twelvedata.com/exchange_rate?'+urlencode({'symbol':symbol,'apikey':os.environ['TWELVE_DATA_API_KEY']})))
   if x['symbol']!=symbol or type(x['timestamp'])!=int:raise ValueError('identity or time')
   rows.append(connectors.point(cat,metric,symbol+' provider rate',symbol+' نرخ ارائه‌دهنده',unit,x['rate'],dt.datetime.fromtimestamp(x['timestamp'],UTC).isoformat(),source))
  except Exception as e:errors.append(symbol+': '+type(e).__name__)
 return rows,[],errors

def iran_time(row):
 day,clock=row['dEven'],row['hEven']
 if type(day)!=int or type(clock)!=int:raise ValueError('invalid exchange time')
 return dt.datetime.strptime(f'{day:08d}{clock:06d}','%Y%m%d%H%M%S').replace(tzinfo=ZoneInfo('Asia/Tehran'))

def tsetmc(source):
 rows=[];errors=[]
 for code in iran_codes():
  try:
   x=json.loads(connectors.fetch_payload('https://cdn.tsetmc.com/api/ClosingPrice/GetClosingPriceInfo/'+code))['closingPriceInfo']
   if str(x['insCode'])!=code:raise ValueError('instrument mismatch')
   rows.append(connectors.point('stock','tse-'+code,'TSETMC '+code+' last trade','آخرین معامله '+code,'IRR/share',x['pDrCotVal'],iran_time(x).isoformat(),source))
  except Exception as e:errors.append(code+': '+type(e).__name__)
 return rows,[],errors

# Historical bars are a distinct dataset, not current quotes. No filling gaps.
def bar(start,seconds,o,h,l,c,v):
 start=quality.parse(start); end=start+dt.timedelta(seconds=seconds)
 if end>quality.clock():raise ValueError('unfinished bar')
 o,h,l,c=[number(x,True) for x in (o,h,l,c)];v=number(v) if v is not None else None
 if l>min(o,c) or h<max(o,c) or l>h or (v is not None and v<0):raise ValueError('invalid OHLCV')
 return {'date':quality.stamp(start),'end':quality.stamp(end),'open':o,'high':h,'low':l,'close':c,'volume':v}

def specs():
 return [{'id':'coinbase:'+s+'-USD','name':s+' / USD (Coinbase)','unit':'USD','source':'coinbase','intervals':[300,3600,86400]} for s in ('BTC','ETH','SOL')]+[{'id':'massive-stock:'+s,'name':s+' (US stocks)','unit':'USD/share','source':'massive-stock','intervals':[300,3600]} for s in connectors.STOCKS]+[{'id':'massive-fx:'+a+b,'name':a+'/'+b+' (quote bars)','unit':b+'/'+a,'source':'massive-fx','intervals':[300,3600]} for a,b in connectors.FX_PAIRS]+[{'id':'tsetmc:'+c,'name':'TSETMC '+c,'unit':'IRR/share','source':'tsetmc','intervals':[]} for c in iran_codes()]
def spec(id):
 x=next((x for x in specs() if x['id']==id),None)
 if not x:raise ValueError('unknown instrument')
 return x

def approved(source):return registry.approved(db.get('sources',source) or {})

def get_bars(id,seconds):
 s=spec(id);source=s['source'];symbol=id.split(':',1)[1]
 if not registry.enabled(db.get('sources',source) or {}) or seconds not in s['intervals']:raise PermissionError('source approval or interval required')
 # At most 240 intervals. Align to UTC; Coinbase can include earlier bars; filter.
 end=int(quality.clock().timestamp())//seconds*seconds;start=end-240*seconds
 if source=='coinbase':
  url='https://api.exchange.coinbase.com/products/'+symbol+'/candles?'+urlencode({'granularity':seconds,'start':quality.stamp(dt.datetime.fromtimestamp(start,UTC)),'end':quality.stamp(dt.datetime.fromtimestamp(end,UTC))})
  raw=json.loads(connectors.fetch_payload(url)); data=[]
  if not isinstance(raw,list) or len(raw)>300:raise ValueError('invalid candle response')
  for x in raw:
   if len(x)!=6 or type(x[0])!=int or x[0]%seconds:raise ValueError('invalid candle schema')
   if start<=x[0]<end:data.append(bar(dt.datetime.fromtimestamp(x[0],UTC).isoformat(),seconds,x[3],x[2],x[1],x[4],x[5]))
 else:
  ticker=symbol if source=='massive-stock' else 'C:'+symbol
  count,span=(5,'minute') if seconds==300 else (1,'hour')
  url=f'https://api.massive.com/v2/aggs/ticker/{ticker}/range/{count}/{span}/{start*1000}/{end*1000-1}?'+urlencode({'adjusted':'false','sort':'asc','limit':50000})+'&'+connectors.massive_key()
  x=json.loads(connectors.fetch_payload(url));data=[]
  if x.get('status')!='OK' or x.get('ticker')!=ticker or x.get('next_url') or x.get('adjusted') is not False:raise ValueError('invalid or incomplete aggregates')
  for r in x.get('results',[]):
   ms=r['t']
   if type(ms)!=int or ms%1000:raise ValueError('invalid aggregate time')
   if start<=ms//1000<end and ms//1000+seconds<=end:data.append(bar(dt.datetime.fromtimestamp(ms/1000,UTC).isoformat(),seconds,r['o'],r['h'],r['l'],r['c'],r.get('v') if source=='massive-stock' else None))
 data.sort(key=lambda x:x['date'])
 if len(data)>240 or len({x['date'] for x in data})!=len(data):raise ValueError('duplicate or excessive bars')
 evidence=connectors._evidence.get()
 return {'id':id+':'+str(seconds),'instrument':s,'intervalSeconds':seconds,'historical':True,'received':db.now(),'evidenceHash':evidence[0],'evidenceUrl':evidence[1],'items':data,'adjustment':'unadjusted','coverage':'bounded requested UTC interval; gaps not filled'}

def indicators(rows):
 closes=[x['close'] for x in rows]; n=len(closes)
 # SMA over observed bars (not calendar days), no warmup fabrication.
 sma=lambda k:statistics.fmean(closes[-k:]) if n>=k else None
 rsi=None
 if n>=15:
  changes=[b-a for a,b in zip(closes,closes[1:])]; gain=statistics.fmean(max(d,0) for d in changes[:14]);loss=statistics.fmean(max(-d,0) for d in changes[:14])
  for d in changes[14:]:gain=(gain*13+max(d,0))/14;loss=(loss*13+max(-d,0))/14
  rsi=100-100/(1+gain/loss) if loss else (100 if gain else None)
 def ema(values,k):
  if len(values)<k:return []
  out=[statistics.fmean(values[:k])];alpha=2/(k+1)
  for v in values[k:]:out.append(alpha*v+(1-alpha)*out[-1])
  return out
 e12,e26=ema(closes,12),ema(closes,26);macd=[a-b for a,b in zip(e12[14:],e26)] if e26 else [];signal=ema(macd,9)
 true_ranges=[max(b['high']-b['low'],abs(b['high']-a['close']),abs(b['low']-a['close'])) for a,b in zip(rows,rows[1:])];atr=None
 if len(true_ranges)>=14:
  atr=statistics.fmean(true_ranges[:14])
  for x in true_ranges[14:]:atr=(atr*13+x)/14
 return {'sma20':sma(20),'sma50':sma(50),'ema12':e12[-1] if e12 else None,'ema26':e26[-1] if e26 else None,'rsi14':rsi,'macd':macd[-1] if macd else None,'macdSignal':signal[-1] if signal else None,'atr14':atr,'bars':n}

def backtest(rows,seconds,fast,slow,fee_bps):
 if not 2<=fast<slow<=100 or not 0<=fee_bps<=1000 or len(rows)<slow+2:raise ValueError('insufficient data or parameters')
 # Do not silently bridge gaps, closed sessions, or missing intervals.
 if any(quality.parse(b['date'])-quality.parse(a['date'])!=dt.timedelta(seconds=seconds) for a,b in zip(rows,rows[1:])):raise ValueError('non-contiguous series; backtest refused')
 fee=fee_bps/10000;cash=1.;qty=0.;peak=1.;drawdown=0.;trades=0;closes=[r['close'] for r in rows]
 for i in range(slow,len(rows)):
  # Only completed bars before this bar's open. No same-bar execution.
  desired=statistics.fmean(closes[i-fast:i])>statistics.fmean(closes[i-slow:i]);p=rows[i]['open']
  if desired and not qty:qty=cash/(p*(1+fee));cash=0;trades+=1
  elif not desired and qty:cash=qty*p*(1-fee);qty=0;trades+=1
  equity=cash+qty*rows[i]['close']*(1-fee);peak=max(peak,equity);drawdown=max(drawdown,1-equity/peak)
 equity=cash+qty*rows[-1]['close']*(1-fee)
 return {'historicalSimulation':True,'returnPct':(equity-1)*100,'maxDrawdownPct':drawdown*100,'tradeEvents':trades,'feeBpsPerSide':fee_bps,'start':rows[slow]['date'],'end':rows[-1]['end'],'assumptions':'long/cash, next bar open, no slippage except user fee, no dividends, no guarantee; terminal mark net of exit fee'}

# SEC filings: selected US GAAP facts, period and filed date preserved; never infer missing facts.
SEC_TAGS={'Assets':'USD','Liabilities':'USD','StockholdersEquity':'USD','NetIncomeLoss':'USD','RevenueFromContractWithCustomerExcludingAssessedTax':'USD','NetCashProvidedByUsedInOperatingActivities':'USD','EarningsPerShareDiluted':'USD/shares'}
def financial_ratios(facts):
 # Only same filing accession, period and currency. Ambiguous duplicate facts are omitted.
 groups={}
 for x in facts:
  if x['unit']!='USD':continue
  key=(x['accession'],x['start'],x['end'],x['filed'])
  groups.setdefault(key,{}).setdefault(x['tag'],set()).add(x['value'])
 out=[]
 for (accession,start,end,filed),g in groups.items():
  v={k:next(iter(values)) for k,values in g.items() if len(values)==1}
  pairs=(('liabilities/assets','Liabilities','Assets'),('equity/assets','StockholdersEquity','Assets')) if start is None else (('net margin','NetIncomeLoss','RevenueFromContractWithCustomerExcludingAssessedTax'),)
  for label,a,b in pairs:
   if a in v and b in v and v[b]>0:
    out.append({'ratio':label,'value':v[a]/v[b]*100,'unit':'%','start':start,'end':end,'filed':filed,'accession':accession})
 return sorted(out,key=lambda r:(r['filed'],r['end']),reverse=True)[:100]

def sec_facts(cik):
 if not re.fullmatch(r'\d{10}',cik):raise ValueError('CIK required')
 contact=os.getenv('EIP_SEC_USER_AGENT','')
 if not re.search(r'[^\s]+@[^\s]+\.[^\s]+',contact) or os.getenv('EIP_APPROVE_SEC')!='1':raise PermissionError('SEC approval and contact required')
 x=json.loads(connectors.fetch_payload('https://data.sec.gov/api/xbrl/companyfacts/CIK'+cik+'.json',{'User-Agent':contact,'Accept':'application/json'}))
 if int(x['cik'])!=int(cik):raise ValueError('CIK mismatch')
 out=[];today=quality.clock().date()
 for tag,unit in SEC_TAGS.items():
  facts=x.get('facts',{}).get('us-gaap',{}).get(tag,{}).get('units',{}).get(unit,[])
  for f in facts:
   if f.get('form') not in ('10-K','10-Q','10-K/A','10-Q/A'):continue
   filed=dt.date.fromisoformat(f['filed']);end=dt.date.fromisoformat(f['end']);start=dt.date.fromisoformat(f['start']) if f.get('start') else None
   if end>filed or filed>today or (start and start>end):continue
   acc=f['accn'];
   if not re.fullmatch(r'\d{10}-\d{2}-\d{6}',acc):continue
   out.append({'tag':tag,'unit':unit,'value':number(f['val']),'start':f.get('start'),'end':f['end'],'filed':f['filed'],'form':f['form'],'accession':acc,'url':f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace("-","")}/{acc}-index.html'})
 out.sort(key=lambda r:(r['filed'],r['end']),reverse=True)
 ev=connectors._evidence.get();return {'id':cik,'entity':x['entityName'],'historical':True,'received':db.now(),'evidenceHash':ev[0],'evidenceUrl':ev[1],'items':out[:250],'ratios':financial_ratios(out)}

def codal(symbol):
 if os.getenv('EIP_APPROVE_CODAL')!='1':raise PermissionError('Codal approval required')
 if not re.fullmatch(r'[\w\u0600-\u06ff]{1,30}',symbol):raise ValueError('invalid symbol')
 url='https://search.codal.ir/api/search/v2/q?'+urlencode({'Symbol':symbol,'PageNumber':1,'search':'true'})
 raw=connectors.fetch_payload(url,{'Accept':'application/json, application/xml'})
 if raw.lstrip().startswith(b'<'):
  root=ET.fromstring(raw);letters=[{z.tag.split('}')[-1]:z.text for z in el} for el in root.iter() if el.tag.split('}')[-1]=='CodalLetterHeaderDto']
  if not letters:raise ValueError('unrecognized Codal response or no letters')
 else:
  x=json.loads(raw);letters=x['Letters']
  if x.get('IsAttacker') is True:raise ValueError('access blocked')
 norm=lambda x: str(x).replace('ي','ی').replace('ك','ک').strip()
 out=[]
 for x in letters[:100]:
  if norm(x['Symbol'])!=norm(symbol):continue
  href=urljoin('https://www.codal.ir/',x['Url']);p=urlsplit(href)
  if p.scheme!='https' or p.hostname not in ('www.codal.ir','codal.ir') or p.username or p.password or not p.path.lower().startswith('/reports/'):continue
  # Preserve Jalali timestamp exactly. This is a filing archive, not a live news feed.
  published=x['PublishDateTime'];trace=str(x['TracingNo'])
  if not re.fullmatch(r'\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}',published) or not trace.isdecimal():continue
  out.append({'id':trace,'symbol':x['Symbol'],'company':x['CompanyName'],'title':x['Title'],'publishedSourceText':published,'url':href,'letterCode':x.get('LetterCode')})
 ev=connectors._evidence.get();return {'id':symbol,'historical':True,'received':db.now(),'evidenceHash':ev[0],'evidenceUrl':ev[1],'items':out}

def alpaca(source):
 """US SIP latest eligible trade; provider rules may differ from Massive last trade."""
 key=os.environ['ALPACA_API_KEY'];secret=os.environ['ALPACA_API_SECRET']
 url='https://data.alpaca.markets/v2/stocks/trades/latest?'+urlencode({'symbols':','.join(connectors.STOCKS),'feed':'sip','currency':'USD'})
 x=json.loads(connectors.fetch_payload(url,{'APCA-API-KEY-ID':key,'APCA-API-SECRET-KEY':secret}))
 if x.get('currency','USD')!='USD' or not isinstance(x.get('trades'),dict) or set(x['trades'])-set(connectors.STOCKS):raise ValueError('invalid Alpaca identity')
 rows=[];errors=[]
 for symbol,(metric,en,fa) in connectors.STOCKS.items():
  try:
   r=x['trades'][symbol];rows.append(connectors.point('stock',metric,en+' (Alpaca SIP eligible trade)',fa+' (معامله واجد شرایط SIP)','USD/share',r['p'],r['t'],source))
  except Exception as e:errors.append(symbol+': '+type(e).__name__)
 return rows,[],errors
