# ClientFlow CRM — Docker Readiness Audit and Resolution Record

> **Status (updated 2026-12-12, after Docker Phases 1A, 1B and 2).** All
> three blockers found by the initial audit (B1–B3) are **resolved**. The
> Dockerfile, `.dockerignore` and Docker Compose stack are **implemented
> and verified**. The document has these parts:
>
> - **Part A, sections 1–10:** the original readiness audit, kept
>   unchanged as the historical baseline. Its statements describe the
>   repository *before* any Docker work. For example, it says that no
>   Dockerfile exists yet.
> - **Part B:** how each finding was resolved.
> - **Part C:** the completed Dockerfile and Docker Compose work.
> - **Part D:** final verification results.
> - **Part E:** items still open.
>
> All of this work is uncommitted on `main` @ `f6d7b84` at the time of writing.

# Part A — Initial readiness findings (historical baseline)

| | |
|---|---|
| **Date** | 2026-12-12 |
| **Branch / HEAD audited** | `main` @ `f6d7b84` (in sync with `origin/main`) |
| **Scope** | Read-only inspection of configuration, dependencies, migrations, runtime, Docker readiness and security |
| **Database strategy (confirmed)** | SQLite for local dev and tests · PostgreSQL on Azure · Flask-SQLAlchemy · Flask-Migrate/Alembic · entry point `wsgi:app` |

**Classification key:** `READY` — no change needed · `NEEDS CHANGE` — change recommended before or during the Docker milestone · `BLOCKER` — must be resolved before a working PostgreSQL container deployment · `NOT APPLICABLE`

**How findings were verified.** Every finding below comes from reading the tracked source, plus these non-destructive probes:

- `flask db heads` / `flask db history`, run against an in-memory SQLite URL.
- Both migrations and the model metadata rendered **offline** as PostgreSQL SQL, using Alembic's `as_sql` mode and SQLAlchemy's PostgreSQL dialect. No database, no driver, no connection.
- A test-client request to `/login` with `SECRET_KEY` deliberately empty, against an in-memory database.
- Engine creation with `postgres://` and `postgresql://` URLs. Both fail before any network access, as the findings show.

No migrations were run against `instance/clientflow.db`. No packages were installed and no application files were modified.

---

## 1. Executive summary

The application is **structurally well prepared** for containerisation:

- Configuration is environment-driven (`DATABASE_URL`, `SECRET_KEY`, `SESSION_COOKIE_SECURE`), with SQLite as the local default.
- The app uses an application factory and a clean `wsgi:app` entry point.
- No secrets are hardcoded, and `.env`, `instance/` and `*.db` are git-ignored.
- **Both Alembic migrations render as clean, standard PostgreSQL SQL**, and the final migrated schema matches the models exactly.

These gaps prevent a working **PostgreSQL** container today:

| # | Blocker | Why |
|---|---|---|
| B1 | **No PostgreSQL driver** in `requirements.txt` | Verified: a `postgresql://` URL fails with `ModuleNotFoundError: No module named 'psycopg'` |
| B2 | **No production WSGI server** (Gunicorn) | Only the Flask development server is available; it is not for production |
| B3 | **No `/health` endpoint** | Required by the project plan (CLAUDE.md §4, §12) for Docker `HEALTHCHECK`, the Azure health check and pipeline verification |

**High-priority changes (not blockers):**

- Pin SQLAlchemy and the other transitive dependencies. The default PostgreSQL driver depends on the SQLAlchemy version.
- Fail fast when `SECRET_KEY` is missing. It currently causes a 500 error on every page.
- Normalise `postgres://` URLs.
- Add `pool_pre_ping`.
- Create `.dockerignore` before the first build. Otherwise the local `.env`, `instance/clientflow.db` and the 64 MB Windows `.venv` would enter the build context.

The Docker files (`Dockerfile`, `.dockerignore`, `docker-compose.yml`) do not exist yet, as expected.

---

## 2. Existing configuration findings

| ID | Finding | Status |
|---|---|---|
| C1 | `config.py` reads `DATABASE_URL` from the environment; if unset, it falls back to `sqlite:///<project>/instance/clientflow.db` (absolute path built from `BASE_DIR`). **SQLite remains the local default.** | READY |
| C2 | PostgreSQL is selected purely by setting `DATABASE_URL`. No code path forces SQLite once the variable is set. The hardcoded SQLite path is only a fallback, so a deployment that sets `DATABASE_URL` never depends on it. | READY |
| C3 | `load_dotenv()` in `config.py` loads `.env` when present. In a container no `.env` exists (it must be excluded, see S4), so real environment variables / Azure App Settings take effect. `load_dotenv` never overrides variables already set. | READY |
| C4 | `SECRET_KEY = os.environ.get("SECRET_KEY")` has **no fallback and no validation**. Verified: with an empty `SECRET_KEY`, `GET /login` returns **500** (`RuntimeError: The session is unavailable because no secret key was set`). The app *starts* fine, so a misconfigured container would pass a naive "process is up" check while every page fails. Recommend failing fast at startup outside tests. | NEEDS CHANGE |
| C5 | `DATABASE_URL` scheme handling: a `postgres://…` URL is rejected by SQLAlchemy (verified: `NoSuchModuleError: Can't load plugin: sqlalchemy.dialects:postgres`). Some platforms and tools still emit `postgres://`. Recommend normalising `postgres://` to `postgresql://` in `config.py`. | NEEDS CHANGE |
| C6 | No `SQLALCHEMY_ENGINE_OPTIONS`. Against managed PostgreSQL (Azure Flexible Server), idle connections can be closed server-side; recommend `{"pool_pre_ping": True}` (and optionally `pool_recycle`) **only for non-SQLite URLs**. | NEEDS CHANGE |
| C7 | TLS to Azure PostgreSQL: supplied via the URL (`?sslmode=require`), so no code change is needed. Document it in `.env.example`. | READY |
| C8 | `TestConfig` uses `sqlite:///:memory:` and its own test-only key, so it is isolated from `DATABASE_URL` and from any container setting. | READY |
| C9 | Application factory `create_app()` in `app/__init__.py`, with extensions in `app/extensions.py`, blueprints registered centrally, and `wsgi.py` exposing `app = create_app()`. | READY |
| C10 | `create_app()` runs `os.makedirs(app.instance_path, exist_ok=True)` at startup even when PostgreSQL is used. In the image, `/app/instance` must therefore be writable by the runtime user (relevant if the container runs as non-root). | NEEDS CHANGE (Dockerfile) |
| C11 | SQLite foreign-key pragma listener: guarded by `isinstance(dbapi_connection, sqlite3.Connection)`, so it is a no-op on PostgreSQL. Importing `sqlite3` is fine; it is in the standard library and present in `python:*-slim` images. | READY |
| C12 | `SESSION_COOKIE_SECURE` is environment-driven (default off locally); set it to `true` in Azure. HttpOnly and SameSite=Lax are always on. | READY |
| C13 | No `debug=True`, no `app.run()` and no `DEBUG` setting anywhere in application code. | READY |
| C14 | No `ProxyFix`. Azure App Service terminates TLS and forwards plain HTTP, so `request.scheme` will read `http`. Current impact is low, because the app's redirects are relative and `url_for` is not used with `_external=True`. Recommended for correctness, e.g. future absolute URLs and secure-cookie reasoning. | NEEDS CHANGE (low) |

## 3. PostgreSQL compatibility findings

| ID | Finding | Status |
|---|---|---|
| P1 | **Model DDL renders cleanly for PostgreSQL:** `SERIAL` primary keys, `VARCHAR(n)`, `TEXT`, `NUMERIC(10, 2)`, `DATE`, `TIMESTAMP WITHOUT TIME ZONE`. All CHECK constraints use standard SQL string literals, and FK actions (`ON DELETE RESTRICT` / `SET NULL`) are native. | READY |
| P2 | Searches use `.ilike()` (`contacts.py:63`, `leads.py:81`). PostgreSQL executes native `ILIKE`; SQLite emulates it with `lower(...) LIKE lower(...)`. Results are case-insensitive on both. | READY |
| P3 | No raw SQL, `text()`, `func.*` dialect functions, `strftime` in queries, collations or SQLite-specific types in application code. (`strftime` appears only in Jinja templates, on Python `datetime` objects.) | READY |
| P4 | Money: `Deal.value` is `Numeric(10, 2)`, and dashboard totals are summed in Python as `Decimal` (`_sum_deal_values`), so behaviour is identical on both backends. | READY |
| P5 | Timestamps: `_utcnow()` returns a **timezone-aware** UTC `datetime`, stored in `TIMESTAMP WITHOUT TIME ZONE` columns. PostgreSQL converts the aware value to the session time zone before dropping the offset. Azure PostgreSQL defaults to `UTC`, so the stored values stay UTC. Keep the server/database `TimeZone` at UTC. | READY (note) |
| P6 | "Today" for overdue/upcoming logic is `date.today()`, i.e. the **container's local date**. Docker images default to UTC. If users work in a different time zone (e.g. UTC+5), the day boundary will shift by those hours. This is a pre-existing design decision: either accept UTC, or set `TZ` in the container (and make sure `tzdata` is present in the image). | NEEDS CHANGE (decision) |
| P7 | Email uniqueness relies on application-level lowercasing (`normalize_email`) plus `UNIQUE(email)`. It behaves the same on both backends because values are normalised before insert. | READY |
| P8 | Default driver depends on the SQLAlchemy version. The installed SQLAlchemy **2.1.9** maps `postgresql://` to **psycopg (v3)** (verified error: `No module named 'psycopg'`). SQLAlchemy 2.0.x maps the same URL to **psycopg2**. SQLAlchemy is **not pinned** in `requirements.txt` (it arrives transitively via Flask-SQLAlchemy), so a fresh Docker build could resolve a different version and need a different driver. See D3. | NEEDS CHANGE (high) |

## 4. Dependency gaps

Current `requirements.txt`, all pinned:

- Flask 3.1.3
- Flask-SQLAlchemy 3.1.1
- Flask-Login 0.6.3
- Flask-Migrate 4.1.0
- Flask-WTF 1.3.0
- email-validator 2.4.0
- python-dotenv 1.2.4
- pytest 9.2.0

These are installed in the local `.venv` (Python 3.12.10) but **not** pinned:

- SQLAlchemy 2.1.9
- alembic 1.20.1
- Werkzeug 3.1.9
- Jinja2 3.1.6
- WTForms 3.3.2
- Mako 1.4.3

| ID | Finding | Status |
|---|---|---|
| D1 | **No PostgreSQL driver.** Recommendation: **`psycopg[binary]` (psycopg 3)**, pinned to an exact 3.x version at implementation time. It is the driver SQLAlchemy 2.1 uses by default for `postgresql://`, it ships manylinux wheels (no compiler or `libpq-dev` needed on `python:3.12-slim`), and it is actively maintained. Change: one line in `requirements.txt`. *(Alternative: `psycopg2-binary` with explicit `postgresql+psycopg2://` URLs. Not recommended, because it adds a URL convention to remember.)* | BLOCKER |
| D2 | **No production WSGI server.** Recommendation: **`gunicorn`**, pinned exactly at implementation time. It is the standard for Linux containers and for Azure App Service for Containers. It runs inside the Linux image only; local Windows development keeps using `flask run`, and installing it on Windows is harmless. | BLOCKER |
| D3 | **Transitive dependencies unpinned** (SQLAlchemy, alembic, Werkzeug, Jinja2, WTForms, …). Reproducible images need exact versions. Recommendation: add explicit pins at least for `SQLAlchemy` and `alembic`, matching the versions that the 114 tests currently pass on (2.1.9 / 1.20.1), or adopt a fully frozen lock. | NEEDS CHANGE |
| D4 | `pytest` is in the runtime requirements, so it would be installed into the production image. Recommendation: move it to a `requirements-dev.txt` (which includes `-r requirements.txt`). If keeping a single file is preferred for simplicity, it is harmless, just unnecessary weight. | NEEDS CHANGE (low) |
| D5 | Bootstrap 5.3.3 CSS/JS load from `cdn.jsdelivr.net` at runtime. This is unaffected by Docker, but the deployed app needs outbound access from users' browsers to the CDN (normal). | NOT APPLICABLE |

## 5. Migration compatibility findings

| ID | Finding | Status |
|---|---|---|
| M1 | Two migrations, linear history, **single head `5063a7d87517`**: `<base> → 62e63e98cc14` (initial five-table schema) `→ 5063a7d87517` (make `activities.title` NOT NULL). | READY |
| M2 | `migrations/env.py` is the unmodified Flask-Migrate template. It takes the URL from the app's engine (so it follows `DATABASE_URL`), and Flask-Migrate 4.x supplies `render_as_batch=True`. | READY |
| M3 | Batch mode on PostgreSQL: `batch_alter_table` only performs table *recreation* on SQLite; on PostgreSQL it emits ordinary DDL. **Verified offline:** migration 2 renders as `ALTER TABLE activities ALTER COLUMN title SET NOT NULL;` | READY |
| M4 | **Offline PostgreSQL rendering of both migrations succeeded.** The resulting schema (tables, types, CHECK/FK constraints, indexes, `title NOT NULL`) is identical to the model DDL. No SQLite-specific SQL or operations were found. | READY |
| M5 | Migration 2 has no backfill of NULL titles. On a **fresh** PostgreSQL database (the Azure plan) this is irrelevant. It would only fail if a PostgreSQL database were ever populated at revision `62e63e98cc14` with NULL titles. | READY (note) |
| M6 | Constraint naming: CHECK constraints and indexes are named, but **FK and UNIQUE constraints are unnamed** (no `naming_convention` on the metadata), so PostgreSQL will auto-name them (e.g. `deals_contact_id_fkey`). This has no effect today. If a future migration has to drop or alter one of them, it will need the backend-specific name. Consider a naming convention before the schema evolves, but do not change the approved schema now. | READY (note) |
| M7 | Migration execution strategy: the project plan requires `flask db upgrade` as a **controlled deployment step** before health verification, not automatically on every container start. In the container, the Flask CLI must locate the app via `FLASK_APP=wsgi` (or `flask --app wsgi db upgrade`). | NEEDS CHANGE (Dockerfile env) |

## 6. Production runtime recommendations

| ID | Finding / recommendation | Status |
|---|---|---|
| R1 | `wsgi:app` is a module-level app object built by the factory, which is suitable for Gunicorn as-is: `gunicorn --bind 0.0.0.0:8000 --workers 2 --access-logfile - --error-logfile - wsgi:app`. | READY |
| R2 | Gunicorn is required (D2). Start with 2 sync workers (adequate for a small CRM on a basic App Service plan); make the count configurable via `GUNICORN_CMD_ARGS` or an env var. | BLOCKER (see D2) |
| R3 | Static files: Flask serves `/static` (one CSS file, two small JS files), and Bootstrap comes from a CDN. At this scale, serving through Gunicorn is acceptable, so no WhiteNoise or Nginx is needed. | READY |
| R4 | **Health endpoint:** none exists. Recommend `GET /health`, unauthenticated, CSRF-irrelevant (GET), returning JSON such as `{"status": "ok"}` with **200** when the app is up and a lightweight `SELECT 1` succeeds, and **503** when the database is unreachable. Add tests. This is the planned "DevOps readiness step" (CLAUDE.md §12); it should be implemented as its own small approved step **before** the Dockerfile so the image's `HEALTHCHECK` can use it. | BLOCKER |
| R5 | Port: listen on `0.0.0.0:8000`; on Azure set `WEBSITES_PORT=8000`. | NEEDS CHANGE (Dockerfile / Azure setting) |
| R6 | Logging: no custom logging configuration. Gunicorn access/error logs to stdout/stderr are captured by Docker and Azure Log Stream, which is sufficient. | READY |
| R7 | Initial login account: `flask create-admin` prompts interactively for email and password, by design never via env vars or the command line. In containers this works with `docker exec -it <container> flask --app wsgi create-admin` locally and via **SSH** in Azure App Service. Document this as an operational step. No code change is needed unless non-interactive seeding is later required by the pipeline. | READY (note) |
| R8 | **Required environment variables** for the container:<br>• `SECRET_KEY`: **required**, from Azure App Settings / Key Vault / GitHub Secrets / Jenkins Credentials.<br>• `DATABASE_URL`: **required in Azure** (`postgresql://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require`; URL-encode special characters in the password). Optional locally, where it falls back to SQLite.<br>• `SESSION_COOKIE_SECURE=true`: in Azure (HTTPS).<br>• `FLASK_APP=wsgi`: set in the image, for `flask db upgrade` / `create-admin`.<br>• `WEBSITES_PORT=8000`: Azure App Setting.<br>• *Optional:* `TZ` (see P6), `GUNICORN_CMD_ARGS`. | NEEDS CHANGE (document in `.env.example`) |

## 7. Security findings

| ID | Finding | Status |
|---|---|---|
| S1 | No secrets hardcoded in application code. The only literal key is `TestConfig.SECRET_KEY = "test-secret-key"`, used exclusively by the test suite. | READY |
| S2 | `.gitignore` excludes `.env`, `.env.*` (except `.env.example`), `instance/`, `*.db`/`*.sqlite*`, `.venv/`, caches and logs. Verified: no `.env`, database, key or credential file is tracked by Git. | READY |
| S3 | A local `.env` exists, containing a real `SECRET_KEY` (value not inspected or reproduced here) and an empty `DATABASE_URL`. It is correctly untracked. | READY |
| S4 | **No `.dockerignore` exists.** Without one, a `COPY . .` would place `.env` (secret key), `instance/clientflow.db` (local data), the Windows `.venv` (~64 MB, unusable on Linux), `.git`, `__pycache__`, `.pytest_cache`, and the project notes (`CLAUDE.md`, `PROJECT_TRACKER.md`) into the build context and image. `.dockerignore` must exist **before the first `docker build`**. | NEEDS CHANGE (critical before build) |
| S5 | Database credentials are supplied only through `DATABASE_URL` (environment), never in code or committed files. | READY |
| S6 | `SECRET_KEY` absence is not detected at startup (C4). In production that is a correctness and availability issue, not a leak. | NEEDS CHANGE |
| S7 | Container user: run as a **non-root** user in the image, with ownership of `/app/instance` (C10). | NEEDS CHANGE (Dockerfile) |
| S8 | CSRF (Flask-WTF) is global; logout is POST-only (verified 405 on GET in the previous audit). The future `/health` must be GET-only and must not expose versions, config or connection details. | READY |

## 8. Blockers that must be resolved

| # | Blocker | Resolution |
|---|---|---|
| **B1** | No PostgreSQL driver (D1) | Add pinned `psycopg[binary]` to `requirements.txt`. |
| **B2** | No production WSGI server (D2 / R2) | Add pinned `gunicorn` to `requirements.txt`; use it as the image `CMD`. |
| **B3** | No `/health` endpoint (R4) | Implement `GET /health` with a DB check plus tests, as its own approved DevOps-readiness step. |

**Must happen before the first image build (not app blockers):**

- Create `.dockerignore` (S4).
- Pin SQLAlchemy and alembic (D3 / P8).

## 9. Recommended Docker implementation plan

Each step follows the project's Plan → Implement → Verify → Report → Review → Commit workflow and needs your approval before it starts.

**Step 1 — Application readiness (small code change)**

1. `requirements.txt`: add `psycopg[binary]`, `gunicorn`, and explicit pins for `SQLAlchemy` and `alembic`. Optionally split `pytest` into `requirements-dev.txt`.
2. `config.py` (no change to defaults or local behaviour):
   - Normalise `postgres://` to `postgresql://`.
   - Add `SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}` for non-SQLite URLs.
   - Fail fast with a clear error when `SECRET_KEY` is missing, outside `TestConfig`.
3. `/health` endpoint plus tests (healthy → 200; DB failure → 503; reachable without login).
4. *(Optional, low priority)* `ProxyFix` for Azure's TLS-terminating proxy.
5. Verify: `pytest -v`, `flask db check`, `git diff --check`.

**Step 2 — Container files**

1. `.dockerignore`: exclude `.git`, `.venv`, `.env`, `.env.*` (keep `.env.example`), `instance/`, `*.db`, `__pycache__/`, `.pytest_cache/`, `tests/` (unless the image is also used for CI tests), editor/OS files, `*.md` project notes.
2. `Dockerfile`:
   - `python:3.12-slim` (matches local Python 3.12).
   - `PYTHONDONTWRITEBYTECODE=1`, `PYTHONUNBUFFERED=1`.
   - Install requirements first, for layer caching, with `--no-cache-dir`.
   - Copy only `app/`, `migrations/`, `config.py` and `wsgi.py`.
   - Non-root user owning `/app` (including `instance/`).
   - `ENV FLASK_APP=wsgi`, `EXPOSE 8000`.
   - `HEALTHCHECK` calling `/health` with Python's `urllib`, so curl is not needed.
   - `CMD gunicorn --bind 0.0.0.0:8000 --workers 2 --access-logfile - --error-logfile - wsgi:app`.
   - **No automatic migrations on start.**
3. `docker-compose.yml` (local verification only): `web` (the image) plus `db` (`postgres:16`, credentials from a local untracked `.env`, named volume). This proves the PostgreSQL path end to end before Azure.

**Step 3 — Verification**

1. `docker build -t clientflow-crm:local .`
2. **SQLite run:** `docker run` with `SECRET_KEY` only, then `/health` returns 200 and the login page loads.
3. **PostgreSQL run** via compose:
   - `docker compose run --rm web flask db upgrade` creates the schema.
   - `flask db check` reports no drift.
   - `flask create-admin` (interactive).
   - Log in and do a CRUD smoke test.
   - `/health` returns 200; stopping `db` makes `/health` return 503.
4. Confirm that the image contains no `.env`, `*.db` or `.venv`: `docker run --rm … ls -la /app`.
5. Record the evidence (screenshots/logs) for the assignment.

**Step 4 (later milestones):** Docker Hub tagging with the commit SHA, GitHub Actions/Jenkins, Azure App Service with PostgreSQL, and the rollback demonstration.

## 10. Exact files that would need to be created or modified

**Modify (existing):**

| File | Change | Step |
|---|---|---|
| `requirements.txt` | Add `psycopg[binary]`, `gunicorn`; pin `SQLAlchemy`, `alembic` (optionally move `pytest` out) | 1 |
| `config.py` | `postgres://` normalisation · `SQLALCHEMY_ENGINE_OPTIONS` (pre-ping, non-SQLite only) · `SECRET_KEY` fail-fast outside tests | 1 |
| `app/routes/main.py` *(or a new small blueprint)* | `GET /health` | 1 |
| `app/__init__.py` | Register the health blueprint if a separate one is used; optional `ProxyFix` | 1 |
| `.env.example` | Document `DATABASE_URL` PostgreSQL format with `sslmode=require`, `SESSION_COOKIE_SECURE`, optional `TZ` (placeholders only, no real values) | 1 |

**Create (new):**

| File | Purpose | Step |
|---|---|---|
| `tests/test_health.py` | Health endpoint tests (200, 503 on DB failure, no auth required) | 1 |
| `requirements-dev.txt` *(optional)* | `-r requirements.txt` + `pytest` | 1 |
| `.dockerignore` | Keep secrets, local DB, venv and VCS data out of the build context | 2 |
| `Dockerfile` | Production image (Gunicorn, non-root, healthcheck) | 2 |
| `docker-compose.yml` | Local app + PostgreSQL verification stack | 2 |

**Unchanged:**

- `wsgi.py` (already `wsgi:app`).
- `migrations/` (already PostgreSQL-compatible).
- `app/models.py` (approved schema; no change needed).
- All templates and static files.

---

*Part A was the only file created by the initial audit, which modified no application code, configuration, dependency or database. Parts B–E below record the work done afterwards.*

---

# Part B — Resolution of the initial findings

## B.1 Blockers (all resolved)

| # | Initial blocker | Resolution | Phase |
|---|---|---|---|
| **B1** | No PostgreSQL driver (D1) | `psycopg[binary]==3.3.10` added. SQLAlchemy 2.1.9 maps `postgresql://` to it (verified: dialect driver `psycopg`, binary implementation in the image). | 1A |
| **B2** | No production WSGI server (D2 / R2) | `gunicorn==27.0.1` added and used as the image `CMD` (`wsgi:app`, 2 sync workers). | 1A / 1B |
| **B3** | No `/health` endpoint (R4) | `GET /health` in a separate blueprint (`app/routes/health.py`). No login needed; GET only; `Cache-Control: no-store`. **200** when the DB answers; **503** when it does not, with no error details, paths or credentials in the response. | 1A |

Additional `/health` behaviour, from the Phase 1A review correction:

- **SQLite file:** if the database file is missing, `/health` returns 503 *without creating it*.
- **SQLite schema:** it returns 503 unless every model table exists.
- **PostgreSQL:** it checks connectivity only (`SELECT 1`) and does **not** verify migrations. See E.1.

## B.2 Other findings

| ID | Initial status | Outcome |
|---|---|---|
| C4 / S6 | `SECRET_KEY` missing gave 500s at request time | **Resolved.** The app fails at startup with `ConfigurationError` when the key is missing, blank or shorter than 16 characters, and the value is never included in the message. Test runs are exempt. |
| C5 | `postgres://` rejected | **Resolved.** It is normalised to `postgresql://` in `config.py`. |
| C6 | No engine options | **Resolved.** `pool_pre_ping=True` for non-SQLite URLs only; the test config uses `{}`. |
| C7 | TLS via `sslmode=require` | **Documented** in `.env.example`. |
| C10 / S7 | `instance/` must be writable; non-root user | **Resolved.** The image runs as `clientflow` (uid 999). The code is root-owned and read-only; only `/app/instance` is writable (0750). |
| C14 | No `ProxyFix` | **Open (low).** See Part E. |
| P6 | "Today" used the container's local date | **Resolved.** `app.utils.local_today()` uses `APP_TIMEZONE` (default `Asia/Karachi`, via the `tzdata` package) for the Dashboard and the Activities list. Stored timestamps stay UTC; `due_date` remains a plain DATE. The image also sets `TZ=Asia/Karachi`. |
| P8 / D3 | SQLAlchemy unpinned, so the driver could change | **Mostly resolved.** `SQLAlchemy==2.1.9` and `alembic==1.20.1` are pinned. Other indirect dependencies are still unpinned (Part E). |
| D4 | `pytest` in runtime requirements | **Open (low).** It is still installed in the image (Part E). |
| M6 | Unnamed FK/UNIQUE constraints | **Open (note).** No change to the approved schema. |
| M7 | Flask CLI in the container | **Resolved.** `ENV FLASK_APP=wsgi` in the image. Migrations are a separate, explicit command. |
| R5 | Port 8000 | **Resolved** in the image (`EXPOSE 8000`, bind `0.0.0.0:8000`). `WEBSITES_PORT=8000` is still to be set in the Azure phase. |
| R7 | Admin account creation | **Documented:** `docker compose run --rm web flask create-admin` (interactive). |
| R8 | Required environment variables | **Documented** in `.env.example` and `DOCKER_COMPOSE_GUIDE.md`. |
| S4 | No `.dockerignore` | **Resolved.** The build context is limited to `app/`, `migrations/`, `config.py`, `wsgi.py` and `requirements.txt`. |

## B.3 Additional safeguards added (not in the initial audit)

- **`APP_ENV=production` requires `DATABASE_URL`.** The image sets
  `APP_ENV=production`, so a container without `DATABASE_URL` stops at
  startup (exit code 3) instead of silently running on a throwaway SQLite
  file. Local development (`APP_ENV` unset) keeps the SQLite default, and
  unknown `APP_ENV` values are rejected.
- **Invalid `APP_TIMEZONE`** values are rejected at startup.
- **Gunicorn `--no-control-socket`.** Gunicorn 27's local admin socket is
  turned off. It is not needed, and it would otherwise require a writable `/app`.

# Part C — Completed Dockerfile and Docker Compose work

## C.1 Dockerfile (Phase 1B)

- **Base image:** `python:3.12-slim-trixie`.
- **No extra OS packages:** every dependency is a binary wheel, so the
  image has no compiler, curl or git.
- **Layer order:** dependency layer first, then only the app code
  (`config.py`, `wsgi.py`, `app/`, `migrations/`).
- **Runs as non-root:** `USER clientflow`.
- **Port and health check:** `EXPOSE 8000`, plus a `HEALTHCHECK` that
  calls `/health` with Python's `urllib`.
- **Startup command:** `gunicorn --bind 0.0.0.0:8000 --workers 2 --timeout 60 --worker-tmp-dir /dev/shm --no-control-socket --access-logfile - --error-logfile - wsgi:app`.
- **No secrets** in the image, and **no automatic migrations**.

## C.2 Docker Compose (Phase 2): `compose.yaml`

- **`web`:**
  - Built from the `Dockerfile` (image `clientflow-crm:local`), on port `8000:8000`.
  - `APP_ENV=production`, plus `SECRET_KEY` (required) from `.env`.
  - `DATABASE_URL` is built as `postgresql://${POSTGRES_USER}:${POSTGRES_PASSWORD}@db:5432/${POSTGRES_DB}`,
    so the host is always `db` and the credentials always match.
  - `SESSION_COOKIE_SECURE=false` (local HTTP).
  - Waits for `db` to be healthy.
  - `restart: unless-stopped`.
- **`db`:**
  - `postgres:17-bookworm`, with `POSTGRES_PASSWORD` required.
  - Named volume `pgdata` (`clientflow-crm_pgdata`).
  - `pg_isready` health check and `restart: unless-stopped`.
  - **No host port.**
- **Migrations:** always a separate step,
  `docker compose run --rm web flask db upgrade`.
- **Guide:** `DOCKER_COMPOSE_GUIDE.md` covers setup, commands and troubleshooting.

## C.3 Deviations from the initial plan (section 9)

| Initial plan | Implemented | Reason |
|---|---|---|
| `postgres:16` | `postgres:17-bookworm` | Current stable major version; explicitly pinned |
| `docker-compose.yml` | `compose.yaml` | Canonical file name in the Compose specification |
| `/health` possibly in `main.py` | Separate `health` blueprint | Keeps it out of the CRM routes |
| SQLite `docker run` with `SECRET_KEY` only | Requires an explicit `DATABASE_URL` | `APP_ENV=production` safeguard (B.3) |
| Optional `TZ` | `tzdata` dependency + `APP_TIMEZONE` + `TZ` | User decision: Asia/Karachi local date |
| Optional `requirements-dev.txt` | Not done | Single requirements file kept (Part E) |

# Part D — Final verification results

| Area | Result |
|---|---|
| Automated tests | `pytest`: **171 passed**, 0 failed (114 original + config, health and timezone tests) |
| Migrations | Unchanged; head `5063a7d87517`. `flask db check` reports **no drift** on a disposable SQLite database **and on PostgreSQL 17** |
| Image build | Succeeds; ~279 MB. Runs as uid 999. No `.env`, `.db`, `.venv`, tests or `.git` in the image. No credentials in its environment or layer history |
| Container safeguards | No `SECRET_KEY` → exits with code 3 and a clear error. No `DATABASE_URL` → exits with code 3. Neither prints secrets |
| Compose startup | `db` healthy, then migrations via a one-off `web` container, then `web` healthy. `/health` returned 200; `/login` and static assets returned 200 |
| PostgreSQL connectivity | Driver `psycopg`, server 17.12, host `db`. `127.0.0.1:5432` is unreachable from the web container and from the host |
| End-to-end | Real login form (CSRF on) and contact creation; the record was visible in the app and in PostgreSQL |
| Persistence | Records survived `restart`, `down` + `up` (volume kept) and removal of the `web` container |
| Outage | Stopping `db` made `/health` return **503**; it recovered to 200 without restarting `web` |
| Secrets | 0 occurrences of `SECRET_KEY`, the DB password or the admin password in logs. 0 credentials in tracked files or `compose.yaml`. `.env` is gitignored and excluded from the build context. The local PostgreSQL password is 48 hex characters (~192 bits) |
| Real data | `instance/clientflow.db` was never modified. All tests used disposable databases and volumes, which were removed afterwards |

# Part E — Remaining open items

**Known limitations (documented):**

- **E.1** `/health` on PostgreSQL checks connectivity only. HTTP 200 does
  **not** prove the migrations have run. The documented order (start db
  → wait for health → `flask db upgrade` → start web → `/health`)
  and `flask db current` showing `(head)` cover this.
- **E.2** `POSTGRES_PASSWORD` must contain letters and digits only,
  because Compose inserts it into `DATABASE_URL` without URL encoding.

**Low-priority improvements:**

- `pytest` is still in the production image (D4).
- Indirect dependencies are unpinned (D3).
- No `ProxyFix` (C14).
- FK/UNIQUE constraints are unnamed (M6).

**Later milestones (not started):**

- Docker Hub publishing with commit-SHA tags.
- GitHub Actions and Jenkins pipelines.
- Azure App Service, configured with:
  - `WEBSITES_PORT=8000`
  - `SESSION_COOKIE_SECURE=true`
  - `DATABASE_URL` with `sslmode=require`
- Rollback demonstration.
