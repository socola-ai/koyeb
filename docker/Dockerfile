# ============================================================
# Chat Platform Backend — Dockerfile for Koyeb
# Python / FastAPI / Uvicorn
# ============================================================
FROM python:3.12-slim

WORKDIR /app

# Install system dependencies required by asyncpg/psycopg2
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better layer caching
COPY koyeb/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY koyeb/app ./app
COPY koyeb/run.py ./run.py
COPY .env ./.env

# Create storage directories (must match paths in app/__init__.py, storage/manager.py, storage/providers.py)
RUN mkdir -p /app/app/storage/fastapi-uploads /app/backups/sanity

# Expose the port Koyeb expects
ENV PORT=3000
ENV HOST=0.0.0.0
EXPOSE 3000

# Healthcheck — uses the /health endpoint
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -f http://127.0.0.1:${PORT}/health || exit 1

# Run the FastAPI app with uvicorn
CMD ["python", "run.py"]