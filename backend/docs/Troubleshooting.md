# Troubleshooting

If migrations fail, verify `DATABASE_URL` is PostgreSQL and run Prisma commands from `backend/node`. If uploads fail, verify storage variables and the `storage/uploads` volume. If realtime fails, verify Redis and the Socket.IO URL.
