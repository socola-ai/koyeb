from fastapi import Request
from fastapi.responses import JSONResponse
from app.errors import AppError
from app.logger import logger

async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(status_code=exc.status_code, content={"success": False, "error": {"code": exc.code.value, "message": exc.message, "details": exc.details}})

async def generic_exception_handler(request: Request, exc):
    logger.error(f"Unhandled: {exc}")
    return JSONResponse(status_code=500, content={"success": False, "error": {"code": "INTERNAL_ERROR", "message": "Internal server error"}})
