# Architecture

The active application consists of the static Vite frontend, the Node/Fastify API in `backend/node`, PostgreSQL/Prisma in `database/prisma`, Redis-backed realtime services, and configurable storage. The Python FastAPI implementation remains under `backend` as a separately maintained service.
