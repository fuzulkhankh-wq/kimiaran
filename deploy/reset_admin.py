"""
بازنشانی رمز یک کاربر (پیش‌فرض: admin) بدون از دست دادن داده‌ها.

استفاده:
    python deploy/reset_admin.py
    python deploy/reset_admin.py admin mynewpassword

پس از اجرا، کاربر باید در اولین ورود رمز را دوباره تغییر دهد.
"""
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)

# خروجی کنسول ویندوز ممکن است فارسی را پشتیبانی نکند
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

# همان تنظیمات server.py: فایل .env کنار پروژه خوانده می‌شود
try:
    from dotenv import load_dotenv

    load_dotenv(os.path.join(BASE, '.env'))
except Exception:
    pass

from werkzeug.security import generate_password_hash  # noqa: E402

DB_PATH = os.environ.get('DB_PATH', os.path.join(BASE, 'lims.db'))
if not os.path.isabs(DB_PATH):
    DB_PATH = os.path.join(BASE, DB_PATH)

username = (sys.argv[1] if len(sys.argv) > 1 else 'admin').strip() or 'admin'
new_password = sys.argv[2] if len(sys.argv) > 2 else 'admin'

if not os.path.exists(DB_PATH):
    print(f'[ERROR] دیتابیس پیدا نشد: {DB_PATH}')
    print('یعنی هنوز برنامه اجرا نشده است؛ کافی است run.bat را اجرا کنید.')
    sys.exit(1)

con = sqlite3.connect(DB_PATH)
try:
    row = con.execute('select u from users where u=?', (username,)).fetchone()
    if not row:
        print(f'[ERROR] کاربر «{username}» در دیتابیس وجود ندارد.')
        print('کاربران موجود:', ', '.join(r[0] for r in con.execute('select u from users').fetchall()))
        sys.exit(1)
    con.execute('update users set h=?, must=1, active=1 where u=?',
                (generate_password_hash(new_password), username))
    con.commit()
finally:
    con.close()

print(f'✓ رمز کاربر «{username}» بازنشانی شد.')
print(f'  رمز موقت: {new_password}')
print('  در اولین ورود، سامانه تغییر رمز را اجباری می‌کند.')
