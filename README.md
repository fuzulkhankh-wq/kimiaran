# سامانه آزمایشگاه کیمیاآران (Kimiaran LIMS)

سامانه تحت وب ثبت درخواست آزمون، گردش کار تایید چندمرحله‌ای، ثبت نتایج، پیوست فایل، گفتگو، اعلان، پیش‌فاکتور و گزارش چاپی.

- بک‌اند: Python / Flask + SQLite
- فرانت‌اند: HTML + CSS + JavaScript خالص (RTL، بدون build)
- خروجی اکسل واقعی (`xlsx`) با openpyxl و خروجی CSV
- آماده اجرا روی ویندوز برای تست و روی سرور لینوکس با Gunicorn + Nginx یا Docker

---

## امکانات

- **نقش‌ها:** QC، تحقیق و توسعه (R&D)، مهندسی فروش، سرپرست آزمایشگاه، مسئول آزمون، کارشناس آزمایشگاه
- **گردش کار ۷ مرحله‌ای:** ثبت درخواست ← بررسی سرپرست ← ارجاع به کارشناس ← ثبت نتیجه ← بررسی مسئول آزمون ← بررسی سرپرست ← تایید/مشاهده مشتری ← بایگانی
- **کارتابل نقش‌محور:** هر کاربر فقط موارد مرتبط خودش را می‌بیند؛ فوری‌ها بالاتر نمایش داده می‌شوند
- **جستجوی سراسری:** شماره، مشتری، بچ، آزمون، توضیحات، نتایج، رویدادها و متن گفتگوها
- **پیوست فایل:** حداکثر ۱۵ مگابایت، با کنترل نوع فایل و دسترسی نقش‌محور
- **گفتگو:** پیام مشتری/تیم و «یادداشت داخلی» مخفی از مشتری
- **اعلان درون‌سامانه‌ای + ایمیل اختیاری** (بدون SMTP فقط در کنسول چاپ می‌شود)
- **پیش‌فاکتور/صورت‌حساب:** صدور، پرداخت، لغو و چاپ
- **گزارش چاپی نتیجه آزمون** با امکان ذخیره PDF از مرورگر
- **مدیریت کاربران و کاتالوگ آزمون‌ها** توسط سرپرست
- **تاریخ شمسی در همه‌جا:** نمایش، فیلترها، فرم‌ها، تقویم شمسی، گزارش چاپی و خروجی اکسل/CSV
- **امنیت:** هش رمز، CSRF، محدودیت تلاش ورود، هدرهای امنیتی، نشست امضاشده، تغییر اجباری رمز اولیه

---

## اجرای سریع (ویندوز)

```powershell
cd C:\path\to\kimiaran
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env      # سپس مقادیر را ویرایش کنید
.\.venv\Scripts\python.exe server.py
```

سایت روی <http://127.0.0.1:8000> بالا می‌آید.

- کاربر اول: `admin`
- اگر `ADMIN_PASSWORD` در `.env` تنظیم شده باشد همان رمز اولیه است؛ در غیر این صورت در کنسول سرور چاپ می‌شود.
- در اولین ورود، سامانه تغییر رمز را اجباری می‌کند.

## اجرای سریع (لینوکس / سرور)

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
nano .env
gunicorn --preload -w 2 --threads 4 -b 127.0.0.1:8000 server:app
```

---

## تنظیمات (`.env`)

| متغیر | توضیح |
|---|---|
| `DB_PATH` | مسیر فایل دیتابیس، پیش‌فرض `lims.db` |
| `UPLOAD_DIR` | مسیر پیوست‌ها، پیش‌فرض `uploads` |
| `SECRET_KEY` | کلید امضای نشست؛ خالی باشد به‌صورت خودکار ساخته می‌شود |
| `ADMIN_PASSWORD` | رمز اولیه `admin` در اولین اجرا |
| `PUBLIC_URL` / `BASE_URL` | آدرس عمومی برای لینک ایمیل‌ها |
| `HTTPS=1` | کوکی نشست فقط روی HTTPS ارسال شود |
| `TRUST_PROXY=1` | خواندن IP واقعی از هدرهای Nginx/Cloudflare |
| `MAX_FILE_MB` | سقف حجم هر فایل (پیش‌فرض ۱۵) |
| `LAB_TZ` | منطقه زمانی ثبت تاریخ‌ها؛ پیش‌فرض `Asia/Tehran` (برای ساعت سیستم `local`) |
| `LAB_TZ_OFFSET` | اختلاف زمانی جایگزین به دقیقه اگر `zoneinfo` در دسترس نبود (پیش‌فرض ۲۱۰ = +۳:۳۰) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM`, `SMTP_TLS` | ارسال ایمیل؛ خالی بودن `SMTP_HOST` یعنی فقط چاپ در کنسول |

---

## نقش‌ها و دسترسی‌ها

| نقش | کلید | کارهای اصلی |
|---|---|---|
| QC | `qc` | ثبت درخواست، پیگیری، تایید/رد نتیجه، گفتگو |
| تحقیق و توسعه | `rd` | ثبت درخواست با فرمول/ترکیب |
| مهندسی فروش | `se` | ثبت درخواست مشتری خارجی/داخلی |
| سرپرست آزمایشگاه | `sup` | بررسی و ارجاع، تایید نهایی، مدیریت کاربران و کاتالوگ |
| مسئول آزمون | `off` | تایید تحویل نمونه، ارجاع به کارشناس، بررسی نتیجه |
| کارشناس آزمایشگاه | `an` | ثبت نتیجه پارامترها و ارسال برای بررسی |

ثبت‌نام آزاد فقط برای واحدهای مشتری (QC، R&D، مهندسی فروش) فعال است. حساب کارکنان را سرپرست می‌سازد.

---

## تست‌ها

```powershell
.\.venv\Scripts\python.exe -m unittest -v tests.test_flow
```

تست خودکار شامل: ورود و تغییر رمز، ثبت‌نام مشتری، ثبت درخواست، تمام انتقال‌های گردش کار، جستجو، خروجی اکسل، آپلود/دانلود فایل، گفتگو و یادداشت داخلی، پیش‌فاکتور، جداسازی دسترسی مشتریان و ویرایش کاتالوگ است.

---

## استقرار روی سرور با Nginx + systemd

1. پروژه را در `/opt/kimiaran` قرار دهید و مالکیت را به کاربر سرویس بدهید:
   ```bash
   sudo mkdir -p /opt/kimiaran && sudo chown -R www-data:www-data /opt/kimiaran
   ```
2. محیط مجازی و وابستگی‌ها:
   ```bash
   cd /opt/kimiaran
   sudo -u www-data python3 -m venv .venv
   sudo -u www-data .venv/bin/pip install -r requirements.txt
   sudo -u www-data cp .env.example .env
   ```
3. `.env` را ویرایش کنید: `SECRET_KEY`، `ADMIN_PASSWORD`، `PUBLIC_URL`، `HTTPS=1`، `TRUST_PROXY=1`.
4. سرویس systemd:
   ```bash
   sudo cp deploy/kimiaran.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now kimiaran
   ```
5. Nginx: فایل `deploy/nginx.conf` را در `conf.d` کپی و `server_name` و گواهی TLS را تنظیم کنید.
6. برای HTTPS رایگان: `certbot --nginx -d lims.example.com`.

### Docker

```bash
cp .env.example .env
docker compose up -d --build
```

داده‌ها در volume با نام `lims-data` (دیتابیس و پیوست‌ها) نگهداری می‌شوند. برای HTTPS، گواهی‌ها را در `deploy/certs/` بگذارید و بلوک SSL فعال در `deploy/nginx.conf` را از حالت کامنت خارج کنید.

### استقرار رایگان برای تست مشتری

برای تست سریع بدون هزینه، **PythonAnywhere پلن Beginner** پیشنهاد می‌شود؛ دیسک پایدار دارد و داده‌های SQLite با ری‌استارت پاک نمی‌شوند. راهنمای کامل: [`deploy/PYTHONANYWHERE.md`](deploy/PYTHONANYWHERE.md)

خلاصه: مخزن را در Bash console کلون کنید، `.env` بسازید، یک وب‌اپ Manual با virtualenv پروژه بسازید و محتوای `deploy/pythonanywhere_wsgi.py` را در فایل WSGI قرار دهید.

> Render Free برای دموی سریع راحت‌تر است، اما فایل SQLite و پیوست‌ها با هر ری‌استارت/دیپلوی پاک می‌شوند.

### به‌روزرسانی نسخه روی سرور

پس از هر تغییر در GitHub، روی سرور فقط این را اجرا کنید:

```bash
cd ~/kimiaran
sh deploy/update.sh
```

اسکریپت خودش `git pull` و `pip install -r requirements.txt` را انجام می‌دهد. سپس در تب **Web** دکمه **Reload** را بزنید. فایل‌های `lims.db`، `uploads/` و `.env` دست‌نخورده می‌مانند.

---

## پشتیبان‌گیری

```bash
sh deploy/backup.sh /var/backups/kimiaran
```

یا دستی:

- دیتابیس: `sqlite3 lims.db ".backup 'backup.db'"`
- پیوست‌ها: کل پوشه `uploads/`

پوشه `uploads/`، فایل `lims.db`، `.env` و `.secret_key` را در git قرار ندهید (در `.gitignore` هستند).

---

## انتشار روی GitHub

```bash
git add .
git commit -m "LIMS: workflow, search/export, files, messages, invoices, docs"
git branch -M main
git remote add origin https://github.com/USERNAME/kimiaran.git
git push -u origin main
```

اگر مخزن از قبل ساخته شده و remote دارد، فقط `git push` کافی است. برای اجرای آزمایشی سریع، می‌توانید از Render/Railway استفاده کنید؛ `Procfile` آماده است:

```
web: gunicorn --preload -w 2 --threads 4 -b 0.0.0.0:$PORT server:app
```

> روی سرویس‌های ابری موقت، فایل SQLite با هر بازاستقرار ممکن است پاک شود. برای تست کوتاه‌مدت مناسب است؛ برای استفاده واقعی، سرور خودتان با دیسک پایدار یا داکر را توصیه می‌کنیم.

---

## ساختار پروژه

```
server.py              بک‌اند Flask (API، احراز هویت، گردش کار، خروجی)
static/index.html      پوسته SPA
static/app.css         استایل RTL و ریسپانسیو
static/app.js          منطق رابط کاربری
static/print.js        چاپ صفحات
static/logo.svg        لوگو
tests/test_flow.py     تست خودکار گردش کار کامل
deploy/                nginx، systemd، اسکریپت پشتیبان
Dockerfile             تصویر داکر
docker-compose.yml     اجرای داکری همراه Nginx
```

---

## نکات عملیاتی

- برای چند سرور/چند پردازش سنگین، محدودیت تلاش ورود در حافظه تقریبی است؛ در صورت نیاز از Redis استفاده کنید.
- ارسال ایمیل اختیاری است؛ بدون SMTP، همه متن‌ها در لاگ سرور ثبت می‌شوند.
- فایل‌های پیوست در `UPLOAD_DIR` ذخیره می‌شوند و دانلود آن‌ها فقط با احراز هویت و مجوز درخواست انجام می‌شود.
- گزارش چاپی از مرورگر با «چاپ / ذخیره PDF» قابل ذخیره است.
