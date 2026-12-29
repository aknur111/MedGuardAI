#!/usr/bin/env bash
# Backup of the MedGuard database with a tested restore (MED-55, NFR-16).
#
#   backup.sh once      make one backup now and test it
#   backup.sh nightly   the same every night at BACKUP_HOUR; also at the start when the
#                       newest backup is older than a day (the laptop was off at night)
#
# Every backup is restored into a separate database, and the number of rows of every
# table is compared with the original. Only a backup that passes gets its final name.
#
# The connection comes from PGHOST, PGUSER, PGPASSWORD and PGDATABASE; docker-compose.yml
# sets them. The user must be allowed to create a database.
set -euo pipefail

dir="${BACKUP_DIR:-/backups}"
hour="${BACKUP_HOUR:-2}"
keep="${BACKUP_KEEP:-14}"
source_db="${PGDATABASE:?set PGDATABASE}"
check_db="${source_db}_restore_check"
umask 077 # patient data: only the owner reads the files

say() { echo "$(date '+%F %T') $*"; }

# One line per table: "schema.table rows". Reads the given database.
count_rows() {
  psql -X -v ON_ERROR_STOP=1 -qAt -d "$1" <<SQL
begin isolation level repeatable read read only;
${2:-}
select format('select %L, count(*) from %I.%I;', schemaname || '.' || tablename, schemaname, tablename)
  from pg_tables where schemaname not in ('pg_catalog', 'information_schema')
  order by 1 \gexec
commit;
SQL
}

drop_check_db() { dropdb --if-exists --force "$check_db" 2>/dev/null; }

snapshot_pid=""
finish() {
  [ -n "$snapshot_pid" ] && kill "$snapshot_pid" 2>/dev/null || true
  rm -f "$dir"/*.partial
  drop_check_db || true
}

once() (
  set -euo pipefail
  trap finish EXIT
  mkdir -p "$dir"
  name="$dir/${source_db}_$(date '+%Y-%m-%d_%H%M%S').dump"

  # The dump and the row counts read the same snapshot, so records that doctors add
  # meanwhile do not make the comparison fail.
  coproc SNAPSHOT { psql -X -qAt -v ON_ERROR_STOP=1; }
  snapshot_pid="$SNAPSHOT_PID"
  echo "begin isolation level repeatable read read only; select pg_export_snapshot();" >&"${SNAPSHOT[1]}"
  read -r -t 30 snapshot <&"${SNAPSHOT[0]}"

  pg_dump -Fc --snapshot="$snapshot" -f "$name.partial"
  before="$(count_rows "$source_db" "set transaction snapshot '$snapshot';")"

  drop_check_db
  createdb "$check_db"
  pg_restore --exit-on-error --no-owner -d "$check_db" "$name.partial"
  after="$(count_rows "$check_db")"

  if [ -z "$before" ] || [ "$before" != "$after" ]; then
    say "FAILED: the restored copy differs from the database"
    diff <(echo "$before") <(echo "$after") || true
    exit 1
  fi
  mv "$name.partial" "$name"
  say "OK: $name, $(du -h "$name" | cut -f1), $(echo "$before" | wc -l) tables restored and compared"

  # Keep the newest ones. This runs only after a good backup, so a broken night never
  # removes an old copy.
  find "$dir" -maxdepth 1 -name "${source_db}_*.dump" | sort -r | tail -n "+$((keep + 1))" |
    while read -r old; do
      rm -f "$old"
      say "removed $old"
    done
)

# "$0" once is a separate process: inside `once || ...` bash would ignore `set -e`.
nightly() {
  # On the first start the API is still creating the tables. Alembic does it in one
  # transaction, so its version table appears together with all the others.
  until psql -X -qAt -c "select 1 from alembic_version" >/dev/null 2>&1; do
    [ -n "${waiting:-}" ] || say "waiting for the API to create the tables"
    waiting=yes
    sleep 5 &
    wait "$!"
  done
  if [ -z "$(find "$dir" -maxdepth 1 -name "${source_db}_*.dump" -mmin -1440 2>/dev/null)" ]; then
    bash "$0" once || say "FAILED: no backup was made"
  fi
  while true; do
    now="$(date +%s)"
    next="$(date -d "today $hour:00" +%s)"
    [ "$next" -gt "$now" ] || next="$(date -d "tomorrow $hour:00" +%s)"
    say "next backup at $(date -d "@$next" '+%F %T')"
    sleep "$((next - now))" &
    wait "$!"
    bash "$0" once || say "FAILED: no backup was made"
  done
}

case "${1:-}" in
  once) once ;;
  nightly)
    trap 'exit 0' TERM INT
    nightly
    ;;
  *)
    echo "usage: backup.sh once | nightly" >&2
    exit 2
    ;;
esac
