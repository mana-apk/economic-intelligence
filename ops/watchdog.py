"""Run from a separate always-on machine. Nonzero exit on failure; wire into alerting.
No external notification provider is silently configured.
"""
import argparse,json,urllib.request,urllib.parse,datetime as dt,sys
p=argparse.ArgumentParser();p.add_argument('origin');a=p.parse_args();u=urllib.parse.urlsplit(a.origin)
if u.scheme!='https' or not u.hostname or u.username or u.password or u.path not in ('','/') or u.query or u.fragment:raise SystemExit('Exact HTTPS origin required')
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**k):return None
try:
 req=urllib.request.Request(a.origin.rstrip('/')+'/api/v1/finance/monitor',headers={'Cache-Control':'no-cache','Accept':'application/json'})
 with urllib.request.build_opener(NoRedirect()).open(req,timeout=10) as res: x=json.loads(res.read(4096))
 stamp=dt.datetime.fromisoformat(x['checkedAt']);age=(dt.datetime.now(dt.timezone.utc)-stamp).total_seconds()
 if x['status']!='ok' or not x['workerAlive'] or not x['scheduleEnabled'] or x.get('overdueSources')!=0 or x.get('failedSources')!=0 or x.get('requiredSourcesWithoutQuotes')!=0 or not 0<=age<60:raise ValueError('degraded or stale health response')
 print('OK: worker heartbeat, schedule, source attempts, failure state and configured required live-source availability. Does not verify market data.')
except Exception as e:print('FAIL:',type(e).__name__,file=sys.stderr);sys.exit(1)
