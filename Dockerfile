# syntax=docker/dockerfile:1
# Image unique pour l'API (web) et le worker. Cible : linux/amd64 (Synology DS224+).

# --- Étape 1 : compilation du front Vue -------------------------------------------------------
FROM node:22-alpine AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- Étape 2 : environnement Python -----------------------------------------------------------
FROM python:3.12-slim-trixie AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH" \
    STATIC_DIR=/app/static \
    BACKUP_DIR=/data/backups

# pg_dump (sauvegardes) ; la version 17 de Debian trixie sait sauvegarder un serveur 16.
# WITH_PG_CLIENT=0 permet de construire sans accès aux dépôts Debian (sauvegardes désactivées).
ARG WITH_PG_CLIENT=1
RUN if [ "$WITH_PG_CLIENT" = "1" ]; then \
        apt-get update \
        && apt-get install -y --no-install-recommends postgresql-client \
        && rm -rf /var/lib/apt/lists/*; \
    fi

RUN pip install --no-cache-dir "uv>=0.8,<0.9"

WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --python /usr/local/bin/python3.12

COPY backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY backend/src ./src
RUN uv sync --frozen --no-dev --python /usr/local/bin/python3.12

COPY --from=frontend /build/dist ./static
COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh

RUN useradd --uid 1000 --create-home --shell /usr/sbin/nologin immo \
    && mkdir -p /data/backups \
    && chown -R immo:immo /data \
    && chmod +x /usr/local/bin/entrypoint.sh

USER immo
EXPOSE 8000
ENTRYPOINT ["entrypoint.sh"]
CMD ["web"]
