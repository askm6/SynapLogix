# SynapLogix API (FastAPI) with Microsoft's ODBC Driver 18 for SQL Server.
#
# Built from the repository root, as docker-compose.yml does:
#   docker compose up -d --build api
# or by hand:
#   docker build -f backend/Dockerfile -t synaplogix-api .
#
# On start it applies the Alembic migrations and runs one uvicorn process on port 8000 (backend/scripts/
# start_api.py). One process on purpose: the optimization runs are queued in it (app/optim/runs.py).
FROM python:3.14-slim-bookworm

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
