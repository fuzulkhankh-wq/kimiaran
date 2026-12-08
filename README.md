# سامانه آزمایشگاه کیمیاآران

## اجرا
    pip install -r requirements.txt
    export ADMIN_PASSWORD='رمز-اولیه'      # اختیاری؛ وگرنه در کنسول چاپ می‌شود
    export SMTP_HOST=smtp.example.com SMTP_PORT=587 SMTP_USER=... SMTP_PASS=... SMTP_FROM=lims@example.com
    export HTTPS=1                          # پشت HTTPS (nginx)
    gunicorn -w 2 -b 127.0.0.1:8000 server:app
ورود اول: کاربر `admin` و رمز اولیه؛ سیستم بلافاصله تعویض رمز را می‌خواهد.
بدون SMTP_HOST، ایمیل‌ها فقط در کنسول سرور چاپ می‌شوند (رمز موقت هم در آن دیده می‌شود؛ فقط برای آزمایش).
در بیش از یک پردازش، محدودیت تلاش ورود در حافظه است؛ برای چند سرور از Redis استفاده کنید.
فایل `lims.db` و `.secret_key` را پشتیبان بگیرید.
