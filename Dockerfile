# syntax=docker/dockerfile:1.7
# ---------------------------------------------------------------- frontend
FROM node:22.11.0-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---------------------------------------------------------------- runtime
FROM python:3.12.7-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MEDSHIELD_DATA_DIR=/data \
    HOME=/tmp
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin libglib2.0-0 libgomp1 curl \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --system --uid 10001 --home /app medshield
WORKDIR /app
COPY backend/pyproject.toml backend/README.md ./backend/

COPY backend/medshield ./backend/medshield
COPY backend/migrations ./backend/migrations
COPY backend/alembic ./backend/alembic
COPY backend/alembic.ini ./backend/alembic.ini
RUN --mount=type=cache,target=/root/.cache/pip env -u PIP_NO_CACHE_DIR PIP_DEFAULT_TIMEOUT=120 pip install -e "./backend[ner,postgres]"
ARG INSTALL_SPACY_MODEL=1
RUN if [ "$INSTALL_SPACY_MODEL" = "1" ]; then python -m spacy download en_core_web_sm; fi
COPY backend/benchmark/results ./backend/benchmark/results
COPY samples ./samples
COPY --from=web /web/dist ./frontend/dist
RUN mkdir -p /data && chown medshield /data
USER medshield
WORKDIR /app/backend
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD curl -fsS http://localhost:8000/api/health || exit 1
CMD ["uvicorn", "medshield.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
