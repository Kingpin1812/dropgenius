# Phase 1 — Backend, Database, Authentication Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An authenticated admin can log in, create users with roles, and create and retrieve core records (products, suppliers). Every sensitive action is audit-logged, and login is rate-limited.

**Architecture:** This builds on the Phase 0 app factory. SQLAlchemy 2.0 runs in **sync** mode with psycopg, and routes are plain `def`, so FastAPI runs them in its thread pool. This sidesteps psycopg-async's incompatibility with Windows' Proactor event loop. Alembic owns the schema.

Auth uses **opaque server-side session tokens**:
- A random token is given to the client.
- Only its SHA-256 hash is stored in Postgres.
- Logout revokes the token for real, and no JWT library is needed.

RBAC is enforced by FastAPI dependencies on the backend. Login attempts are counted in Redis, with an in-memory limiter for tests.

**Tech Stack:** SQLAlchemy 2.0, Alembic, argon2-cffi, pydantic `EmailStr` (email-validator), existing FastAPI/psycopg/redis/pytest.

**Spec:**
- `PRD.md` §15 Phase 1 and FR-01.
- §3 roles.
- §9 security baseline.
- §16 API route groups.
- `CLAUDE.md` §9 (security), §10 (data rules), §14 (API standards).

## Global Constraints

- New runtime dependencies, each one justified:
  - `sqlalchemy>=2.0` (ORM/engine)
  - `alembic>=1.13` (migrations, per CLAUDE.md §10)
  - `argon2-cffi>=23.1` (password hashing, FR-01)
  - `email-validator>=2.1` (`EmailStr`)

  Nothing else. No JWT library, because tokens are opaque.
- Roles are exactly `admin`, `operator`, `viewer` (FR-01).
- Routes are versioned under `/api/v1` (PRD §16). `/health` and `/ready` stay unversioned.
- All timestamps are `DateTime(timezone=True)` in UTC. Primary keys are UUIDv4. `created_at` and `updated_at` live on business tables (CLAUDE.md §10).
- Schema changes happen only through Alembic migrations, never `create_all` in app code.
- Request bodies are Pydantic models with `extra="forbid"` and explicit max lengths.
- Permissions are enforced in backend dependencies, never only in the frontend (PRD §3).
- Fail closed: if the login rate limiter can't be reached, login returns 503 and does not go ahead (CLAUDE.md §9).
- Secrets, raw tokens, and password hashes never appear in responses, logs, or audit `details`.
- An API-created supplier is always `verification_status="unverified"`. Clients cannot set it (FR-03: "Do not label a supplier as verified based only on…").
- Passwords: 12–128 characters. The upper bound stops argon2 hashing from being abused for denial of service.
- DB tests run against a separate database, `<POSTGRES_DB>_test`, created by the test fixture. They never touch the dev database.
- Every new README command is Windows PowerShell, with the folder it runs in.

## Review Focus

1. **Login with an unknown email vs a wrong password**: same status, same body, and both run an argon2 verify, so attackers can't use the response to discover accounts. Covered by Task 4, `test_unknown_email_and_wrong_password_look_identical`.
2. **A logged-out, expired, or deactivated-user token reused** → 401, never data. Covered by Task 4: `test_logout_revokes_token`, `test_expired_token_rejected`, `test_inactive_user_token_rejected`.
3. **Email with different case or surrounding whitespace** (`" Admin@Example.COM "`) → treated as the same account for login, and as a duplicate on create (409, not 500). Covered by Task 4, `test_login_email_is_case_insensitive`, and Task 5, `test_duplicate_email_conflict_case_insensitive`.
4. **Brute force**: the 6th failed attempt within 15 min gets 429 even with the right password, and Redis being down fails closed with 503. Covered by Task 4: `test_login_rate_limited_after_five_failures`, `test_login_fails_closed_when_limiter_unavailable`.
5. **A client tries to escalate through the payload**: an operator creating a user, a viewer creating a product, or a supplier created with `"verification_status": "verified"` → 403 / 403 / 422. Covered by Task 5, `test_non_admin_cannot_create_users`, and Task 6: `test_viewer_cannot_create_product`, `test_supplier_create_rejects_verification_status`.

## File Map

```text
backend/pyproject.toml                       T1  +4 deps; pytest marker unchanged
backend/requirements-lock.txt                T1  regenerated (no BOM)
backend/alembic.ini                          T1
backend/migrations/env.py                    T1  URL from Settings; target_metadata = Base.metadata
backend/migrations/script.py.mako            T1
backend/migrations/versions/0001_core.py     T2  users, auth_sessions, audit_events, products, suppliers
backend/app/db/__init__.py                   T1
backend/app/db/base.py                       T1  DeclarativeBase + naming convention + timestamp mixin
backend/app/db/session.py                    T1  make_engine, make_session_factory
backend/app/models/__init__.py               T2  imports all models (for Alembic autogenerate)
backend/app/models/{user,auth_session,audit_event,product,supplier}.py   T2
backend/app/core/config.py                   T1/T4  new settings
backend/app/core/security.py                 T3  hashing, tokens, Role
backend/app/services/rate_limit.py           T3  RateLimiter protocol + memory + redis
backend/app/services/audit.py                T4  record_audit
backend/app/services/auth.py                 T4  authenticate, sessions
backend/app/services/users.py                T5  create_user, list_users, normalize_email
backend/app/services/catalog.py              T6  products + suppliers create/list/get
backend/app/schemas/{auth,users,catalog}.py  T4/T5/T6  request/response models
backend/app/api/deps.py                      T4  get_db, get_current_user, require_roles, get_rate_limiter
backend/app/api/v1/__init__.py               T4  api_v1 router
backend/app/api/v1/{auth,users,products,suppliers}.py   T4/T5/T6
backend/app/cli.py                           T5  `python -m app.cli create-admin`
backend/app/main.py                          T1/T4  engine, session factory, limiter on app.state; v1 router
backend/tests/db_fixtures.py                 T1  test DB create + migrate + per-test rollback session
backend/tests/conftest.py                    T1  registers db fixtures plugin
backend/tests/integration/test_migrations.py T2
backend/tests/unit/test_security.py          T3
backend/tests/unit/test_rate_limit.py        T3
backend/tests/integration/test_rate_limit_redis.py  T3
backend/tests/integration/test_auth_api.py   T4
backend/tests/integration/test_users_api.py  T5
backend/tests/integration/test_catalog_api.py T6
scripts/check.ps1                            T7  run full pytest (integration self-skips when services are down)
README.md, docs/architecture.md, docs/threat-model.md, docs/phase-reports/phase-1.md   T7
```

**Out of scope** (later phases):
- Agents, LLM, and Langfuse (Phase 2).
- Research workflows (Phase 3).
- Supplier quotes and money fields (Phases 4–5).
- Approvals (Phase 6).
- Password reset or change.
- Updating or deleting users and records.
- A general API rate limit beyond login.
- CORS, HTTPS, frontend.

---

### Task 1: Database plumbing, Alembic, and test-database fixtures

**Files:**
- Modify: `backend/pyproject.toml`, `backend/app/main.py`
- Create:
  - `backend/requirements-lock.txt` (regenerated)
  - `backend/alembic.ini`
  - `backend/migrations/{env.py,script.py.mako}`
  - `backend/migrations/versions/` (empty)
  - `backend/app/db/{__init__,base,session}.py`
  - `backend/tests/db_fixtures.py`
- Modify: `backend/tests/conftest.py`
- Test: `backend/tests/integration/test_db_session.py`

**Interfaces:**
- Produces:
  - `app.db.base.Base(DeclarativeBase)`. Its `metadata` has the naming convention `{"ix": "ix_%(column_0_label)s", "uq": "uq_%(table_name)s_%(column_0_name)s", "ck": "ck_%(table_name)s_%(constraint_name)s", "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s", "pk": "pk_%(table_name)s"}`.
  - `app.db.base.TimestampMixin`: `created_at` and `updated_at` as `Mapped[datetime]`, `DateTime(timezone=True)`, `server_default=func.now()`. `updated_at` also has `onupdate=func.now()`.
  - `app.db.session.make_engine(database_url: str) -> Engine`, using `pool_pre_ping=True`, and `make_session_factory(engine: Engine) -> sessionmaker[Session]`, using `expire_on_commit=False`.
  - `create_app(settings)` additionally sets `app.state.engine` and `app.state.session_factory`. Creating the engine opens no connection.
  - Test fixtures in `tests/db_fixtures.py`, registered from `tests/conftest.py` via `pytest_plugins = ["tests.db_fixtures"]`:
    - `test_database_url() -> str` (session scope). Derived from `Settings().database_url` by appending `_test` to the database name. It connects to the `postgres` maintenance DB with autocommit and runs `CREATE DATABASE` if missing, then runs `alembic.command.upgrade(cfg, "head")` with `cfg.set_main_option("sqlalchemy.url", url)`. If Postgres is unreachable it calls `pytest.skip`, or `pytest.fail` when `REQUIRE_SERVICES=1`, using the same logic as `test_ready_live.py`.
    - `db_session(test_database_url) -> Iterator[Session]` (function scope). One connection, `connection.begin()`, and `Session(bind=connection, join_transaction_mode="create_savepoint")`. The outer transaction is rolled back after each test, so tests never see each other's rows.
- `migrations/env.py`:
  - URL = `config.get_main_option("sqlalchemy.url")` if it is set, else `get_settings().database_url.get_secret_value()`.
  - `target_metadata = Base.metadata`, after `import app.models`. That import is guarded with a `try/except ImportError` until Task 2 adds the package.

- [ ] **Step 1: Add the four deps to `pyproject.toml`, install with the existing lock as constraints, then regenerate the lock**

Run (in `backend\`):
```powershell
.\.venv\Scripts\python.exe -m pip install -c requirements-lock.txt -e ".[dev]"
.\.venv\Scripts\python.exe -c "import subprocess,pathlib; out=subprocess.run(['.venv/Scripts/python.exe','-m','pip','freeze','--exclude-editable'],capture_output=True,text=True,check=True).stdout; pathlib.Path('requirements-lock.txt').write_text(out,encoding='utf-8',newline='\n')"
```
Expected: the install succeeds, the lock contains `SQLAlchemy==`, `alembic==`, `argon2-cffi==`, and `email_validator==`, and the first bytes are not `ef bb bf`.

- [ ] **Step 2: Write the failing test** in `backend/tests/integration/test_db_session.py`

```python
pytestmark = pytest.mark.integration

def test_db_session_executes(db_session: Session) -> None:
    assert db_session.execute(text("SELECT 1")).scalar_one() == 1

def test_db_session_is_test_database(db_session: Session) -> None:
    assert db_session.execute(text("SELECT current_database()")).scalar_one().endswith("_test")

def test_alembic_version_table_exists(db_session: Session) -> None:
    assert db_session.execute(text("SELECT to_regclass('alembic_version')")).scalar_one() == "alembic_version"
```

- [ ] **Step 3: Run it to verify failure**

Run: `.\.venv\Scripts\python.exe -m pytest tests/integration/test_db_session.py -v -rs` (Docker services up)
Expected: ERROR, `fixture 'db_session' not found`.

- [ ] **Step 4: Implement** `app/db/*`, `alembic.ini` (`script_location = migrations`), `migrations/env.py` + `script.py.mako` (standard Alembic templates adapted as above), `tests/db_fixtures.py`, the `conftest.py` plugin line, and the `create_app` additions.

- [ ] **Step 5: Run to verify pass**

Run: `.\.venv\Scripts\python.exe -m pytest -v -rs`
Expected: all pass, including the 3 new tests and all 18 Phase 0 tests.

- [ ] **Step 6: Commit** — `git commit -m "feat: add SQLAlchemy, Alembic, and isolated test database fixtures"`

---

### Task 2: Core models and the first migration

**Files:**
- Create: `backend/app/models/{__init__,user,auth_session,audit_event,product,supplier}.py`, `backend/migrations/versions/0001_core.py`
- Test: `backend/tests/integration/test_migrations.py`

**Interfaces:**
- Consumes: `Base`, `TimestampMixin`, `db_session`, `test_database_url` (Task 1).
- Produces these ORM classes (`id: Mapped[uuid.UUID]`, primary key, `default=uuid.uuid4` throughout):

| Class / table | Columns (beyond id) | Constraints |
|---|---|---|
| `User` / `users` | `email` String(254) not null; `password_hash` String(255) not null; `role` String(16) not null; `is_active` Boolean not null default true; timestamps | unique(`email`); check `role IN ('admin','operator','viewer')` named `role_valid` |
| `AuthSession` / `auth_sessions` | `user_id` FK users.id ON DELETE CASCADE not null, indexed; `token_hash` String(64) not null; `created_at`; `expires_at` timestamptz not null; `revoked_at` timestamptz null | unique(`token_hash`) |
| `AuditEvent` / `audit_events` | `actor_user_id` FK users.id ON DELETE SET NULL null, indexed; `action` String(64) not null; `entity_type` String(64) null; `entity_id` String(64) null; `details` JSONB not null default `{}`; `request_id` String(64) null; `created_at` indexed | — |
| `Product` / `products` | `name` String(200) not null; `category` String(100) null; `description` Text null; `status` String(16) not null default `'candidate'`; `created_by_id` FK users.id ON DELETE SET NULL null; timestamps | check `status IN ('candidate','shortlisted','needs_review','approved','rejected')` named `status_valid` |
| `Supplier` / `suppliers` | `name` String(200) not null; `website` String(500) null; `country` String(2) null; `verification_status` String(20) not null default `'unverified'`; `created_by_id` FK as above; timestamps | check `verification_status IN ('unverified','partially_verified','verified')` named `verification_valid` |

The status values come from PRD Journey C (`approved`/`needs_review`/`rejected`) plus `candidate`/`shortlisted` (Journey A). Verification values come from FREE_APIS §3.2.

`0001_core.py` is generated with `alembic revision --autogenerate -m "core"`, then renamed and reviewed by hand. Its `downgrade()` drops all five tables.

- [ ] **Step 1: Write the failing tests** in `backend/tests/integration/test_migrations.py` (marked `integration`)

```python
def test_core_tables_exist(db_session: Session) -> None:
    names = set(inspect(db_session.connection()).get_table_names())
    assert {"users", "auth_sessions", "audit_events", "products", "suppliers"} <= names

def test_user_role_check_constraint(db_session: Session) -> None:
    db_session.add(User(email="x@example.com", password_hash="h", role="superuser"))
    with pytest.raises(IntegrityError):
        db_session.flush()

def test_user_email_unique(db_session: Session) -> None:
    db_session.add_all([User(email="a@example.com", password_hash="h", role="viewer"),
                        User(email="a@example.com", password_hash="h", role="viewer")])
    with pytest.raises(IntegrityError):
        db_session.flush()

def test_supplier_defaults_unverified(db_session: Session) -> None:
    s = Supplier(name="Acme")
    db_session.add(s); db_session.flush(); db_session.refresh(s)
    assert s.verification_status == "unverified"
    assert s.created_at.tzinfo is not None

def test_migration_downgrade_and_upgrade_roundtrip(test_database_url: str) -> None:
    cfg = alembic_config(test_database_url)   # helper exported by tests/db_fixtures.py
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
```

- [ ] **Step 2: Run to verify failure** — `.\.venv\Scripts\python.exe -m pytest tests/integration/test_migrations.py -v`. Expected: ImportError (`app.models`).

- [ ] **Step 3: Implement the models**, then generate and review the migration

Run (in `backend\`): `.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "core"`, then rename the file to `0001_core.py` with `revision = "0001"`. Check that it has the check constraints, JSONB server default `'{}'::jsonb`, and the ON DELETE rules (autogenerate misses some server defaults, so add them by hand).

- [ ] **Step 4: Run to verify pass** — the full `pytest -v -rs`. Expected: all pass.

- [ ] **Step 5: Apply to the dev DB** — `.\.venv\Scripts\python.exe -m alembic upgrade head`. Expected: `Running upgrade  -> 0001, core`.

- [ ] **Step 6: Commit** — `git commit -m "feat: add core models and initial migration"`

---

### Task 3: Security primitives and the login rate limiter

**Files:**
- Create: `backend/app/core/security.py`, `backend/app/services/rate_limit.py`
- Test: `backend/tests/unit/test_security.py`, `backend/tests/unit/test_rate_limit.py`, `backend/tests/integration/test_rate_limit_redis.py`

**Interfaces:**
- Produces (`app.core.security`):
  - `Role = Literal["admin", "operator", "viewer"]`
  - `hash_password(password: str) -> str` (argon2id via `argon2.PasswordHasher()` defaults)
  - `verify_password(password: str, password_hash: str) -> bool`. Returns False on `VerifyMismatchError`, `VerificationError`, `InvalidHashError`. Never raises for bad input.
  - `DUMMY_PASSWORD_HASH: str`, computed once at import from a random string and used to equalise timing for unknown emails.
  - `new_session_token() -> str` = `secrets.token_urlsafe(32)`
  - `hash_token(token: str) -> str` = SHA-256 hex digest (64 characters)
- Produces (`app.services.rate_limit`):
  - `class RateLimiterUnavailable(Exception)`
  - `class RateLimiter(Protocol)`: `hit(self, key: str) -> int` (increments; returns the count in the current window) and `reset(self, key: str) -> None`.
  - `InMemoryRateLimiter(window_seconds: int)`: a dict of `key -> (count, window_start)` using `time.monotonic()`.
  - `RedisRateLimiter(redis_url: str, window_seconds: int, timeout_s: float = 1.0)`: sync `redis.Redis.from_url(..., socket_connect_timeout=timeout_s, socket_timeout=timeout_s)`. `hit` = pipeline `INCR key` + `EXPIRE key window NX`. Any `redis.RedisError` is re-raised as `RateLimiterUnavailable`. Keys are prefixed `ratelimit:`.

- [ ] **Step 1: Write the failing unit tests**

`test_security.py`:
```python
def test_hash_and_verify_roundtrip() -> None:
    h = hash_password("correct horse battery")
    assert h.startswith("$argon2id$")
    assert verify_password("correct horse battery", h)
    assert not verify_password("wrong password!!", h)

def test_verify_password_garbage_hash_is_false() -> None:
    assert verify_password("anything at all", "not-a-hash") is False

def test_session_token_is_random_and_hash_is_stable() -> None:
    a, b = new_session_token(), new_session_token()
    assert a != b and len(a) >= 43
    assert hash_token(a) == hash_token(a) and len(hash_token(a)) == 64
    assert hash_token(a) != a
```

`test_rate_limit.py`:
```python
def test_memory_limiter_counts_and_resets() -> None:
    rl = InMemoryRateLimiter(window_seconds=60)
    assert [rl.hit("k") for _ in range(3)] == [1, 2, 3]
    rl.reset("k")
    assert rl.hit("k") == 1

def test_memory_limiter_window_expires(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [1000.0]
    monkeypatch.setattr("app.services.rate_limit.time.monotonic", lambda: now[0])
    rl = InMemoryRateLimiter(window_seconds=60)
    rl.hit("k"); rl.hit("k")
    now[0] += 61
    assert rl.hit("k") == 1

def test_redis_limiter_unreachable_raises_unavailable() -> None:
    rl = RedisRateLimiter("redis://127.0.0.1:1/0", window_seconds=60, timeout_s=0.2)
    with pytest.raises(RateLimiterUnavailable):
        rl.hit("k")
```

`test_rate_limit_redis.py` (integration; it skips or fails exactly like `test_ready_live.py`):
```python
def test_redis_limiter_counts_with_ttl() -> None:
    rl = RedisRateLimiter(settings.redis_url, window_seconds=60)
    key = f"test:{uuid.uuid4()}"
    assert [rl.hit(key) for _ in range(3)] == [1, 2, 3]
    rl.reset(key)
    assert rl.hit(key) == 1
```

- [ ] **Step 2: Run to verify failure.** Expected: ImportError.
- [ ] **Step 3: Implement** both modules per Interfaces.
- [ ] **Step 4: Run to verify pass** — the full `pytest -v -rs`. Expected: all pass.
- [ ] **Step 5: Commit** — `git commit -m "feat: add password hashing, session tokens, and login rate limiter"`

---

### Task 4: Auth API — login, logout, me, audit, RBAC dependencies

**Files:**
- Modify: `backend/app/core/config.py`, `backend/app/main.py`, `backend/tests/conftest.py`, `.env.example`
- Create:
  - `backend/app/services/{audit,auth,users}.py` (`users.py` holds only `normalize_email` for now)
  - `backend/app/schemas/{__init__,auth}.py`
  - `backend/app/api/deps.py`
  - `backend/app/api/v1/{__init__,auth}.py`
- Test: `backend/tests/integration/test_auth_api.py`

**Interfaces:**
- New `Settings` fields, also added to `.env.example`:
  - `session_ttl_hours: int = Field(8, ge=1, le=168)`
  - `login_max_attempts: int = Field(5, ge=1)`
  - `login_window_seconds: int = Field(900, ge=60)`
  - `rate_limit_backend: Literal["redis", "memory"] = "redis"`
- `create_app` sets `app.state.rate_limiter` (`RedisRateLimiter` or `InMemoryRateLimiter`, chosen by `rate_limit_backend`) and includes `api_v1` at prefix `/api/v1`.
- `app.services.audit.record_audit(db: Session, *, action: str, actor_user_id: uuid.UUID | None, request_id: str | None, entity_type: str | None = None, entity_id: str | None = None, details: dict[str, Any] | None = None) -> AuditEvent`. Adds and flushes, but does not commit. The caller's transaction commits it together with the business change.
- `app.services.users.normalize_email(email: str) -> str` = `email.strip().lower()`. It is defined here in `users.py` because Task 5 extends that module.
- `app.services.auth`:
  - `class InvalidCredentials(Exception)`, `class TooManyAttempts(Exception)`
  - `authenticate(db: Session, *, email: str, password: str, limiter: RateLimiter, max_attempts: int, request_id: str | None) -> User`. The algorithm:
    1. key = `f"login:{normalize_email(email)}"`.
    2. `count = limiter.hit(key)`. A `RateLimiterUnavailable` propagates.
    3. If `count > max_attempts`, record audit `auth.login_rate_limited`, commit, raise `TooManyAttempts`. This happens before any password check, so the right password is still refused.
    4. Look up the user by normalised email.
    5. If there's no user, run `verify_password(password, DUMMY_PASSWORD_HASH)`. Otherwise run `verify_password(password, user.password_hash)`.
    6. If there's no user, the password is wrong, or `not user.is_active`: record audit `auth.login_failed` with `details={"email": normalized}` and `actor_user_id=None`, commit, raise `InvalidCredentials`.
    7. Otherwise `limiter.reset(key)`, record `auth.login_succeeded` (actor = user), and return the user. The caller creates the session and commits.
  - `create_session(db: Session, user: User, ttl: timedelta) -> tuple[str, datetime]`: returns `(raw_token, expires_at)` and stores only `hash_token(raw)`.
  - `resolve_session(db: Session, raw_token: str) -> User | None`: matches the hash, `revoked_at IS NULL`, `expires_at > now()`, and `user.is_active`.
  - `revoke_session(db: Session, raw_token: str) -> None`: sets `revoked_at = now()`.
- `app.api.deps`:
  - `get_db(request: Request) -> Iterator[Session]`: one session per request from `app.state.session_factory`, closed afterwards.
  - `get_rate_limiter(request: Request) -> RateLimiter`.
  - `get_current_user(request, db, creds: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False))) -> User`. Missing or invalid → `HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})`. Stores `request.state.user = user`.
  - `require_roles(*roles: Role) -> Callable[..., User]`. Returns a dependency that raises `HTTPException(403, "Insufficient permissions")` when `user.role not in roles`.
- Schemas (`app.schemas.auth`, all `model_config = ConfigDict(extra="forbid")`):
  - `LoginRequest(email: EmailStr, password: str = Field(min_length=1, max_length=128))`
  - `UserOut(id: UUID, email: str, role: Role, is_active: bool)` (`from_attributes=True`)
  - `LoginResponse(access_token: str, token_type: Literal["bearer"] = "bearer", expires_at: datetime, user: UserOut)`
- Routes (`app/api/v1/auth.py`, plain `def`):
  - `POST /auth/login` takes the limiter via `Depends(get_rate_limiter)`, so tests can override it. `app.services.auth` imports `verify_password` as a module-level name, so tests can monkeypatch it there. Returns 200 `LoginResponse`. `InvalidCredentials` → 401 `{"detail": "Invalid email or password"}`. `TooManyAttempts` → 429 `{"detail": "Too many login attempts. Try again later."}` with header `Retry-After: <login_window_seconds>`. `RateLimiterUnavailable` → 503 `{"detail": "Login temporarily unavailable"}`.
  - `POST /auth/logout` → 204, revokes the presented token, audits `auth.logout`.
  - `GET /auth/me` → `UserOut`.
- Test fixtures added to `tests/conftest.py`:
  - `api_client(db_session) -> TestClient`: `create_app(Settings(_env_file=None, app_env="test", rate_limit_backend="memory"))` with `dependency_overrides[get_db] = lambda: db_session`.
  - `make_user(db_session)`: a factory `(role: Role = "admin", email: str | None = None, password: str = "correct horse battery", is_active: bool = True) -> User`. Unique default email, flushed.
  - `login(api_client)`: a factory `(email: str, password: str = "correct horse battery") -> dict[str, str]` returning `{"Authorization": "Bearer <token>"}`. It asserts the 200.

  `db_session` commits inside the routes are absorbed by the savepoint mode (Task 1), so rollback still isolates tests.

- [ ] **Step 1: Write the failing tests** in `backend/tests/integration/test_auth_api.py` (marked `integration`)

```python
def test_login_me_logout_flow(api_client, make_user, login) -> None:
    u = make_user(role="operator", email="op@example.com")
    h = login("op@example.com")
    me = api_client.get("/api/v1/auth/me", headers=h)
    assert me.status_code == 200 and me.json() == {"id": str(u.id), "email": "op@example.com", "role": "operator", "is_active": True}

def test_login_response_has_no_secrets(api_client, make_user) -> None:
    make_user(email="a@example.com")
    r = api_client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "correct horse battery"})
    assert "password" not in r.text and "argon2" not in r.text and r.json()["token_type"] == "bearer"

def test_unknown_email_and_wrong_password_look_identical(api_client, make_user) -> None:
    make_user(email="real@example.com")
    a = api_client.post("/api/v1/auth/login", json={"email": "real@example.com", "password": "wrong password!!"})
    b = api_client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": "wrong password!!"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json() == {"detail": "Invalid email or password"}

def test_unknown_email_still_runs_password_hash(api_client, monkeypatch) -> None:
    calls = []
    real = auth_service.verify_password
    monkeypatch.setattr(auth_service, "verify_password", lambda p, h: calls.append(h) or real(p, h))
    api_client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": "whatever123456"})
    assert calls == [DUMMY_PASSWORD_HASH]

def test_login_email_is_case_insensitive(api_client, make_user, login) -> None:
    make_user(email="admin@example.com")
    assert login(" Admin@Example.COM ")["Authorization"].startswith("Bearer ")

def test_me_requires_auth(api_client) -> None:
    r = api_client.get("/api/v1/auth/me")
    assert r.status_code == 401 and r.headers["WWW-Authenticate"] == "Bearer"

def test_logout_revokes_token(api_client, make_user, login) -> None:
    make_user(email="a@example.com"); h = login("a@example.com")
    assert api_client.post("/api/v1/auth/logout", headers=h).status_code == 204
    assert api_client.get("/api/v1/auth/me", headers=h).status_code == 401

def test_expired_token_rejected(api_client, make_user, login, db_session) -> None:
    make_user(email="a@example.com"); h = login("a@example.com")
    db_session.execute(update(AuthSession).values(expires_at=func.now() - timedelta(seconds=1)))
    assert api_client.get("/api/v1/auth/me", headers=h).status_code == 401

def test_inactive_user_token_rejected(api_client, make_user, login, db_session) -> None:
    u = make_user(email="a@example.com"); h = login("a@example.com")
    u.is_active = False; db_session.flush()
    assert api_client.get("/api/v1/auth/me", headers=h).status_code == 401

def test_inactive_user_cannot_login(api_client, make_user) -> None:
    make_user(email="a@example.com", is_active=False)
    r = api_client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "correct horse battery"})
    assert r.status_code == 401

def test_login_rate_limited_after_five_failures(api_client, make_user) -> None:
    make_user(email="a@example.com")
    for _ in range(5):
        api_client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "wrong password!!"})
    r = api_client.post("/api/v1/auth/login", json={"email": "A@example.com", "password": "correct horse battery"})
    assert r.status_code == 429 and r.headers["Retry-After"] == "900"

def test_login_fails_closed_when_limiter_unavailable(api_client, make_user) -> None:
    class Down:
        def hit(self, key: str) -> int: raise RateLimiterUnavailable()
        def reset(self, key: str) -> None: raise RateLimiterUnavailable()
    api_client.app.dependency_overrides[get_rate_limiter] = lambda: Down()
    make_user(email="a@example.com")
    r = api_client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "correct horse battery"})
    assert r.status_code == 503 and "access_token" not in r.text

def test_login_audit_events_recorded(api_client, make_user, db_session) -> None:
    make_user(email="a@example.com")
    api_client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "wrong password!!"}, headers={"X-Request-ID": "req-1"})
    api_client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "correct horse battery"})
    events = db_session.scalars(select(AuditEvent).order_by(AuditEvent.created_at)).all()
    assert [e.action for e in events] == ["auth.login_failed", "auth.login_succeeded"]
    assert events[0].request_id == "req-1"
    assert all("password" not in json.dumps(e.details) for e in events)

def test_login_rejects_oversized_password(api_client) -> None:
    r = api_client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "x" * 129})
    assert r.status_code == 422
```

(`created_at` comes from `now()`, which is constant within one Postgres transaction. If ordering ties, order by `created_at, action` and assert as a set plus the `request_id` check. Record that as a ruling.)

- [ ] **Step 2: Run to verify failure.** Expected: errors (`api_client` fixture / imports missing).
- [ ] **Step 3: Implement** the settings, audit, auth service, deps, schemas, routes, and the `create_app` wiring.
- [ ] **Step 4: Run to verify pass** — the full `pytest -v -rs`. Expected: all pass.
- [ ] **Step 5: Commit** — `git commit -m "feat: add session-token auth with RBAC dependencies, rate limiting, and audit log"`

---

### Task 5: User administration and the first-admin bootstrap

**Files:**
- Modify: `backend/app/services/users.py`, `backend/app/api/v1/__init__.py`
- Create: `backend/app/schemas/users.py`, `backend/app/api/v1/users.py`, `backend/app/cli.py`
- Test: `backend/tests/integration/test_users_api.py`

**Interfaces:**
- `app.services.users`:
  - `class EmailAlreadyExists(Exception)`
  - `create_user(db: Session, *, email: str, password: str, role: Role, actor_user_id: uuid.UUID | None, request_id: str | None) -> User`. It normalises the email, checks for an existing user first, also catches `IntegrityError` → `EmailAlreadyExists`, hashes the password, and records the audit `user.created` with `details={"email": ..., "role": ...}`. It flushes but does not commit.
  - `list_users(db: Session, *, limit: int, offset: int) -> list[User]` (ordered by `created_at`).
- `app.schemas.users`: `UserCreate(email: EmailStr, password: str = Field(min_length=12, max_length=128), role: Role)` with `extra="forbid"`. Responses reuse `UserOut`.
- Routes, admin only via `require_roles("admin")`:
  - `POST /api/v1/users` → 201 `UserOut`, or 409 `{"detail": "A user with this email already exists"}`.
  - `GET /api/v1/users?limit=50&offset=0` → `list[UserOut]`, with `limit` 1–100.
- `app.cli`: `python -m app.cli create-admin --email EMAIL`.
  - Reads the password twice with `getpass.getpass`. A mismatch or a length outside 12–128 → message plus exit code 2.
  - Calls `create_user(..., role="admin", actor_user_id=None, request_id="cli")` and commits.
  - Prints `Admin created: <email>`. An existing email → `A user with this email already exists`, exit code 1.
  - Built with `argparse`. The logic lives in `run_create_admin(session_factory, email: str, password: str, confirm: str) -> int` so it can be tested without stdin.

- [ ] **Step 1: Write the failing tests** in `backend/tests/integration/test_users_api.py` (marked `integration`)

```python
def test_admin_creates_and_lists_user(api_client, make_user, login) -> None:
    make_user(email="admin@example.com"); h = login("admin@example.com")
    r = api_client.post("/api/v1/users", headers=h, json={"email": "New@Example.com", "password": "a-long-password", "role": "viewer"})
    assert r.status_code == 201 and r.json()["email"] == "new@example.com" and r.json()["role"] == "viewer"
    assert "new@example.com" in [u["email"] for u in api_client.get("/api/v1/users", headers=h).json()]

def test_duplicate_email_conflict_case_insensitive(api_client, make_user, login) -> None:
    make_user(email="admin@example.com"); h = login("admin@example.com")
    r = api_client.post("/api/v1/users", headers=h, json={"email": " ADMIN@example.com ", "password": "a-long-password", "role": "viewer"})
    assert r.status_code == 409

def test_non_admin_cannot_create_users(api_client, make_user, login) -> None:
    for role in ("operator", "viewer"):
        make_user(role=role, email=f"{role}@example.com"); h = login(f"{role}@example.com")
        r = api_client.post("/api/v1/users", headers=h, json={"email": "x@example.com", "password": "a-long-password", "role": "admin"})
        assert r.status_code == 403

def test_create_user_rejects_bad_input(api_client, make_user, login) -> None:
    make_user(email="admin@example.com"); h = login("admin@example.com")
    bad = [{"email": "nope", "password": "a-long-password", "role": "viewer"},
           {"email": "a@example.com", "password": "short", "role": "viewer"},
           {"email": "a@example.com", "password": "a-long-password", "role": "superuser"},
           {"email": "a@example.com", "password": "a-long-password", "role": "viewer", "is_active": False}]
    assert [api_client.post("/api/v1/users", headers=h, json=b).status_code for b in bad] == [422] * 4

def test_user_created_is_audited(api_client, make_user, login, db_session) -> None:
    admin = make_user(email="admin@example.com"); h = login("admin@example.com")
    api_client.post("/api/v1/users", headers=h, json={"email": "n@example.com", "password": "a-long-password", "role": "viewer"})
    ev = db_session.scalars(select(AuditEvent).where(AuditEvent.action == "user.created")).one()
    assert ev.actor_user_id == admin.id and ev.details == {"email": "n@example.com", "role": "viewer"}

def test_cli_create_admin(db_session) -> None:
    factory = lambda: db_session   # noqa: E731
    assert run_create_admin(factory, "boss@example.com", "a-long-password", "a-long-password") == 0
    assert run_create_admin(factory, "boss@example.com", "a-long-password", "a-long-password") == 1
    assert run_create_admin(factory, "b2@example.com", "a-long-password", "different-pass!") == 2
    assert db_session.scalars(select(User).where(User.email == "boss@example.com")).one().role == "admin"
```

(`run_create_admin` must not close a session it didn't create when it's given a factory returning the test session. Use `with session_factory() as db:` only when the factory is a `sessionmaker`. Otherwise use the session as it is, and record the choice as a ruling.)

- [ ] **Step 2: Run to verify failure.** Expected: 404s / ImportError.
- [ ] **Step 3: Implement** the service, schema, routes, and CLI.
- [ ] **Step 4: Run to verify pass** — the full `pytest -v -rs`.
- [ ] **Step 5: Manual check against the dev DB** (services up, `alembic upgrade head` done):
```powershell
.\.venv\Scripts\python.exe -m app.cli create-admin --email admin@example.com
```
Expected: two password prompts, then `Admin created: admin@example.com`.
- [ ] **Step 6: Commit** — `git commit -m "feat: add admin user management API and create-admin CLI"`

---

### Task 6: Core records — products and suppliers

**Files:**
- Create: `backend/app/services/catalog.py`, `backend/app/schemas/catalog.py`, `backend/app/api/v1/{products,suppliers}.py`
- Modify: `backend/app/api/v1/__init__.py`
- Test: `backend/tests/integration/test_catalog_api.py`

**Interfaces:**
- `app.services.catalog`:
  - `create_product(db, *, data: ProductCreate, actor: User, request_id: str | None) -> Product`
  - `list_products(db, *, limit: int, offset: int) -> list[Product]`
  - `get_product(db, product_id: UUID) -> Product | None`
  - The same three for suppliers (`create_supplier`, `list_suppliers`, `get_supplier`).
  - Creates record audit `product.created` / `supplier.created` with `entity_type` and `entity_id=str(id)`, and set `created_by_id=actor.id`.
- `app.schemas.catalog`, all `extra="forbid"`:
  - `ProductCreate(name: str = Field(min_length=1, max_length=200), category: str | None = Field(None, max_length=100), description: str | None = Field(None, max_length=5000))`. `name` and `category` are whitespace-stripped.
  - `ProductOut(id, name, category, description, status, created_at)`.
  - `SupplierCreate(name: str = Field(min_length=1, max_length=200), website: HttpUrl | None = None, country: str | None = Field(None, pattern=r"^[A-Za-z]{2}$"))`. `country` is upper-cased. `website` is stored as `str` and capped at 500 characters.
  - `SupplierOut(id, name, website, country, verification_status, created_at)`.
- Routes:
  - Create: `POST /api/v1/products` and `POST /api/v1/suppliers` → 201, with `require_roles("admin", "operator")`.
  - List: `GET /api/v1/products` and `GET /api/v1/suppliers` (`limit` 1–100 default 50, `offset` ≥ 0) → list, open to any authenticated user (`require_roles("admin", "operator", "viewer")`).
  - Get: `GET /api/v1/products/{id}` and `GET /api/v1/suppliers/{id}` → 200, or 404 `{"detail": "Product not found"}` / `{"detail": "Supplier not found"}`, with the same any-role rule as the lists.

- [ ] **Step 1: Write the failing tests** in `backend/tests/integration/test_catalog_api.py` (marked `integration`)

```python
def test_admin_creates_and_retrieves_product(api_client, make_user, login) -> None:   # PRD Phase 1 exit criterion
    make_user(email="admin@example.com"); h = login("admin@example.com")
    r = api_client.post("/api/v1/products", headers=h, json={"name": "  Neck Fan ", "category": "Gadgets"})
    assert r.status_code == 201
    p = r.json(); assert p["name"] == "Neck Fan" and p["status"] == "candidate"
    assert api_client.get(f"/api/v1/products/{p['id']}", headers=h).json() == p
    assert p["id"] in [x["id"] for x in api_client.get("/api/v1/products", headers=h).json()]

def test_admin_creates_and_retrieves_supplier(api_client, make_user, login) -> None:
    make_user(email="admin@example.com"); h = login("admin@example.com")
    r = api_client.post("/api/v1/suppliers", headers=h, json={"name": "Acme", "website": "https://acme.example", "country": "in"})
    assert r.status_code == 201
    s = r.json(); assert s["country"] == "IN" and s["verification_status"] == "unverified"
    assert api_client.get(f"/api/v1/suppliers/{s['id']}", headers=h).json() == s

def test_viewer_can_read_but_cannot_create_product(api_client, make_user, login) -> None:
    make_user(role="viewer", email="v@example.com"); h = login("v@example.com")
    assert api_client.get("/api/v1/products", headers=h).status_code == 200
    assert api_client.post("/api/v1/products", headers=h, json={"name": "X"}).status_code == 403

def test_operator_can_create_product(api_client, make_user, login) -> None:
    make_user(role="operator", email="o@example.com"); h = login("o@example.com")
    assert api_client.post("/api/v1/products", headers=h, json={"name": "X"}).status_code == 201

def test_supplier_create_rejects_verification_status(api_client, make_user, login) -> None:
    make_user(email="admin@example.com"); h = login("admin@example.com")
    r = api_client.post("/api/v1/suppliers", headers=h, json={"name": "Acme", "verification_status": "verified"})
    assert r.status_code == 422

def test_catalog_requires_auth(api_client) -> None:
    assert api_client.get("/api/v1/products").status_code == 401
    assert api_client.post("/api/v1/suppliers", json={"name": "A"}).status_code == 401

def test_unknown_and_malformed_ids(api_client, make_user, login) -> None:
    make_user(email="admin@example.com"); h = login("admin@example.com")
    assert api_client.get(f"/api/v1/products/{uuid.uuid4()}", headers=h).status_code == 404
    assert api_client.get("/api/v1/products/not-a-uuid", headers=h).status_code == 422

def test_catalog_input_validation(api_client, make_user, login) -> None:
    make_user(email="admin@example.com"); h = login("admin@example.com")
    assert api_client.post("/api/v1/products", headers=h, json={"name": "   "}).status_code == 422
    assert api_client.post("/api/v1/products", headers=h, json={"name": "x" * 201}).status_code == 422
    assert api_client.post("/api/v1/suppliers", headers=h, json={"name": "A", "website": "javascript:alert(1)"}).status_code == 422
    assert api_client.post("/api/v1/suppliers", headers=h, json={"name": "A", "country": "IND"}).status_code == 422
    assert api_client.get("/api/v1/products?limit=101", headers=h).status_code == 422

def test_product_created_is_audited(api_client, make_user, login, db_session) -> None:
    admin = make_user(email="admin@example.com"); h = login("admin@example.com")
    pid = api_client.post("/api/v1/products", headers=h, json={"name": "X"}).json()["id"]
    ev = db_session.scalars(select(AuditEvent).where(AuditEvent.action == "product.created")).one()
    assert (ev.actor_user_id, ev.entity_type, ev.entity_id) == (admin.id, "product", pid)
```

(Whitespace-only `name` must fail. Strip first, then apply `min_length=1`, using a `field_validator(mode="before")` or `StringConstraints(strip_whitespace=True)`.)

- [ ] **Step 2: Run to verify failure.** Expected: 404 (routes missing).
- [ ] **Step 3: Implement** the service, schemas, and routes.
- [ ] **Step 4: Run to verify pass** — the full `pytest -v -rs`.
- [ ] **Step 5: Commit** — `git commit -m "feat: add products and suppliers core records API"`

---

### Task 7: Gates, docs, and the phase report

**Files:**
- Modify: `scripts/check.ps1`, `.github/workflows/ci.yml`, `README.md`, `docs/architecture.md`, `docs/threat-model.md`
- Create: `docs/phase-reports/phase-1.md`

**Interfaces:**
- `check.ps1` final step becomes `pytest -q -rs` (all tests). Integration tests self-skip locally when Docker is down, and the `-rs` output shows that. CI's `checks` job keeps `-m "not integration"`. CI's `integration` job is unchanged, apart from the DB tests running there automatically (the `_test` DB is created by the fixture; `POSTGRES_USER` has CREATEDB rights as superuser in the service container).

- [ ] **Step 1: Update `check.ps1`**, then run `powershell -ExecutionPolicy Bypass -File scripts\check.ps1` with services up. Expected: ruff, format, and mypy all pass, pytest shows 0 failed and 0 skipped, and the script prints `All checks passed.`
- [ ] **Step 2: README.** Add a section "Phase 1: logging in", covering:
  - `alembic upgrade head` (backend folder) and what a migration is, in one sentence.
  - The `create-admin` CLI.
  - Logging in from PowerShell:
    ```powershell
    $r = Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/auth/login -ContentType "application/json" -Body '{"email":"admin@example.com","password":"<yours>"}'
    $h = @{ Authorization = "Bearer $($r.access_token)" }
    ```
  - Then `Invoke-RestMethod http://127.0.0.1:8000/api/v1/auth/me -Headers $h`, creating a product, and listing products, each with expected output.
  - Roles table: who can do what.
  - New env vars.
  - That the interactive docs at `/docs` have an **Authorize** button.

  Every command must be one actually run in Step 4.
- [ ] **Step 3: Docs.**
  - `architecture.md`: mark Phase 1 boxes done. Add decisions: sync SQLAlchemy and why, opaque tokens over JWT and why, rate-limit fail-closed, test DB isolation.
  - `threat-model.md`: move T9 (auth/RBAC) and the login half of T10 to "enforced". Add T15, user enumeration (equal responses + dummy hash), and T16, session theft (hashed tokens at rest, 8 h expiry, server-side revocation).
- [ ] **Step 4: Manual end-to-end** (services up, server running, admin created in Task 5). Run every README command from Step 2 and compare its output to what the README says. Expected: they match.
- [ ] **Step 5: Phase report** `docs/phase-reports/phase-1.md` in the CLAUDE.md §19 format, with real test counts from Step 1 and the next phase suggested (Phase 2 — LLM provider, guardrails, Langfuse). Do not start Phase 2.
- [ ] **Step 6: Commit** — `git commit -m "docs: Phase 1 README, architecture, threat model, and report; run full suite in check script"`

---

## Phase 1 exit criteria (PRD §15) → where met

| Criterion | Proven by |
|---|---|
| FastAPI application and versioned API routes | `/api/v1/*` routers (T4–T6) |
| PostgreSQL and migrations | Alembic `0001_core`, `test_migration_downgrade_and_upgrade_roundtrip` (T2) |
| Users, RBAC, audit events, core entities | T2 models; `require_roles` tests (T4–T6); audit tests (T4–T6) |
| Request validation and rate limiting | `extra="forbid"` + length tests (T4–T6); login limiter tests (T3–T4) |
| Integration-test fixtures | `tests/db_fixtures.py` (T1) |
| **Exit: authenticated admin can create and retrieve core records** | `test_admin_creates_and_retrieves_product`, `test_admin_creates_and_retrieves_supplier` (T6) + manual run (T7) |
| FR-01 secure login/logout, hashing, sessions, audit | T3–T4 |
