FROM node:22-alpine AS frontend
WORKDIR /build/frontend
COPY frontend/package*.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY frontend/ ./
COPY shared/ /build/shared/
RUN npm run build

FROM python:3.12-slim-bookworm AS runtime
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/backend
COPY backend/requirements.lock /app/backend/requirements.lock
RUN --mount=type=cache,target=/root/.cache/pip grep -Eiv '^(pytest|hypothesis|coverage|ruff|pygments|pluggy|iniconfig|sortedcontainers)' backend/requirements.lock >/tmp/requirements.txt && python -m pip install --no-compile --disable-pip-version-check -r /tmp/requirements.txt
COPY backend/ /app/backend/
COPY shared/ /app/shared/
COPY --from=frontend /build/frontend/dist /app/frontend/dist
RUN useradd --uid 10001 --no-create-home town && mkdir -p /app/.local && chown town /app/.local
USER town
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]
