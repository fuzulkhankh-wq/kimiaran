# استقرار رایگان روی PythonAnywhere

برای تست مشتری، پلن **Beginner (رایگان)** PythonAnywhere گزینه مناسب‌تری از Render است، چون:

- فایل `lims.db` و پوشه `uploads/` روی دیسک **پایدار** (۵۱۲ مگابایت) می‌مانند و با ری‌استارت پاک نمی‌شوند.
- یک وب‌اپ رایگان با آدرس `https://USERNAME.pythonanywhere.com` و SSL رایگان می‌دهد.
- برای ترافیک کم و تست مشتری کافی است.

محدودیت‌های پلن رایگان:

- فقط یک وب‌اپ و ۵۱۲ مگابایت فضا
- بدون دامنه اختصاصی (آدرس `pythonanywhere.com`)
- خروجی اینترنت محدود است؛ بنابراین ارسال ایمیل SMTP کار نمی‌کند (اعلان‌های درون‌سامانه‌ای کار می‌کنند)
- ممکن است درخواست اول کمی کند باشد
- وب‌اپ رایگان پس از مدت طولانی بی‌استفاده بودن غیرفعال می‌شود

---

## گام‌به‌گام

### ۱. ساخت حساب

در <https://www.pythonanywhere.com/registration/register/beginner/> حساب رایگان بسازید.

### ۲. دریافت کد از GitHub

در داشبورد، **Consoles → Bash** را باز کنید و اجرا کنید:

```bash
git clone https://github.com/fuzulkhankh-wq/kimiaran.git
cd kimiaran
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### ۳. فایل تنظیمات

```bash
cp .env.example .env
nano .env
```

حداقل این مقادیر را تنظیم کنید (USERNAME را جایگزین کنید):

```ini
SECRET_KEY=یک-رشته-تصادفی-طولانی
ADMIN_PASSWORD=رمز-اولیه-دلخواه
PUBLIC_URL=https://USERNAME.pythonanywhere.com
BASE_URL=https://USERNAME.pythonanywhere.com
HTTPS=1
TRUST_PROXY=1
LAB_TZ=Asia/Tehran
```

> سرورهای PythonAnywhere ساعت UTC دارند؛ `LAB_TZ=Asia/Tehran` باعث می‌شود تاریخ و ساعت ثبت‌شده و نمایش شمسی درست باشد.

### ۴. ساخت وب‌اپ

1. تب **Web** → **Add a new web app**
2. **Manual configuration** را انتخاب کنید (نه Flask wizard)
3. نسخه Python را انتخاب کنید (مثلاً 3.12)
4. در بخش **Code**:
   - **Source code:** `/home/USERNAME/kimiaran`
   - **Working directory:** `/home/USERNAME/kimiaran`
5. در بخش **Virtualenv**:
   - `/home/USERNAME/kimiaran/.venv`
6. روی لینک **WSGI configuration file** کلیک کنید و محتوای فایل `deploy/pythonanywhere_wsgi.py` این پروژه را جای‌گذاری کنید. فقط `USERNAME` را عوض کنید.

### ۵. فایل‌های استاتیک (سرعت بهتر)

در بخش **Static files**:

| URL | Directory |
|---|---|
| `/static/` | `/home/USERNAME/kimiaran/static/` |

### ۶. اجرا

دکمه **Reload** را بزنید. سایت روی این آدرس بالا می‌آید:

```
https://USERNAME.pythonanywhere.com
```

ورود اول با کاربر `admin` و رمز `ADMIN_PASSWORD` انجام می‌شود و سامانه تغییر رمز را اجباری می‌کند.

### ۷. به‌روزرسانی بعدی

هر بار کد روی GitHub تغییر کرد، در Bash console:

```bash
cd ~/kimiaran
git pull
source .venv/bin/activate
pip install -r requirements.txt   # فقط اگر requirements عوض شده
```

یا از اسکریپت آماده استفاده کنید:

```bash
cd ~/kimiaran
sh deploy/update.sh
```

سپس در تب Web دکمه **Reload** را بزنید.

---

## پشتیبان‌گیری

از تب **Files** یا Bash:

```bash
cd ~/kimiaran
sqlite3 lims.db ".backup 'backup-$(date +%F).db'"
tar -czf uploads-$(date +%F).tar.gz uploads
```

فایل‌های پشتیبان را دانلود و جای دیگری نگه دارید.

---

## گزینه‌های دیگر

| پلتفرم | هزینه | دیسک پایدار | مناسب برای |
|---|---|---|---|
| **PythonAnywhere Beginner** | رایگان | ✅ (۵۱۲MB) | تست مشتری، استفاده سبک |
| Render Free | رایگان | ❌ (با ری‌استارت پاک می‌شود) | دموی سریع بدون اهمیت داده |
| Oracle Cloud Always Free | رایگان (نیاز به کارت) | ✅ | استفاده واقعی و بلندمدت |
| Hugging Face Spaces | رایگان | ❌ | دموی عمومی موقت |
| Koyeb | از ۲۹ دلار | ✅ | تولیدی |

> برای استفاده واقعی و دائمی، بعداً سرور خودتان یا Oracle Cloud Always Free را انتخاب کنید؛ Docker و systemd این پروژه آماده است.
