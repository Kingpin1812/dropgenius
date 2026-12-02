# Runbook: something is wrong

Use this list when the site misbehaves, an alert arrives (Telegram or Grafana), or you think someone got in.
Work top to bottom and **write down what you did and when**: you will need it afterwards.

## 1. How bad is it?

| What you see | Severity | First move |
|---|---|---|
| A key, password or `.env` was leaked or pushed somewhere | **High** | Section 3 now, then `rotate-keys.md` |
| Strange orders, unknown admin logins, products you did not create | **High** | Section 3 |
| The site or the dashboard is down | Medium | Section 2 |
| An Observer incident or a Grafana alert (errors, latency, failed workflows) | Medium/Low | Section 2 |
| The AI gives poor answers | Low | Check the Evaluations page, fix during working hours |

## 2. Look before you change anything

From the project folder in PowerShell (on a server, the same calls with `curl`):

```powershell
Invoke-RestMethod http://127.0.0.1:8000/ready        # DropGenius: database, Redis, model
Invoke-RestMethod http://127.0.0.1:8020/ready        # DropShop
docker compose ps                                    # are postgres and redis "running"?
```

- **Open incidents:** call `GET /api/v1/observer/incidents` with an admin token (README §12b d), or look at
  http://127.0.0.1:9090/alerts (Prometheus) and Grafana. Each incident links to its trace.
- **Logs:** the uvicorn windows, `shop\logs\`, and Jaeger at http://127.0.0.1:16686 (search by the `X-Trace-ID`
  from an error message).
- **Recent changes:** `git log --oneline -5`. Did a deploy just happen? Then `deploy-and-rollback.md` §3 is the quickest
  way back.

## 3. Contain (when security is involved)

Do the steps that fit. Each one is safe to undo later.

1. **Stop the AI and all writes to the shop.** In `.env`, set `AGENTS_ENABLED=false`, `EXTERNAL_WRITES_ENABLED=false`
   and `DRY_RUN=true`, then restart the backend.
2. **Cut DropGenius off from DropShop.** In the DropShop admin, go to **API keys** and press **Revoke** on the
   DropGenius key.
3. **Log everyone out of the dashboard.** This removes every session; users simply log in again:
   ```powershell
   docker exec aidropshippingagent-postgres-1 psql -U dropgenius -d dropgenius -c "DELETE FROM auth_sessions;"
   ```
   DropShop admins: `... -d dropshop -c "DELETE FROM admin_sessions;"`.
4. **Change the leaked secrets:** `rotate-keys.md`.
5. **If the server itself may be compromised,** take it off the internet (stop Caddy: `sudo systemctl stop caddy`)
   and keep the machine as it is so it can be examined. Do not wipe it first.

## 4. Fix and recover

- **The database is down:** `docker compose --profile core up -d`, then `/ready` again.
- **Data was damaged:** restore the last good backup (`backup-restore.md`). Before you do, take a fresh backup of the
  damaged state as well.
- **A deploy broke it:** roll back (`deploy-and-rollback.md`).
- Turn the switches from section 3 step 1 back on only when the cause is understood.

## 5. Afterwards (within a week)

Write a short note in `docs/incidents/YYYY-MM-DD-short-name.md`:
- what happened, and the timeline;
- what the customers saw;
- the cause;
- what was changed;
- which check or alert would have caught it sooner.

**Never paste keys, passwords or customer personal data into the note.**
