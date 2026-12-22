FROM node:22-bookworm-slim AS frontend
WORKDIR /app/client
COPY client/package.json client/package-lock.json ./
RUN npm ci
COPY client/ ./
RUN node scripts/setup-model.mjs
ENV VITE_API_URL=/
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=10000 REQUIRE_DEMO_PASSWORD=1
COPY server/requirements.txt /app/server/requirements.txt
RUN python -m pip install --no-cache-dir -r /app/server/requirements.txt
COPY server/ /app/server/
COPY skills/ /app/skills/
COPY --from=frontend /app/client/dist/ /app/client/dist/
WORKDIR /app/server
RUN REQUIRE_DEMO_PASSWORD=0 python -c "from app.main import app; print('FASTAPI IMPORT SUCCESS:', app.title)"
EXPOSE 10000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "10000", "--workers", "1"]