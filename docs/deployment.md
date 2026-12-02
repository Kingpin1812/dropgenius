# Deploying DropGenius and DropShop (Phase 11b)

This guide explains how to run the project on one server with HTTPS. **Nothing here has been deployed for you:**
follow it when you decide to go live. Commands for a Linux server are marked **(server)**; the rest run on your
Windows laptop.

## 1. The shape of a deployment

```text
Internet ──HTTPS──► Caddy ─┬─► Dashboard (Next.js :3000) ──► DropGenius API (:8000) ─┬─► PostgreSQL (:5432)
                           │                                                     ├─► Redis (:6379)
                           └─► DropShop website (:3100) ──► DropShop API (:8020) ────┘   Ollama (:11434)
```

- **Only Caddy listens on the internet** (ports 80 and 443). Everything else listens on `127.0.0.1` only.
- Both websites call their APIs from their own server side, so the browser never talks to an API directly.
- Monitoring (Prometheus, Grafana, Jaeger: README §12b) also stays on `127.0.0.1`. Reach it with an SSH tunnel
  (`ssh -L 3001:127.0.0.1:3001 you@server`).

Minimum server: 4 CPU cores and 16 GB RAM for the CPU-only AI model (8 GB without AI). Use Ubuntu 24.04 LTS.

## 2. Secrets and settings (production)

Create `/srv/dropgenius/.env` on the server from `.env.example`. **Never copy your laptop's `.env`**: production
gets its own passwords and keys.

| Setting | Value in production |
|---|---|
| `APP_ENV` | `production`. The backend then **refuses to start** with unsafe settings (see below) |
| `POSTGRES_PASSWORD`, `DATABASE_URL` | a new long random password (`python -c "import secrets; print(secrets.token_urlsafe(24))"`) |
| `METRICS_TOKEN` | a new random value of 24+ characters (required in production) |
| `DROPSHOP_API_KEY` | a new "Read and write" key created in the production DropShop admin |
| `DRY_RUN`, `EXTERNAL_WRITES_ENABLED` | keep `true` / `false` until you have tested listings in production |
| `LANGFUSE_*`, `TELEGRAM_*` | optional |
| `DROPGENIUS_API_URL` (dashboard) | `http://127.0.0.1:8000` |
| `DROPSHOP_API_URL` (DropShop website) | `http://127.0.0.1:8020` |

What the backend refuses in production:
- the placeholder database password;
- a missing or short `METRICS_TOKEN`;
- DropShop, Ollama, SearXNG or Langfuse on plain `http` when they are on another machine;
- credentials inside those URLs.

Keep `.env` readable only by the service user: `chmod 600 /srv/dropgenius/.env` **(server)**.

## 3. First installation (server)

1. Install Docker and Caddy (see their official install pages), plus Python 3.11 and Node.js 22.
2. Create a user without login rights for the app (`sudo useradd --system --create-home dropgenius`), then clone the
   repository into `/srv/dropgenius` as that user.
3. Start the databases: `docker compose --profile core up -d`. The ports are bound to 127.0.0.1 in
   `docker-compose.yml`.
4. Backend: `cd backend`, `python3.11 -m venv .venv`, `.venv/bin/pip install -c requirements-lock.txt -e .`,
   then `.venv/bin/python -m alembic upgrade head`, then `.venv/bin/python -m app.cli create-admin --email you@…`.
5. DropShop API: the same in `shop/api` (`-c ../../backend/requirements-lock.txt`), then
   `.venv/bin/python -m dropshop.cli create-db`, `.venv/bin/python -m alembic upgrade head` and
   `.venv/bin/python -m dropshop.cli create-admin --email you@…`.
6. Websites: in `frontend` and in `shop/web`, run `npm ci`, then `npm run build`.
7. Run each process as a systemd service (one unit file each). Use `Restart=on-failure` and
   `EnvironmentFile=/srv/dropgenius/.env`, with these commands:
   - backend: `.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2`
   - DropShop API: `.venv/bin/uvicorn dropshop.main:create_app --factory --host 127.0.0.1 --port 8020`
   - dashboard: `npm run start -- -H 127.0.0.1 -p 3000`
   - DropShop website: `npm run start -- -H 127.0.0.1 -p 3100`
8. Caddy: copy `infra/caddy/Caddyfile.example` to `/etc/caddy/Caddyfile`, put in your two domains, and run
   `sudo systemctl reload caddy`. Point the domains' DNS **A records** at the server; Caddy then gets the
   certificates.
9. Firewall: allow only 22 (SSH), 80 and 443 (`sudo ufw allow OpenSSH; sudo ufw allow 80,443/tcp; sudo ufw enable`).
10. Check:
    - `https://dropgenius.example.com` shows the login page with a padlock;
    - on the server, `curl -s http://127.0.0.1:8000/ready` and `curl -s http://127.0.0.1:8020/ready` answer;
    - `curl http://<server-ip>:8000` from outside **fails** (not exposed).
11. Backups: schedule the `pg_dump` commands from `scripts/backup.ps1` with cron (one line per database), copy the
    files off the server every day, and run a restore check every week (`docs/runbooks/backup-restore.md`).

## 4. Updating and rolling back

See `docs/runbooks/deploy-and-rollback.md`. In short:
1. back up;
2. tag the current version;
3. pull the new one;
4. `alembic upgrade head`;
5. build;
6. restart;
7. check.

To roll back, check out the previous tag, downgrade the migrations that were added, and restart. Restore the
backup only if data was damaged.

## 5. Known limits of this setup

- **Login limit per address.** The backend sees every login coming from the dashboard (127.0.0.1), so its
  "20 attempts per address" limit is shared by everyone. The per-account limit still works. Someone guessing
  passwords can therefore make every login wait up to 15 minutes. When this matters, block repeat offenders in
  front of the app: for example, fail2ban reading Caddy's log, or your hosting provider's firewall.
- **One server.** If it goes down, both websites are down. Backups (copied off the server) are the way back.

## 6. Before the first real customer

- [ ] HTTPS works on both domains, and `http://` redirects to `https://` (Caddy does this).
- [ ] `APP_ENV=production`; the backend started (so the production checks passed).
- [ ] Backups run daily, are copied off the server, and one restore check passed.
- [ ] `scripts/security-scan.ps1` (or the same commands on the server) reports nothing.
- [ ] DropShop payment is still **test mode**. Real payments need a payment provider (not part of this project).
- [ ] Monitoring alerts reach you (Telegram, README §12b).
