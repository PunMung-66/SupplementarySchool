#!/bin/sh
# km-backup [label]: back up into data/backups (on the server: /opt/kru-muay/backups, a folder outside the volume)
#   app-<time>[-label].db       online SQLite backup of app.db (safe while the app runs)
#   files-<time>[-label].tar.gz student photos/ and the uploaded logo
# Keeps the newest $KM_BACKUP_KEEP of each (default 14). Run nightly by cron and by Watchtower before an update.
set -e
DATA="${APP_DATA_DIR:-/app/backend/data}"
KEEP="${KM_BACKUP_KEEP:-14}"
OUT="$DATA/backups"
mkdir -p "$OUT"
if [ ! -w "$OUT" ]; then
  echo "km-backup: cannot write $OUT. On the server run: sudo chown 1000:1000 /opt/kru-muay/backups" >&2
  exit 1
fi
if [ ! -f "$DATA/app.db" ]; then echo "no app.db yet, nothing to back up"; exit 0; fi
stamp="$(date +%Y%m%d-%H%M%S)${1:+-$1}"

python -c "import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close(); s.close()" \
  "$DATA/app.db" "$OUT/app-$stamp.db"
echo "$OUT/app-$stamp.db"

files=""
for f in photos logo.png logo.svg; do [ -e "$DATA/$f" ] && files="$files $f"; done
if [ -n "$files" ]; then
  # shellcheck disable=SC2086
  tar -czf "$OUT/files-$stamp.tar.gz" -C "$DATA" $files
  echo "$OUT/files-$stamp.tar.gz"
fi

for kind in app files; do
  ls -1t "$OUT"/$kind-* 2>/dev/null | tail -n +"$((KEEP + 1))" | xargs -r rm -f
done
