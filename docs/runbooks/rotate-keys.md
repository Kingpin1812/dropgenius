# Runbook: changing (rotating) keys and passwords

Rotate a secret when it may have leaked, when someone with access leaves, and otherwise about once a year.
**Never paste a key into chat, email, a ticket or a commit.** Keys live only in `.env` (and in the provider's website).

Make a random value in PowerShell (the backend venv works):

```powershell
backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

| Secret | Where it is made | Steps | Who notices |
|---|---|---|---|
| `DROPSHOP_API_KEY` | DropShop admin → API keys | 1. Create a new "Read and write" key. 2. Put it in `.env`. 3. Restart the backend. 4. Check the dashboard's store status says connected. 5. **Revoke** the old key. | Nobody |
| `POSTGRES_PASSWORD` / `DATABASE_URL` | You (random value) | See below | Short downtime |
| `METRICS_TOKEN` | You (random value) | 1. Put the new value in `.env`. 2. Only if you set Prometheus up to send a token (the commented `credentials_file` line in `infra/monitoring/prometheus/prometheus.yml`, plus a token file mounted into its container): put the new value in that token file. By default Prometheus sends none. 3. Restart the backend. 4. `docker compose --profile observability restart prometheus`. | Nobody |
| `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` | Langfuse → Settings → API keys | 1. Create new keys. 2. `.env`. 3. Restart the backend. 4. Delete the old keys in Langfuse. | Nobody |
| `TELEGRAM_BOT_TOKEN` | Telegram @BotFather → `/revoke` | 1. Revoke, which gives a new token. 2. `.env`. 3. Restart the backend. | Nobody |
| `YOUTUBE_API_KEY` | Google Cloud console → Credentials | 1. Create a new key. 2. `.env`. 3. Restart. 4. Delete the old key. | Nobody |
| Dashboard / DropShop admin passwords | You | There is no change-password screen yet. See "Admin passwords" below. | That person |

## Database password (needs a short stop)

1. Stop the backend, the DropShop API, and anything that runs `python -m app.cli`.
2. Change the password inside Postgres. The command asks for the new one, so it never lands in your history:
   ```powershell
   docker exec -it aidropshippingagent-postgres-1 psql -U dropgenius -d postgres -c "\password dropgenius"
   ```
3. In `.env`, change **both** `POSTGRES_PASSWORD` and the password inside `DATABASE_URL`. DropShop reads
   `POSTGRES_PASSWORD` itself.
4. Start everything again and check that `http://127.0.0.1:8000/ready` and `http://127.0.0.1:8020/ready` both say the
   database is OK.

The Postgres container keeps its data. `POSTGRES_PASSWORD` in `.env` is only used when the data folder is first
created, which is why step 2 is needed.

## Admin passwords

**Dashboard:**
1. Create a new admin with `python -m app.cli create-admin --email new@…`.
2. Log in with it.
3. Switch the old account off and end its sessions:
   ```powershell
   docker exec aidropshippingagent-postgres-1 psql -U dropgenius -d dropgenius -c "UPDATE users SET is_active = false WHERE email = 'old@example.com'; DELETE FROM auth_sessions WHERE user_id = (SELECT id FROM users WHERE email = 'old@example.com');"
   ```

**DropShop:**
1. Create a new admin with `python -m dropshop.cli create-admin --email new@…` (in `shop\api`).
2. Log in with it.
3. Delete the old one: `... -d dropshop -c "DELETE FROM admins WHERE email = 'old@example.com';"`.

## After any rotation

- Check that the old value no longer works (for example, an old DropShop key gets `401`).
- Run `scripts\security-scan.ps1` to be sure no key was saved into a file by mistake.
- If the secret had leaked: also follow `incident-response.md` §5.
