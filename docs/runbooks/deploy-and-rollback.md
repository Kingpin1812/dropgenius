# Runbook: updating the app, and going back

The same steps work on your laptop (PowerShell, shown here) and on a server (the same commands with `/` paths and
`systemctl restart` instead of closing windows).

## 1. Before updating

```powershell
powershell -ExecutionPolicy Bypass -File scripts\backup.ps1          # a fresh backup
git tag "before-$(Get-Date -Format yyyyMMdd-HHmm)"                    # remember where you were
cd backend; .\.venv\Scripts\python.exe -m alembic current; cd ..      # DropGenius migration number
cd shop\api; .\.venv\Scripts\python.exe -m alembic current; cd ..\..  # DropShop migration number
```

Write down the tag and **both** migration numbers (for example `0012` and `0005`). They are your way back.

## 2. Update

1. Stop the backend, the DropShop API and both websites (`scripts\stop-dropshop.ps1`, and close the uvicorn and
   `npm` windows).
2. `git pull` (or `git checkout <new tag>`).
3. Dependencies, **only if** their files changed (`git diff --stat <old tag> -- backend/pyproject.toml backend/requirements-lock.txt shop/api/pyproject.toml frontend/package-lock.json shop/web/package-lock.json`):
   - Python: `.\.venv\Scripts\python.exe -m pip install -c requirements-lock.txt -e ".[dev]"` (in `backend` and
     in `shop\api`);
   - Node: `npm ci` (in `frontend` and in `shop\web`).
4. Migrations:
   - `cd backend; .\.venv\Scripts\python.exe -m alembic upgrade head; cd ..`
   - the same in `shop\api`.
5. Websites: `npm run build` in `frontend` and in `shop\web`.
6. Start everything again.
7. Check:
   - `/ready` on 8000 and 8020;
   - log in to the dashboard and open Products and Analytics;
   - open the shop.

   If any of these fails, go to section 3.

## 3. Roll back

**Code only (no new migration in the update):**

```powershell
git checkout <before-tag>
```

Then repeat section 2 steps 3, 5 and 6.

**The update added migrations:** go back down to the numbers you wrote down, while the **new** code is still
checked out (the downgrade steps live in the new migration files). Then switch the code back:

```powershell
cd backend; .\.venv\Scripts\python.exe -m alembic downgrade 0012; cd ..         # your noted DropGenius number
cd shop\api; .\.venv\Scripts\python.exe -m alembic downgrade 0005; cd ..\..     # your noted DropShop number
git checkout <before-tag>
```

If a number did not change, its downgrade does nothing.

Then repeat section 2 steps 3, 5 and 6.

**Data was damaged:** restore the backup from section 1 (`backup-restore.md`). This loses whatever happened after
the backup, so use it only when the downgrade is not enough.

## 4. Rules

- Never update without a backup taken **the same day**.
- One change at a time: do not combine an update with a key rotation or a server move.
- A downgrade can remove columns and the data in them. Read the migration file's `downgrade()` first.
- If something is unclear, roll back first and investigate afterwards.
