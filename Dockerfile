FROM node:22-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV DJANGO_SETTINGS_MODULE=bhoomi_api.public_settings PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY backend/requirements-public.txt .
RUN pip install --no-cache-dir -r requirements-public.txt
COPY backend/ ./
COPY --from=ui /ui/dist /app/frontend/dist
RUN DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(64))')" DATABASE_URL=postgresql://localhost/build_only python manage.py collectstatic --noinput
USER 10001
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-8000} --workers 1 --threads 3 --timeout 90 --access-logfile - bhoomi_api.wsgi:application"]
