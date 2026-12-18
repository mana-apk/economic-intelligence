import subprocess,time,os
from playwright.sync_api import sync_playwright
server=subprocess.Popen(['node','scripts/serve.mjs'],stdout=subprocess.DEVNULL)
try:
 time.sleep(.5)
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
  ctx=browser.new_context(viewport={'width':1440,'height':1000}); page=ctx.new_page(); errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
  page.goto('http://127.0.0.1:4173/');page.locator('.metric').first.wait_for();assert page.locator('.metric').count()==4
  page.screenshot(path='/mnt/data/eip-preview.png',full_page=True)
  ids=['overview','iran','global','currency','gold','stock','crypto','real-estate','energy','banking','trade','budget','news','analysis','calendar','reports','alerts','history','sources','automation','chat','settings']
  for id in ids:
   page.evaluate('(id)=>location.hash=id',id);page.wait_for_timeout(100);assert page.locator('.nav-item.active').count()==1;assert not page.locator('.body').inner_text().startswith('دریافت اطلاعات ناموفق'),id;assert page.locator('.body .panel').count()>=1,id
  page.get_by_role('button',name='EN',exact=True).click();assert page.locator('html').get_attribute('dir')=='ltr';page.get_by_role('button',name='☀',exact=True).click();assert page.locator('html').get_attribute('data-theme')=='light'
  page.evaluate("location.hash='automation'");page.get_by_role('button',name='Start collection').click();assert 'simulated' in page.locator('table').inner_text()
  page.evaluate("location.hash='chat'");page.locator('textarea').fill('Test');page.get_by_role('button',name='Send',exact=True).click();assert 'Demo response' in page.locator('.chat-feed').inner_text()
  page.evaluate("location.hash='overview'");page.locator('.metric').first.wait_for();page.locator('.controls select').nth(1).select_option('7');page.locator('.chart svg').wait_for();page.locator('.controls select').nth(2).select_option('bar');assert page.locator('.chart rect').count()==7
  page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(100);assert page.evaluate('document.documentElement.scrollWidth <= innerWidth');page.get_by_role('button',name='☰').click();assert page.locator('.sidebar').is_visible();page.locator('.nav-item').filter(has_text='Currency Market').click();page.locator('.metric').first.wait_for();assert not page.locator('.sidebar').is_visible()
  page.evaluate('navigator.serviceWorker.ready');ctx.set_offline(True);page.reload();page.locator('.metric').first.wait_for();assert not errors,errors
  print('PASS: 22 routes, RTL/LTR, theme, chart range/bar, demo job/chat, mobile menu/no horizontal overflow, offline reload, no JS page errors.')
  browser.close()
finally:
 server.terminate();server.wait()
