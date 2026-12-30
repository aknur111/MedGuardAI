# Performance, capacity and backup (MED-55)

Requirements: NFR-01, NFR-02, NFR-16, FR-13. Only synthetic data was used.

## Response times under load

`data/load_test.py` lets 20 doctors work at the same time, with a pause of one second between requests, on 10,000 patients. The patients of the test take 15 medicines each. How to run it is written at the top of the file.

Seven runs of 29 December 2026, 30 seconds for each part. The code was this branch merged with the open backend pull requests (MED-31, MED-33, MED-36, MED-41, MED-53), with 215 active rules. The API, PostgreSQL 16 and the test shared a machine with 2 CPU cores and 7 GB of memory.

| Request | Limit, p95 | Measured p95 | Failed | Result |
|---|---|---|---|---|
| Safety check (NFR-01, NFR-02) | 3 s | 0.06 to 0.11 s, slowest answer 0.24 s | 0 of 4,060 | met in 7 of 7 runs |
| Patient search (FR-13) | 1 s | 0.46 to 0.86 s; in one run 1.48 s | 0 | met in 6 of 7 runs |

**Known limit: the patient search.** Its time grows with the number of stored alerts, because the status of a patient is worked out from all of them in every request. During the last runs p95 went from 0.51 s to 0.86 s while the table grew to about 46,000 alerts. The query has to be made lighter before real use.

**Explanations (10 s).** The model writes one explanation in 3.3 s (p95) on a laptop with an Apple M4 processor, one at a time ([latency report](llm/latency-report-m4.md)). This was not measured with 20 users. Generated explanations are off by default (MED-33).

**When the language model is busy** the safety check stays below 0.2 s: see [extraction.md](extraction.md#when-the-model-is-busy).

These times compare variants and show the margin. They have to be measured again on the laptop of the demonstration.

## Nightly backup with a tested restore

`docker compose up -d` also starts the service `backup`. Every night at 02:00 (`BACKUP_HOUR`, time zone `BACKUP_TIME_ZONE`), and at the start when the newest copy is older than a day, `ops/backup.sh`:

1. writes a dump of the database to `backups/` (`BACKUP_FOLDER`);
2. restores it into a separate database, `<name>_restore_check`;
3. compares the number of rows of every table with the original at the moment of the dump, and drops the copy;
4. only then gives the file its final name and removes the oldest files, so that 14 stay (`BACKUP_KEEP`).

When a step fails, no file is kept, the older copies stay, and the log says `FAILED`:

```bash
docker compose logs backup
docker compose exec backup bash /ops/backup.sh once    # a backup right now
```

**Restore after a loss.** This replaces the current database:

```bash
docker compose stop api
docker compose exec backup bash -c 'dropdb --if-exists --force "$PGDATABASE" && createdb "$PGDATABASE" && pg_restore --exit-on-error --no-owner -d "$PGDATABASE" /backups/<file>'
docker compose start api
```

Checked on 29 December 2026 in Docker on a MacBook (Apple silicon) with an empty database: the first backup was restored and compared, 22 tables.

Checked on the same day without Docker, against PostgreSQL 16 with 10,000 patients: a backup with its test takes about 2 s and 2 MB. The comparison passed while new patients were being added. A wrong password, a failing restore and a single missing row were each reported and left no new file.

**Limits.** The files hold patient data and are not encrypted: only their owner can read them, and the folder has to be on an encrypted disk (FileVault), best not the disk of the database. Work done since the last night is not in the copy.

## Restart after a crash

The services restart by themselves (`restart: unless-stopped`). When PostgreSQL was killed under the load of 20 users, no confirmed prescription was lost (0 of 1,553 in three runs), and the first check succeeded 2.7 to 2.8 s after the crash; there a script started the database again after one second.

In Docker on a MacBook the database process was stopped with `kill -INT 1` inside its container. 20 seconds later the container was running again and healthy, and `/health` of the API answered `ok`, without any action by a person. A power loss of the whole laptop was not tested.
