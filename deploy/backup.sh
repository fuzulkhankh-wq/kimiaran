#!/usr/bin/env sh
# پشتیبان‌گیری امن از دیتابیس SQLite و پیوست‌ها
# استفاده:  sh deploy/backup.sh /path/to/backup-dir
set -eu

BACKUP_DIR="${1:-./backups}"
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
DB="${DB_PATH:-$APP_DIR/lims.db}"
UP="${UPLOAD_DIR:-$APP_DIR/uploads}"
STAMP="$(date +%Y%m%d-%H%M%S)"

mkdir -p "$BACKUP_DIR"

# روش امن برای SQLite در حال استفاده (در صورت نصب sqlite3)
if command -v sqlite3 >/dev/null 2>&1; then
  sqlite3 "$DB" ".backup '$BACKUP_DIR/lims-$STAMP.db'"
else
  cp "$DB" "$BACKUP_DIR/lims-$STAMP.db"
fi

if [ -d "$UP" ]; then
  tar -czf "$BACKUP_DIR/uploads-$STAMP.tar.gz" -C "$(dirname "$UP")" "$(basename "$UP")"
fi

echo "پشتیبان در $BACKUP_DIR ساخته شد."
