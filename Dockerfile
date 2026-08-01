# ============================================================
# Chat Platform Backend — Dockerfile for Railway
# Python / FastAPI / Uvicorn
# ============================================================
FROM python:3.12-slim

WORKDIR /app

# Install system dependencies required by asyncpg/psycopg2
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better layer caching
COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app ./app
COPY run.py ./run.py

# Create storage directories
RUN mkdir -p /app/app/storage/fastapi-uploads /app/backups/sanity

# Railway sets PORT env var automatically
ENV PORT=3000
ENV HOST=0.0.0.0
ENV NODE_ENV=production
EXPOSE 3000

# Healthcheck — uses the /health endpoint
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -f http://127.0.0.1:${PORT}/health || exit 1

# Run the FastAPI app with uvicorn
CMD ["python", "run.py"]