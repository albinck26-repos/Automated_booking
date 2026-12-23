FROM python:3.12-slim AS backend

WORKDIR /app

# Build frontend static bundle
FROM node:20-alpine AS frontend-build
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NHSP_DATABASE_PATH=/data/nhsp_assistant.db \
    NHSP_PLAYWRIGHT_PROFILE_DIR=/data/browser_profile \
    NHSP_SESSION_STATE_PATH=/data/storage_state.json

WORKDIR /app
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt \
    && playwright install --with-deps chromium

COPY backend/ ./backend/
COPY --from=frontend-build /frontend/dist ./frontend/dist

VOLUME ["/data"]
EXPOSE 8000

WORKDIR /app/backend
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
