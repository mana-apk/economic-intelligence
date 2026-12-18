"""Local integration only; no external provider requests."""
import os,subprocess,sys,time,tempfile,urllib.request,json,datetime as dt,socket
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
url=f'http://127.0.0.1:{port}'; env=dict(os.environ,EIP_DATA_DIR=tempfile.mkdtemp(prefix='eip-browser-'),EIP_ADMIN_PASSWORD='browser-test-long-password',EIP_WORKER='0',EIP_PRODUCTION='0',EIP_PRIVATE_DATA='0');env.pop('DATABASE_URL',None);env.pop('EIP_ADMIN_TOTP_SECRET',None)
p=subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port',str(port),'--no-access-log'],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
 for _ in range(100):
  try:
   urllib.request.urlopen(url+'/health',timeout=.5).close();break
  except Exception:time.sleep(.1)
 else:raise RuntimeError('Local server did not start')
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox']);page=browser.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(url);page.get_by_text('داده جاری معتبر در دسترس نیست؛ مقدار جایگزین نمایش داده نمی‌شود.').wait_for();assert page.locator('.metric-value').count()==0
  page.evaluate("location.hash='settings'");page.get_by_placeholder('نام کاربری').fill('admin');page.get_by_placeholder('رمز عبور').fill('browser-test-long-password');page.get_by_role('button',name='ورود',exact=True).click();page.get_by_role('button',name='اجرای همه منابع فعال').wait_for()
  page.get_by_role('button',name='اجرای همه منابع فعال').click();page.get_by_text('queued',exact=False).wait_for();page.evaluate("location.hash='sources'");page.get_by_text('World Bank',exact=True).wait_for()
  page.evaluate("location.hash='quality'");page.get_by_text('Federal Reserve monetary releases',exact=True).wait_for()
  # Browser-only fixture deliberately close to expiry; not inserted in application DB.
  sent=False
  def market(route):
   global sent
   now=dt.datetime.now(dt.timezone.utc);obs=now-dt.timedelta(seconds=297);end=obs+dt.timedelta(seconds=300)
   items=[] if sent else [{'id':'fixture','en':'Expiry fixture','fa':'آزمون انقضا','unit':'USD','value':123,'source':'fixture','category':'crypto','sourceUrl':'https://example.com','observationDate':obs.isoformat(),'received':now.isoformat(),'expiresAt':end.isoformat(),'historical':False,'validation':'source_checked'}];sent=True;route.fulfill(json={'items':items,'asOf':now.isoformat(),'dataMode':'strict_real_only'})
  page.route('**/api/v1/markets/overview',market);page.route('**/api/v1/history?*',lambda r:r.fulfill(json={'historical':True,'items':[]}));page.evaluate("location.hash='overview'");page.get_by_text('آزمون انقضا',exact=True).wait_for();page.get_by_text('آزمون انقضا',exact=True).wait_for(state='detached',timeout=8000);assert page.locator('.metric-value').count()==0
  assert not page.evaluate("Object.keys(localStorage).some(k=>/token|cache|market/i.test(k))")
  page.get_by_role('button',name='EN',exact=True).click();page.get_by_text('No valid current data. No substitute value is displayed.').wait_for();assert page.evaluate('document.documentElement.dir')=='ltr';assert not errors,errors
  browser.close();print('Browser PASS: empty live DB, login, automation, registry, quality, expiry, no market cache, language toggle, no JS exceptions.')
finally:p.terminate();p.wait(timeout=15)
