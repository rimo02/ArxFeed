FROM node:22-bookworm-slim AS web
WORKDIR /web
ENV NEXT_TELEMETRY_DISABLED=1 API_URL=http://127.0.0.1:8000
COPY apps/web/package*.json ./
RUN npm ci
COPY apps/web/ ./
RUN npm run build && npm prune --omit=dev && rm -rf .next/cache

FROM python:3.12-slim-bookworm
WORKDIR /api
COPY apps/api/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd -m paperflow
COPY --chown=paperflow apps/api/ ./
COPY --from=web /usr/local/bin/node /usr/local/bin/node
COPY --from=web --chown=paperflow /web /web
RUN chown paperflow /api && node --version
ENV NEXT_TELEMETRY_DISABLED=1 API_URL=http://127.0.0.1:8000 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 DAILY_AI_CALLS=0 GUEST_AI_DAILY=0
USER paperflow
CMD ["sh","-ec","alembic upgrade head && exec uvicorn main:app --host 0.0.0.0 --no-access-log"]
