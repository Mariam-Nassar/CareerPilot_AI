FROM node:24-bookworm-slim AS frontend-build
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM node:24-bookworm-slim AS mcp-runtime
RUN npm install --global @modelcontextprotocol/server-filesystem@2.4.3

FROM python:3.13-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATHFINDERS_PUBLIC_MODE=1 \
    PATHFINDERS_ACCOUNT_AUTH=1 \
    PATHFINDERS_DEPLOYMENT_SECURITY_APPROVED=0 \
    PATHFINDERS_SESSION_COOKIE_SECURE=1 \
    PATHFINDERS_PERSISTENT_DATA_ROOT=/var/data \
    HOME=/var/data/home \
    HF_HOME=/var/data/cache/huggingface \
    CAREERPILOT_DB_PATH=/var/data/pathfinders.sqlite3 \
    CAREERPILOT_VECTOR_DB_PATH=/var/data/pathfinders-vectors.sqlite3 \
    PATHFINDERS_FILESYSTEM_MCP_JS=/usr/local/lib/node_modules/@modelcontextprotocol/server-filesystem/dist/index.js \
    PORT=8000
WORKDIR /app
RUN apt-get update \
    && apt-get install --no-install-recommends -y ca-certificates libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home --home-dir /home/pathfinders pathfinders \
    && mkdir -p /var/data/home /var/data/cache/huggingface \
    && chown -R pathfinders:pathfinders /var/data
COPY requirements-prod.txt ./
RUN pip install --no-cache-dir -r requirements-prod.txt
COPY --from=mcp-runtime /usr/local/ /usr/local/
COPY --chown=pathfinders:pathfinders . ./
COPY --from=frontend-build --chown=pathfinders:pathfinders /build/frontend/dist ./frontend/dist
USER pathfinders
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=300s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" || exit 1
CMD ["sh", "-c", "exec python -m uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
