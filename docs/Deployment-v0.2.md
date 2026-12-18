# راهنمای استقرار V0.2

## بدون VPS
- محلی: راهنمای README، SQLite و یک پردازش Uvicorn. برای دسترسی از Android روی دستگاه دیگر به HTTPS و آدرس عمومی معتبر نیاز است؛ localhost گوشی سرور کامپیوتر نیست.
- میزبانی مدیریت‌شده: از Dockerfile یا دستور uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 1 --no-access-log استفاده کنید؛ دیسک پایدار برای SQLite یا PostgreSQL و فایل گزارش‌ها الزامی است. فقط یک نمونه worker فعال باشد. تنظیمات EIP_ADMIN_PASSWORD، EIP_ADMIN_USER و EIP_CORS_ORIGINS را در داشبورد میزبان به صورت Secret ثبت کنید. PUBLIC_BASE_URL آدرس HTTPS میزبان (بدون /api/v1) باشد. در صورت PostgreSQL، DATABASE_URL و requirements-postgres.txt را استفاده کنید. هیچ سرویس رایگان دائمی را تضمین نمی‌کنیم؛ سرویس‌های مدیریت‌شده ممکن است sleep، سهمیه یا هزینه داشته باشند. قیمت VPS/DB/مدل بسته به ارائه‌دهنده، منطقه و طرح است؛ بدون انتخاب ارائه‌دهنده عدد ثابت قابل اعلام نیست.
- GitHub Pages: فقط فرانت را با Web workflow منتشر کنید. در Settings رابط، Base URL بک‌اند HTTPS را وارد کنید. CORS بک‌اند شامل origin دقیق Pages مانند https://YOURNAME.github.io و https://localhost برای Capacitor باشد. APK از workflow قبلی ساخته می‌شود؛ پس از نصب، Base URL واقعی را در تنظیمات انتخاب کنید.
- برای فونت در اجرای GitHub، باید آرشیو اصلی کاربر به محیط build در ریشه پروژه برسد یا فایل‌ها توسط `scripts/install-fonts.py` از آن نصب شوند. بدون آرشیو، build به فونت fallback برمی‌گردد. فایل اصلی را تنها در صورتی به مخزن خود اضافه کنید که مجوز آن را دارید؛ در مخزن عمومی Secrets قرار ندهید. ZIP تحویلی فایل‌های فونت را بازتوزیع نمی‌کند.

## VPS
پیش‌نیاز: Linux، Docker Compose v2، Python3، دامنه و DNS. در پوشه پروژه، آرشیو اصلی فونت را کنار start.py قرار دهید.

```bash
python3 ops/setup-vps.py
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8000/health
```

setup-vps.py فایل .env را می‌سازد و رمز تصادفی تولید می‌کند. برای دریافت رمز مدیر، فایل .env را فقط روی سرور خود بخوانید. آن را منتشر نکنید. در صورت نیاز PUBLIC_BASE_URL=https://YOUR_DOMAIN و EIP_CORS_ORIGINS=https://YOUR_DOMAIN,https://localhost را در تنظیمات محیط وارد کنید. نمونه `ops/nginx.conf.example` نیازمند جایگزینی دامنه و گواهی Certbot است. Nginx با HTTPS به سرویس محلی 8000 وصل می‌شود؛ پورت 8000 به بیرون باز نیست. ابتدا DNS و SSL را راه‌اندازی کنید؛ قالب به دلیل نیاز به دامنه و گواهی واقعی خودکار نصب نشده است. پیکربندی Nginx را با nginx -t بررسی و سپس reload کنید. بک‌اند و دیتابیس در شبکه Docker داخلی هستند. در تولید rate limit و دسترسی ادمین را در لبه هم محدود کنید. از چند replica یا uvicorn workers>1 استفاده نکنید؛ صف این MVP قفل توزیع‌شده ندارد.

## GitHub Actions
در Settings → Secrets and variables → Actions، مقادیر EIP_API_URL (آدرس HTTPS به همراه /api/v1)، EIP_ADMIN_USER و EIP_ADMIN_PASSWORD را ثبت کنید. workflow collection سرور موجود را فراخوانی می‌کند و نتیجه را پیگیری می‌کند؛ GitHub به تنهایی DB یا FastAPI دائمی ندارد. از یکی از دو روش زمان‌بندی (درون بک‌اند یا GitHub) استفاده کنید تا دریافت اضافه رخ ندهد. تست و build و dependency audit workflow جدا هستند. استقرار خودکار سرور فعال نیست (نیازمند دسترسی و secrets واقعی). APK debug است و release signing باید جداگانه انجام شود.

## پشتیبان
محلی: `python -m backend.cli backup backups/eip.db` (پوشه backups را ابتدا بسازید؛ محیط virtualenv فعال باشد). فایل‌های runtime/reports و .env را نیز جدا و امن ذخیره کنید. بازیابی: سرور را متوقف کنید، سپس `python -m backend.cli restore backups/eip.db`. در VPS `bash ops/backup.sh` و برای بازگردانی `bash ops/restore.sh <dump> <files.tar.gz>`. برای زمان‌بندی روزانه، cron سرور را تنظیم کنید (مثلاً ساعت 02:00). نگهداری ۱۴ روز در اسکریپت. بکاپ‌ها حاوی داده شخصی و محرمانه هستند؛ خارج از سرور، رمزگذاری‌شده نگهداری شوند. آزمون بازیابی PostgreSQL انجام نشده.

## رفع خطا
- 401: نشست منقضی یا ورود انجام نشده؛ Settings → Login.
- 403: نقش viewer عملیات مدیریتی ندارد.
- داده خالی: از Automation جمع‌آوری را آغاز کنید؛ منبع ممکن است DNS، API یا مجوز لازم را نداشته باشد.
- نمودار سالانه خالی: بازه 5Y یا All را انتخاب کنید.
- وضعیت unverified: منبع صرفاً کاندید است و بدون Connector قابل فعال کردن نیست.
- CoinGecko: کلید در .env، سپس restart و فعال‌سازی منبع. قبل از استفاده شرایط و سهمیه را بررسی کنید.
- خطای فونت: آرشیو اصلی را کنار start.py قرار دهید و python scripts/install-fonts.py سپس npm run build (یا start.py) را اجرا کنید.
- دانلود گزارش: لینک بعد از ۱۲۰ ثانیه منقضی است؛ دوباره درخواست دهید.
- AI خارجی: EIP_AI_ENABLED=1 و نام مدل و کلید همان ارائه‌دهنده در .env. هیچ کلید پیش‌فرض وجود ندارد؛ استفاده می‌تواند هزینه‌دار باشد. اتصال سرویس‌ها در این محیط تأیید نشده. سؤال و مشاهدات منتخب به ارائه‌دهنده ارسال می‌شوند؛ قبل از فعال‌سازی سیاست حریم خصوصی را بررسی کنید.
