"""Read-only smoke check; no claims about truth or trading readiness."""
import argparse,json,datetime as dt,os,urllib.request,urllib.parse
p=argparse.ArgumentParser();p.add_argument('origin');a=p.parse_args();u=urllib.parse.urlsplit(a.origin)
if u.scheme!='https' or not u.hostname or u.username or u.password or u.path not in ('','/') or u.query or u.fragment:raise SystemExit('Provide exact HTTPS origin')
base=a.origin.rstrip('/')+'/api/v1'; token=os.getenv('EIP_SESSION_TOKEN','')
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**k):return None
opener=urllib.request.build_opener(NoRedirect())
def get(path,auth=False):
 req=urllib.request.Request(base+path,headers={'Accept':'application/json',**({'Authorization':'Bearer '+token} if auth and token else {})});return json.loads(opener.open(req,timeout=15).read())
health=get('/health');assert health['version']=='0.6.0' and health['dataMode']=='strict_real_only';print('Service version and mode OK')
if not token:raise SystemExit('Set a short-lived EIP_SESSION_TOKEN to check private data; health alone does not establish data quality.')
q=get('/data-quality',True);m=get('/markets/overview',True)
parse=lambda x:dt.datetime.fromisoformat(x.replace('Z','+00:00'))
for row in m['items']:
 age=(parse(m['asOf'])-parse(row['observationDate'])).total_seconds();assert 0<=age<300 and not row['historical'] and row['validation']=='source_checked' and parse(row['expiresAt'])>parse(m['asOf']) and len(row['evidenceHash'])==64
print(json.dumps({'currentQuoteCount':len(m['items']),'conflicts':q['conflicts'],'sources':[{k:s.get(k) for k in ('id','active','status','lastUpdated','errors')} for s in q['sources']]},ensure_ascii=False,indent=2))
if not m['items']:raise SystemExit('NO CURRENT QUOTES: check credentials, market hours and source health. No live acceptance.')
print('Freshness schema check passed. Independently compare actual values and source timestamps before using.')
