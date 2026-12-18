# انتشار و رفع اشکال

## وب
- اگر Workflow دیده نمی‌شود، بررسی کنید پوشه `.github/workflows` واقعاً در شاخه main است و Actions فعال است.
- اگر Pages خطا می‌دهد، Source را GitHub Actions انتخاب کنید، مجوز Pages مخزن و تنظیمات محیط github-pages را بررسی کنید.
- اگر سایت باز می‌شود ولی Backend خطا می‌دهد، Base URL، HTTPS، CORS، پاسخ `/health` و دسترسی توکن را با تیم Backend بررسی کنید. حالت آزمایشی باید مستقل از Backend در دسترس باشد.
- در صورت تغییر فایل‌های PWA نسخه CACHE در `public/sw.js` را افزایش دهید. داده‌های محلی از Settings قابل پاک کردن هستند.

## Android
Workflow ابتدا وابستگی‌های پین‌شده Capacitor را نصب می‌کند؛ `npx cap add android` پروژه بومی و Gradle Wrapper را ایجاد می‌کند، `npx cap sync android` خروجی وب را وارد می‌کند، سپس Gradle فایل Debug APK را می‌سازد. اگر Dependency Security Check خطا دهد، نسخه‌ها باید پس از بررسی تیم توسعه به‌روزرسانی شوند. lockfile اندروید پس از اجرای موفق CI در artifact جداگانه قرار می‌گیرد؛ آن را به `android-build/package-lock.json` منتقل کنید و پس از آن در Workflow از `npm ci` استفاده کنید.

در اولین اجرا، CI باید واقعاً موفق شود؛ این محیط امکان دانلود وابستگی‌های npm یا Android SDK ندارد. آیکون PWA آماده است ولی آیکون و Splash اختصاصی Native و Push هنوز اضافه نشده‌اند.

## Release و امضای امن (راهنمای مرحله بعد، اجرا نشده)
نسخه Release باید با keystore خصوصی امضا شود. تیم توسعه یک keystore با `keytool` ایجاد کند و نسخه پشتیبان رمزگذاری‌شده خارج از GitHub نگه دارد. در Settings > Secrets and variables > Actions مقادیر `ANDROID_KEYSTORE_B64`، `ANDROID_KEYSTORE_PASSWORD`، `ANDROID_KEY_ALIAS` و `ANDROID_KEY_PASSWORD` را به عنوان Secrets ذخیره کنید. در Workflow انتشار جداگانه، keystore فقط در runner موقت از Base64 بازیابی و Gradle signingConfigs از متغیرهای محیطی تغذیه شود؛ سپس assembleRelease و apksigner verify اجرا شوند. رمز یا فایل keystore را هرگز commit نکنید. دسترسی Workflow انتشار به Secrets را به شاخه‌ها و محیط‌های تأییدشده محدود کنید. Workflow فعلی فقط Debug می‌سازد؛ Release خودکار هنوز آماده نیست.
