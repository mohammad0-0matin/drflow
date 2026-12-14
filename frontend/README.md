# DrFlow Frontend (React + Vite + Tailwind CSS — Persian RTL)

رابط کاربری فارسی راست‌به‌چپ (`dir="rtl"`) پلتفرم **DrFlow** با دو بخش مجزای **پنل ادمین و سازمان (`Tenant & Admin Workspace`)** و **بخش کاربری و مراجعین (`User / Patient Experience`)**.

## ویژگی‌ها

- **فونت استاندارد فارسی (`Vazirmatn`)** و تم معنایی Shadcn/Tailwind با پشتیبانی کامل از **حالت روشن و تاریک** (`--background`, `--card`, `--primary`, `--border`, ...).
- **اتصال انحصاری از طریق API Gateway** (`VITE_API_GATEWAY_URL`، پیش‌فرض `http://localhost:8000`) همراه با ارسال خودکار هدرهای `X-Tenant-ID` و `X-Correlation-ID`.
- **حالت دموی تعاملی (Offline Fallback)**: در صورت در دسترس نبودن موقت Gateway، با داده‌های نمونه چندمستأجری بدون کرش قابل استفاده است.

## دستورات توسعه، تست و بیلد

```bash
npm install
npm test
npm run build
```
