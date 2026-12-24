# syntax=docker/dockerfile:1
# KM Attendance: one image = FastAPI API + the built React app on port 8000.

# ---- 1. build the frontend ----
FROM node:24-slim AS web
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- 2. runtime ----
FROM python:3.13-slim AS app
# the version shown in the sidebar: CI passes the git tag (v1.1.0) or master-<sha>
ARG APP_VERSION=dev
ENV APP_VERSION=${APP_VERSION} \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Bangkok \
    APP_DATA_DIR=/app/backend/data \
    APP_DATABASE_URL=sqlite:////app/backend/data/app.db

# libraqm0 + Thai fonts: server-rendered cards / PDFs draw Thai (tone marks) and Latin (KM-0001) correctly
RUN apt-get update \
 && apt-get install -y --no-install-recommends libraqm0 fonts-tlwg-garuda-ttf fonts-noto-core tzdata \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install -r requirements.txt

COPY backend/ ./
COPY --from=web /src/frontend/dist /app/frontend/dist
COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
COPY docker/backup.sh /usr/local/bin/km-backup

# non-root; uid 1000 so a bind-mounted ./data owned by the first Linux user just works
RUN useradd --uid 1000 --create-home km \
 && mkdir -p /app/backend/data \
 && chown -R km:km /app/backend/data \
 && chmod +x /usr/local/bin/entrypoint.sh /usr/local/bin/km-backup
USER km

VOLUME ["/app/backend/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"

ENTRYPOINT ["entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
