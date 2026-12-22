FROM node:22-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build
FROM python:3.12-slim
WORKDIR /srv
RUN apt-get update && apt-get install -y --no-install-recommends fonts-noto-cjk libgomp1 && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHON_DOTENV_DISABLED=1 OP21_CONTAINER=1 OFFICE_DATA=/state/data
COPY backend/requirements.txt ./backend/
RUN pip install --no-cache-dir -r backend/requirements.txt && useradd -m pilot && mkdir /state && chown pilot /state
COPY backend/ ./backend/
COPY --from=ui /ui/dist ./frontend/dist
COPY --from=ui /ui/legacy ./frontend/legacy
USER pilot
EXPOSE 8721
CMD ["python","backend/server.py"]
