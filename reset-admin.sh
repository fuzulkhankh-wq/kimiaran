#!/usr/bin/env bash
# بازنشانی رمز admin بدون از دست دادن داده‌ها
set -e
cd "$(dirname "$0")"

if [ -x ".venv/bin/python" ]; then
  PY=".venv/bin/python"
else
  PY="python3"
fi

"$PY" deploy/reset_admin.py "$@"
