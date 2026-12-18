# گزارش تست واقعی V0.2

محیط: Python 3.13، SQLite، FastAPI TestClient، Node.js 22. تست‌ها با داده ساختگی ایزوله انجام شده‌اند و هیچ داده ساختگی به پایگاه داده قابل تحویل اضافه نشده است.

| آزمون | نتیجه |
|---|---|
| pytest backend-tests | ۱۸ موفق |
| npm test | ۵ موفق |
| npm run build | موفق |
| Python compileall و node --check | موفق |
| HTTP پاسخ به فایل HTML، JS، CSS و WOFF2 نصب‌شده از آرشیو کاربر | موفق (TestClient، نه مرورگر) |
| Auth، RBAC، خروج، مالکیت گزارش | موفق در تست داخلی |
| مسیرهای خواندن همه دسته‌های بازار و بخش‌های اصلی | موفق در تست داخلی |
| جلوگیری از IP محلی/خصوصی و آدرس metadata، اعتبارسنجی URL | موفق در تست داخلی با DNS mock |
| پارس World Bank، ECB، RSS، JSON | موفق با پاسخ مصنوعی ایزوله، نه اتصال زنده |
| حذف تکرار، تغییر نسبی، تاریخچه | موفق در تست داخلی |
| Job، جلوگیری از تکرار، خطای جزئی، retry، cancel و تنظیم زمان‌بندی | موفق با Connector mock و اجرای مستقیم worker |
| تولید PDF، CSV، XLSX، JSON و دانلود مالک | موفق، با داده آزمایشی |
| هشدار و دستیار بدون AI خارجی | موفق در تست داخلی |
| اتصال خارجی واقعی World Bank | ناموفق: DNS محیط resolve نشد |
| تست رابط واقعی Chromium | مسدود: ERR_BLOCKED_BY_ADMINISTRATOR برای localhost |
| PostgreSQL / Docker / Nginx / GitHub / APK / AI خارجی / restore در VPS | اجرا نشده |

برای تکرار تست‌ها پس از نصب requirements-test.txt: `python -m pytest -q backend-tests`، `npm test`، `npm run build`. فایل `backend-tests/browser_live.py` سناریوی مرورگر است؛ نیازمند Chromium و سرور تست با تنظیمات مشخص (پورت 8765 و EIP_WORKER=0). در این محیط از مرحله بازکردن URL عبور نکرد.
