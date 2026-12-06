# SynapLogix API (FastAPI) with Microsoft's ODBC Driver 18 for SQL Server.
#
# Built from the repository root, as docker-compose.yml does:
#   docker compose up -d --build api
# or by hand:
#   docker build -f backend/Dockerfile -t synaplogix-api .
#
# On start it applies the Alembic migrations and runs one uvicorn process on port 8000 (backend/scripts/
# start_api.py). One process on purpose: the optimization runs are queued in it (app/optim/runs.py).
ARG SYNAPLOGIX_IMAGE=api
FROM python:3.14-slim-bookworm AS api

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

# ODBC Driver 18 for SQL Server, from Microsoft's repository for Debian 12. ACCEPT_EULA accepts its licence.
# libgssapi-krb5-2 is named explicitly: the driver loads it but does not depend on it, so removing curl
# afterwards would take it away and the driver would fail to load.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl \
 && curl -fsSL https://packages.microsoft.com/config/debian/12/packages-microsoft-prod.deb -o /tmp/microsoft.deb \
 && dpkg -i /tmp/microsoft.deb \
 && rm /tmp/microsoft.deb \
 && apt-get update \
 && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 unixodbc libgssapi-krb5-2 \
 && apt-get purge -y curl \
 && apt-get autoremove -y \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/backend

# Dependencies first, so editing the code does not reinstall them.
COPY backend/requirements.txt .
RUN pip install -r requirements.txt

# data/ holds the 47 provincial capitals used by the calculation core's tests and benchmark.
COPY data /srv/data
COPY backend /srv/backend

RUN useradd --create-home --uid 10001 synaplogix
USER synaplogix

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]

CMD ["python", "scripts/start_api.py"]

# Same build settings as frontend/Dockerfile for the standalone frontend.
FROM node:24-alpine AS render-frontend
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend .
ENV VITE_USE_MOCKS=false VITE_API_URL=/api
RUN npm run build

FROM api AS render
USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends nginx \
 && rm -rf /var/lib/apt/lists/*
COPY --from=render-frontend /app/dist /usr/share/nginx/html
COPY frontend/nginx.conf /etc/nginx/synaplogix-server.conf
USER synaplogix

# These services are external and must be configured at runtime.
ENV DB_HOST="" OSRM_HOST=""
EXPOSE 10000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.getenv('PORT', '10000') + '/api/live', timeout=4)"]
CMD ["bash", "scripts/start_render.sh"]

FROM ${SYNAPLOGIX_IMAGE} AS runtime
