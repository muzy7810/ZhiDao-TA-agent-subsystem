FROM node:22-bookworm-slim AS frontend
WORKDIR /build/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/index.html web/vite.config.js ./
COPY web/src ./src
RUN npm run build

FROM python:3.11-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    DEMO_LOGIN_ENABLED=false \
    WEB_DIST_DIR=/app/dist \
    SOURCE_ARCHIVE_DIR=/data/archives \
    PORT=8000
RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY api/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY api/app ./app
COPY api/alembic ./alembic
COPY api/alembic.ini api/z3_app.py ./
COPY deploy/tencent-cloud/start.sh /app/start.sh
COPY --from=frontend /build/web/dist /app/dist
RUN groupadd --gid 10001 zhidao \
    && useradd --uid 10001 --gid zhidao --no-create-home zhidao \
    && mkdir -p /data/archives \
    && chown -R zhidao:zhidao /data \
    && chmod 755 /app/start.sh
USER zhidao
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/health',timeout=3)"
CMD ["/app/start.sh"]
