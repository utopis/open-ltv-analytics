# Stage 1: Build React + Vite frontend
FROM node:22-slim AS web-builder
WORKDIR /build/web
COPY web/package.json web/package-lock.json* ./
RUN npm ci || npm install
COPY web/ ./
RUN npm run build

# Stage 2: Python 3.13 runtime with uv
FROM python:3.13-slim
WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

COPY pyproject.toml uv.lock* README.md LICENSE .env.example ./
COPY app ./app
COPY --from=web-builder /build/web/dist ./web/dist

RUN uv venv /app/.venv \
    && uv pip install --python /app/.venv/bin/python --no-cache .

ENV PATH="/app/.venv/bin:$PATH"
ENV PORT=8111
ENV HOST=0.0.0.0

RUN mkdir -p /app/data

EXPOSE 8111

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\", \"8111\")}/api/health', timeout=3)"

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8111}"]
