# ClientFlow CRM -- production image.
#
# Runs the Flask app (wsgi:app) under Gunicorn as a non-root user.
# No secrets or database credentials are baked in: SECRET_KEY and
# DATABASE_URL must be supplied at runtime (docker run -e / Azure App
# Settings). Database migrations are NOT run on startup; they are a
# separate, controlled step:  docker run ... <image> flask db upgrade

# Official Python 3.12 slim image on a pinned Debian release.
FROM python:3.12-slim-trixie

# PYTHONDONTWRITEBYTECODE: no .pyc writes into root-owned source dirs.
# PYTHONUNBUFFERED:        logs reach `docker logs` / Azure immediately.
# PIP_*:                   smaller layer, no pip self-update check.
# APP_TIMEZONE:            the app's "today" (resolved via the tzdata
#                          Python package from requirements.txt).
# TZ:                      same zone for OS-level time (e.g. log stamps).
# FLASK_APP:               lets `flask db upgrade` / `flask create-admin`
#                          find the app inside the container.
# APP_ENV:                 production -- the app refuses to start unless
#                          DATABASE_URL is set, so the container never
#                          silently falls back to a throwaway SQLite file.
ENV PYTHONDONTWRITEBYTECODE=1 \
    APP_ENV=production \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_TIMEZONE=Asia/Karachi \
    TZ=Asia/Karachi \
    FLASK_APP=wsgi

WORKDIR /app

# J9 F2: intentional image build failure (temporary branch j9/f2-build-failure only; never merge).
RUN echo "J9 F2: intentional image build failure" && exit 1

# Unprivileged system account that will run the application.
RUN groupadd --system clientflow \
 && useradd --system --gid clientflow --home-dir /app --no-create-home \
            --shell /usr/sbin/nologin clientflow

# Dependencies first, so this layer is cached until requirements.txt
# changes. All packages ship as binary wheels (psycopg[binary] bundles
# libpq), so no compiler or extra OS packages are required.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Application code only -- tests, docs, local data and secrets are never
# copied (see also .dockerignore). Files stay root-owned and read-only
# for the runtime user, so the running app cannot modify its own code.
COPY config.py wsgi.py ./
COPY app/ ./app/
COPY migrations/ ./migrations/

# instance/ is the only writable path: Flask's instance folder and the
# default location for a (volume-mounted) SQLite database.
RUN mkdir -p /app/instance \
 && chown clientflow:clientflow /app/instance \
 && chmod 0750 /app/instance

USER clientflow

EXPOSE 8000

# Docker-level health probe against the app's /health endpoint (200 only
# when the database is reachable and initialised). Uses the Python
# standard library, so no curl/wget is installed.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"]

# Gunicorn: 2 sync workers suit a small CRM on a basic plan; override at
# runtime with GUNICORN_CMD_ARGS (e.g. "--workers 3") without rebuilding.
# --worker-tmp-dir /dev/shm avoids worker heartbeat stalls on slow disks.
# --no-control-socket turns off Gunicorn's local admin socket, which the
# app does not use (and which would need a writable /app).
CMD ["gunicorn", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "2", \
     "--timeout", "60", \
     "--worker-tmp-dir", "/dev/shm", \
     "--no-control-socket", \
     "--access-logfile", "-", \
     "--error-logfile", "-", \
     "wsgi:app"]
