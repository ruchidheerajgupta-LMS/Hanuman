import os
from flask import request
from flask_limiter import Limiter


def _client_ip():
    xff = request.headers.get('X-Forwarded-For', '')
    if xff:
        return xff.split(',')[0].strip()
    return request.headers.get('X-Real-IP') or request.remote_addr or '127.0.0.1'


limiter = Limiter(
    key_func=_client_ip,
    storage_uri=os.getenv('RATE_LIMIT_STORAGE_URI', 'memory://'),
    default_limits=[],
)
