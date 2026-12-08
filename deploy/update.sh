#!/usr/bin/env sh
# ---------------------------------------------------------------------------
# به‌روزرسانی سامانه کیمیاآران از GitHub
#
# استفاده:
#   sh deploy/update.sh
#
# این اسکریپت کد را با git pull به‌روزرسانی می‌کند و وابستگی‌های پایتون را
# در همان محیط مجازی پروژه نصب/به‌روزرسانی می‌کند.
# پس از اجرا، در تب Web پایتون‌آنیدرور دکمه Reload را بزنید.
# ---------------------------------------------------------------------------
set -eu

APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP_DIR"

if [ ! -d .git ]; then
  echo "خطا: پوشه $APP_DIR یک مخزن گیت نیست." >&2
  exit 1
fi

echo "→ دریافت تغییرات از GitHub..."
git pull --ff-only

echo "→ نصب/به‌روزرسانی وابستگی‌ها..."
if [ -x "$APP_DIR/.venv/bin/pip" ]; then
  "$APP_DIR/.venv/bin/pip" install -q -r requirements.txt
elif [ -x "$APP_DIR/.venv/Scripts/pip.exe" ]; then
  "$APP_DIR/.venv/Scripts/pip.exe" install -q -r requirements.txt
else
  echo "هشدار: محیط مجازی .venv پیدا نشد؛ pip install اجرا نشد." >&2
  echo "برای ساخت آن: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
fi

echo
echo "✓ کد به‌روزرسانی شد: $(git log --oneline -1)"
echo "حالا در تب Web روی دکمه Reload بزنید."
