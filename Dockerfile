# ============================================================
# Chat Platform — ALL-IN RAILWAY Dockerfile
# Builds frontend (Vite) + backend (FastAPI) in a single image
# Structure: frontend/ and backend/ folders at repo root
# ============================================================

# ---- Stage 1: Build frontend ----
FROM node:20-slim AS frontend-builder
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --progress=false
COPY frontend/ ./
RUN npm run build

# ---- Stage 2: Build backend ----
FROM python:3.12-slim AS backend
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend code
COPY backend/app ./app
COPY backend/run.py ./run.py

# Copy built frontend dist
COPY --from=frontend-builder /frontend/dist ./frontend/dist

# Create storage directories
RUN mkdir -p /app/app/storage/fastapi-uploads /app/backups/sanity

# Railway sets PORT automatically
ENV PORT=3000
ENV HOST=0.0.0.0
ENV NODE_ENV=production
EXPOSE 3000

# Healthcheck
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -f http://127.0.0.1:${PORT}/health || exit 1

CMD ["python", "run.py"]