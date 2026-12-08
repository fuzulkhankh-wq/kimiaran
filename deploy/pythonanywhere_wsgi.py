# ---------------------------------------------------------------------------
# فایل WSGI نمونه برای استقرار روی PythonAnywhere
#
# ۱) این فایل را در تب Web → WSGI configuration file کپی کنید
# ۲) مقدار USERNAME را با نام کاربری PythonAnywhere خود عوض کنید
# ۳) Virtualenv را روی /home/USERNAME/kimiaran/.venv تنظیم کنید
# ---------------------------------------------------------------------------

import os
import sys

USERNAME = 'USERNAME'
PROJECT_DIR = f'/home/{USERNAME}/kimiaran'

if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

os.chdir(PROJECT_DIR)

# server.py خودش فایل .env کنار پروژه را می‌خواند
from server import app as application  # noqa: E402,F401
