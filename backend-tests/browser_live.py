from playwright.sync_api import sync_playwright
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox']);page=b.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://127.0.0.1:8765');page.wait_for_function("JSON.parse(localStorage.getItem('eip:prefs')||'{}').mode==='live'");page.wait_for_timeout(500)
 assert 'داده واقعی هنوز موجود نیست' in page.locator('body').inner_text();page.evaluate("document.fonts.ready");assert page.evaluate("document.fonts.check('16px Vazir','فارسی')")
 assert page.evaluate("getComputedStyle(document.body).fontFamily.includes('Vazir')")
 page.goto('http://127.0.0.1:8765/#settings');page.get_by_placeholder('نام کاربری').fill('admin');page.get_by_placeholder('رمز عبور').fill('browser-test-long-password');page.get_by_role('button',name='ورود به حساب').click();page.get_by_text('ورود موفق؛ نشست یک ساعته.').wait_for()
 page.evaluate("location.hash='sources'");page.get_by_text('World Bank',exact=True).wait_for();assert page.get_by_text('European Central Bank',exact=True).count()==1
 page.evaluate("location.hash='automation'");page.get_by_role('button',name='شروع جمع‌آوری').click();page.get_by_text('queued',exact=True).wait_for();assert not errors,errors
 print('Browser: live API detection, actual Vazir font, login, registry, queued collection; no JS exceptions.');b.close()
