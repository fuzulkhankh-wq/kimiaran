#!/usr/bin/env bash
# اجرای لوکال سامانه کیمیاآران برای تست
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] python3 not found. Install Python 3.10+ first."
  exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
  echo "Creating local virtual environment..."
  python3 -m venv .venv
fi

if [ ! -f ".venv/.deps-installed" ]; then
  echo "Installing required packages (first run only, needs internet)..."
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt
  touch .venv/.deps-installed
fi

if [ ! -f ".env" ]; then
  cp .env.example .env
fi

echo ""
echo "============================================================"
echo "  Kimiaran LIMS:  http://127.0.0.1:8000"
echo "  Login: admin / admin  (change the password on first login)"
echo "  Stop with Ctrl+C"
echo "============================================================"
echo ""

# باز کردن مرورگر در مک/لینوکس (اگر ممکن باشد)
if command -v xdg-open >/dev/null 2>&1; then
  (xdg-open "http://127.0.0.1:8000" >/dev/null 2>&1 &)
elif command -v open >/dev/null 2>&1; then
  (open "http://127.0.0.1:8000" >/dev/null 2>&1 &)
fi

.venv/bin/python server.py
