# Docker Compose Guide — ClientFlow CRM + PostgreSQL

Runs ClientFlow CRM and PostgreSQL as two connected containers on your
machine. Local `flask run` development is unaffected and keeps using
SQLite.

## 1. Architecture

```
 Browser ──► localhost:8000 ──► [ web ]  Gunicorn + Flask (image clientflow-crm:local)
                                   │      user: clientflow (non-root), APP_ENV=production
                                   │      DATABASE_URL=postgresql://…@db:5432/…
                                   ▼  Compose network "clientflow-crm_default"
                                [ db ]   postgres:17-bookworm (no host port)
                                   │
                                   ▼
                     named volume "clientflow-crm_pgdata"  (/var/lib/postgresql/data)
```

| Service | Purpose | Host port | Health check |
|---|---|---|---|
| `web` | The CRM (built from `Dockerfile`) | `8000` | Dockerfile `HEALTHCHECK` → `/health` |
| `db` | PostgreSQL 17 | none (internal only) | `pg_isready` |

- `web` starts only after `db` reports healthy (`depends_on: condition: service_healthy`).
- `web` reaches PostgreSQL by the service name **`db`**. Inside the web
  container, `localhost` is the web container itself, so it can never
  be used for the database.
- Both services use `restart: unless-stopped`.
- Migrations are **never** run automatically (see section 5).

## 2. Prerequisites

- Docker Desktop running (Compose v2 is included: `docker compose version`).
- Port 8000 free on your machine.

## 3. Environment setup (`.env`)

Compose reads the project's `.env` file. It is gitignored: never commit it.
Copy the relevant lines from `.env.example` and fill in values:

| Variable | Required | Used for |
|---|---|---|
| `SECRET_KEY` | **Yes** | Flask signing key (≥ 16 chars) |
| `POSTGRES_PASSWORD` | **Yes** | db password; also put into the web container's `DATABASE_URL` |
| `POSTGRES_USER` | No (default `clientflow`) | db user and `DATABASE_URL` user |
| `POSTGRES_DB` | No (default `clientflow`) | db name and `DATABASE_URL` database |
| `DATABASE_URL` | **Leave blank** | Compose builds it from the `POSTGRES_*` values |

Generate values:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"   # SECRET_KEY
python -c "import secrets; print(secrets.token_hex(24))"   # POSTGRES_PASSWORD
```

**`POSTGRES_PASSWORD` must contain letters and digits only (`A–Z`, `a–z`, `0–9`).**
`compose.yaml` inserts it into `DATABASE_URL` exactly as written, with
no URL encoding. Characters with a meaning inside a URL, such as `@`,
`:`, `/`, `#`, `?`, `%` or a space, would split the URL in the wrong
place and the web container could not connect. Those characters are
not supported unless the password is URL-encoded, which the current
setup does not do. The `token_hex` command above produces a suitable
password (48 hex characters, about 192 bits of randomness). Your
existing `.env` already contains a password generated this way, so
keep it.

If a required value is missing, Compose stops with a message such as
`POSTGRES_PASSWORD must be set in .env`.

Why `DATABASE_URL` stays blank: python-dotenv loads `.env` for local
`flask run` too. A PostgreSQL URL there, pointing at host `db`, would
break local SQLite development.

## 4. Start the system (first time)

Follow this order. Step 3 (migrations) must come before the app is used.

Build the web image:

```powershell
docker compose build
```

**Step 1. Start PostgreSQL:**

```powershell
docker compose up -d db
```

**Step 2. Wait for its health check.** Repeat until `db` shows `(healthy)`:

```powershell
docker compose ps
```

**Step 3. Run the migrations** (see section 5):

```powershell
docker compose run --rm web flask db upgrade
```

**Step 4. Start the web service** (or confirm it is running and `(healthy)` with `docker compose ps`):

```powershell
docker compose up -d web
```

**Step 5. Check `/health`:**

```powershell
curl.exe http://localhost:8000/health
```

The expected result is `{"database":"ok","status":"ok"}`. Then open
http://localhost:8000 in a browser.

> **What `/health` does and does not prove.** `/health` checks that the
> app is running and can reach the database (`SELECT 1`). With
> PostgreSQL it does **not** check that the migrations have been applied.
> HTTP 200 therefore does **not** guarantee that the CRM tables exist.
> If you skip step 3, `/health` (and Docker's `(healthy)` status) still
> report OK, but login fails with `relation "users" does not exist`. To
> confirm the schema is ready, check that
> `docker compose run --rm web flask db current` shows `(head)`.
> (The extra table check only applies when the app runs on a SQLite file.)

Create the login account once. It asks for the email and password interactively:

```powershell
docker compose run --rm web flask create-admin
```

## 5. Migrations (explicit step)

Run migrations in a one-off container that uses the same image and
environment as `web`. `docker compose run` starts `db` first if needed
and waits for it to become healthy.

```powershell
docker compose run --rm web flask db upgrade
```

```powershell
docker compose run --rm web flask db current
```

`flask db current` should print the latest revision followed by `(head)`.

Run `flask db upgrade` again after pulling code that adds a migration,
**before** restarting `web`. Restarting the app never migrates by itself.

## 6. Stop, restart and update

| Action | Command | Data |
|---|---|---|
| Stop containers (keep them) | `docker compose stop` | kept |
| Start them again | `docker compose start` | kept |
| Restart | `docker compose restart` | kept |
| Remove containers + network | `docker compose down` | **kept** (volume stays) |
| Rebuild after code changes | `docker compose build web` then `docker compose up -d web` | kept |
| Logs | `docker compose logs -f web` | — |
| Database shell | `docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'` | — |
| **Delete all database data** | `docker compose down -v` | **deleted permanently** |

## 7. Persistent volume

PostgreSQL stores its files in the named volume `clientflow-crm_pgdata`.
The volume exists independently of the containers: `stop`, `restart`,
`down` and removing or rebuilding the `web` container do not touch
it. Only `docker compose down -v` (or `docker volume rm`) deletes it.

List or inspect it:

```powershell
docker volume ls
```

```powershell
docker volume inspect clientflow-crm_pgdata
```

## 8. Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| `required variable POSTGRES_PASSWORD is missing a value` | Set it in `.env` (section 3). |
| `DATABASE_URL is not set … APP_ENV=production` | The image was run without Compose. Use `docker compose …`, or pass `-e DATABASE_URL=…`. |
| `/health` returns **503** | The app cannot reach PostgreSQL: `db` is stopped, still starting or unhealthy, or the credentials are wrong. Check `docker compose ps` and `docker compose logs db`. (Missing migrations do **not** cause 503 on PostgreSQL; see the next rows.) |
| `/health` returns **200** but login or pages fail | Migrations have not been applied. `/health` does not check the schema on PostgreSQL (section 4). Run `docker compose run --rm web flask db upgrade`, and confirm with `flask db current` showing `(head)`. |
| `password authentication failed for user …` | `POSTGRES_*` was changed after the volume was first created. PostgreSQL keeps the original credentials. Restore the old values, or (deleting all data) `docker compose down -v` and start again. |
| `connection refused` to `localhost:5432` | Inside containers the host is `db`, never `localhost`. PostgreSQL has no host port by design. Use the database shell command from section 6. |
| `relation "users" does not exist` | Migrations not run (even though `/health` may say OK): `docker compose run --rm web flask db upgrade`. |
| `password authentication failed`, `invalid port`, or a URL/connection parse error on a new setup | `POSTGRES_PASSWORD` contains a special character such as `@`, `:`, `/` or `#`. Use letters and digits only (section 3). For a database already created with that password, change it, or (deleting all data) `docker compose down -v` and start again. |
| `port is already allocated` (8000) | Another program uses port 8000. Stop it, or change the left side of `"8000:8000"` in `compose.yaml`. |
| Login works but the session is lost immediately | Locally `SESSION_COOKIE_SECURE` must be `false` (set in `compose.yaml`). Use `true` only behind HTTPS. |
