import base64
import json
import time
import random
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder


def send_success(data, status_code=200, message=None, meta=None):
    """Send a success response."""
    response = {'success': True, 'data': data}
    if message:
        response['message'] = message
    if meta:
        response['meta'] = meta
    return JSONResponse(content=jsonable_encoder(response), status_code=status_code)


def send_created(data, message=None):
    """Send a created response (201)."""
    return send_success(data, 201, message)


def send_no_content():
    """Send a no content response (204)."""
    return JSONResponse(content=None, status_code=204)


def send_paginated(data, meta, status_code=200):
    """Send a paginated response."""
    response = {'success': True, 'data': data, 'meta': meta}
    return JSONResponse(content=jsonable_encoder(response), status_code=status_code)


def generate_request_id():
    """Generate a request ID."""
    return f'{int(time.time() * 1000)}-{"".join(random.choices("0123456789abcdefghijklmnopqrstuvwxyz", k=9))}'


def get_client_ip(request):
    """Get client IP address from request."""
    forwarded = request.headers.get('x-forwarded-for')
    if forwarded:
        return forwarded.split(',')[0].strip()
    real_ip = request.headers.get('x-real-ip')
    if real_ip:
        return real_ip
    return request.client.host if request.client else 'unknown'


def encode_cursor(data):
    """Encode a cursor string (base64 encoded JSON)."""
    return base64.b64encode(json.dumps(data).encode()).decode()


def decode_cursor(cursor):
    """Decode a cursor string."""
    try:
        decoded = base64.b64decode(cursor.encode()).decode('utf-8')
        return json.loads(decoded)
    except Exception:
        return None