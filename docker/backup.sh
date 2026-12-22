#!/bin/sh
# km-backup [label]: online SQLite backup of app.db into data/backups (safe while the app runs).
# Keeps the newest $KM_BACKUP_KEEP files (default 14). Used nightly by cron and by Watchtower before an update.
set -e
DATA="${APP_DATA_DIR:-/app/backend/data}"
KEEP="${KM_BACKUP_KEEP:-14}"
mkdir -p "$DATA/backups"
if [ ! -f "$DATA/app.db" ]; then echo "no app.db yet, nothing to back up"; exit 0; fi
f="$DATA/backups/app-$(date +%Y%m%d-%H%M%S)${1:+-$1}.db"
python -c "import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close(); s.close()" "$DATA/app.db" "$f"
ls -1t "$DATA"/backups/app-*.db | tail -n +"$((KEEP + 1))" | xargs -r rm -f
echo "$f"
