# Runbook: backups and restoring

Both databases are backed up: **DropGenius** (`dropgenius`) and **DropShop** (`dropshop`). Run everything from the
project folder in PowerShell, with Docker Desktop running.

## Make a backup

```powershell
powershell -ExecutionPolicy Bypass -File scripts\backup.ps1
```

Each run writes `backups\<database>-<UTC time>.dump` and keeps the newest 14 per database (`-Keep 30` keeps more).
The `backups` folder is never committed. **Copy it somewhere else as well** (an external drive or cloud storage): a
backup on the same disk does not survive a disk failure.

**The dumps contain customer orders (names, emails, addresses) and password hashes.** Keep every copy that leaves
this PC encrypted. Two simple ways:
- a BitLocker-encrypted external drive;
- a password-protected 7-Zip archive with AES-256, made before uploading.

Keep the password in your password manager, not next to the files.

The Docker container is called `aidropshippingagent-postgres-1` on this PC. Somewhere else, `docker ps` shows its
name; pass it with `-Container <name>`.

### Every day, automatically (Windows Task Scheduler)

1. Open **Task Scheduler**, then choose **Create Basic Task…**. Name it "DropGenius backup", and set the trigger to **Daily**.
2. For the action, choose **Start a program**. The program is `powershell.exe`, and the arguments are
   `-ExecutionPolicy Bypass -File "C:\Users\ASUS\Desktop\ai drop shipping agent\scripts\backup.ps1"`.
   Set **Start in** to `C:\Users\ASUS\Desktop\ai drop shipping agent`.
3. Docker Desktop must be running at that time.

## Check that the backups can be restored (do this weekly)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\restore-check.ps1
```

It restores the newest backup of each database into a scratch database (`<database>_restore_check`), compares
the row count of every table with the live database, then deletes the scratch database. **It never touches the
real databases.** `Restore check: OK` means every table came back. "DIFFERS" usually means the app saved new data
after the backup: run a fresh backup and check again.

## Restore for real (after data loss)

This **replaces** a database. Stop first and read every step.

1. Stop the app: the backend, DropShop (`scripts\stop-dropshop.ps1`) and the dashboard.
2. Make a backup of the current state anyway (`scripts\backup.ps1`), in case you need it later.
3. Pick the dump to restore, for example `backups\dropgenius-20261201T120827Z.dump`.
4. Restore it. `--clean` drops and recreates every object in that database. `--single-transaction` makes it all or
   nothing: on any error, nothing is changed.
   ```powershell
   docker cp backups\dropgenius-20261201T120827Z.dump aidropshippingagent-postgres-1:/tmp/restore.dump
   docker exec aidropshippingagent-postgres-1 pg_restore -U dropgenius -d dropgenius --clean --if-exists --no-owner --single-transaction /tmp/restore.dump
   "pg_restore exit code: $LASTEXITCODE"
   docker exec aidropshippingagent-postgres-1 rm /tmp/restore.dump
   ```
   **The exit code must be 0.** Anything else means the restore failed and the database is unchanged: read the error
   above it before trying again. Use your own `POSTGRES_USER` instead of `dropgenius` if you changed it. For
   DropShop, use the `dropshop-…` file and `-d dropshop`.
5. Bring the schema up to date (`cd backend; .\.venv\Scripts\python.exe -m alembic upgrade head`; and the same
   in `shop\api`), then start the app again and open it.
