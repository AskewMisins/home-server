#!/bin/bash
# Every night: the settings of all apps, in one dated file. Keeps 14 days.
set -euo pipefail
WHAT="/home/yourname/docker"        # the folder with all your apps
DRIVE="/media/media2"               # the drive for the backups
TO="$DRIVE/backups"

mountpoint -q "$DRIVE" || { echo "The backup drive is missing"; exit 1; }
mkdir -p "$TO"
WORK=$(mktemp -d -p "$TO"); trap 'rm -rf "$WORK"' EXIT
mkdir "$WORK/docker" "$WORK/databases"

# 1. everything, except databases and what can be downloaded again (those folders stay, but empty)
rsync -a --exclude='*.db' --exclude='*.db-*' --exclude='*.sqlite3' --exclude='*.sqlite3-*' \
  --exclude='ollama/*' --exclude='cache/*' --exclude='postgres/*' "$WHAT/" "$WORK/docker/" || [ $? = 24 ]

# 2. a safe copy of every SQLite database
cd "$WHAT"
while IFS= read -r -d '' f; do
  mkdir -p "$WORK/docker/$(dirname "$f")"
  timeout 90 sqlite3 "$f" ".backup '$WORK/docker/$f'" || { echo "$f" >> "$WORK/missed.txt"; continue; }
  chown --reference="$f" "$WORK/docker/$f"; chmod --reference="$f" "$WORK/docker/$f"   # the app must own it, also after a restore
done < <(find . \( -name '*.db' -o -name '*.sqlite3' \) -type f -print0)

# 3. ask every PostgreSQL database for a copy (one that is switched off can't answer and is reported)
for c in $(docker ps -a --format '{{.Names}} {{.Image}}' | awk '$2 ~ /postgres/ {print $1}'); do
  docker exec "$c" sh -c 'pg_dumpall -U "$POSTGRES_USER"' | gzip > "$WORK/databases/$c.sql.gz" \
    || { echo "$c" >> "$WORK/missed.txt"; rm -f "$WORK/databases/$c.sql.gz"; }
done

# 4. pack it, look if it can be read, and only then throw the old ones away
FILE="$TO/settings-$(date +%F).tar.gz"
tar -czf "$FILE" -C "$WORK" docker databases
tar -tzf "$FILE" > /dev/null
chmod 600 "$FILE"
find "$TO" -maxdepth 1 -name 'settings-*.tar.gz' -mtime +14 -delete
if [ -f "$WORK/missed.txt" ]; then echo "Made, but without:"; cat "$WORK/missed.txt"; exit 1; fi
echo "$(date '+%F %T') OK $(du -h "$FILE" | cut -f1)"
