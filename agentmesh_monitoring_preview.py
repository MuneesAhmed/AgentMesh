"""Read-only monitoring preview. The caller owns local transport and key custody."""

from datetime import datetime
import hmac
import sqlite3

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agentmesh_monitoring_dashboard import render


SERVICES = ('FCC', 'Headroom', 'Ollama', 'Ingress')
PROVIDERS = ('Gemini', 'NVIDIA NIM', 'OpenRouter Free')
DIMENSIONS = ('rpm', 'tpm', 'daily')


def nonnegative(value):
    if type(value) is not int or value < 0:
        raise ValueError('Expected a nonnegative integer')
    return value


def public_snapshot(raw):
    services = {}
    for name in SERVICES:
        row = raw['services'][name]
        port = nonnegative(row['port'])
        if not 0 < port <= 65535:
            raise ValueError('Invalid service port')
        services[name] = {'port': port, 'ready': row['ready'] is True}
    quota = {}
    for name in PROVIDERS:
        quota[name] = {}
        for dimension in DIMENSIONS:
            row = raw['quota'][name][dimension]
            reserved = nonnegative(row['reserved'])
            limit = None if row['limit'] is None else nonnegative(row['limit'])
            quota[name][dimension] = {'reserved': reserved, 'limit': limit,
                                      'remaining': None if limit is None else max(0, limit - reserved)}
    return {'services': services, 'quota': quota,
            'status_checked_at': datetime.fromisoformat(raw['status_checked_at']).isoformat(),
            'quota_checked_at': datetime.fromisoformat(raw['quota_checked_at']).isoformat(),
            'owner_archive_verified': raw['owner_archive_verified'] is True,
            'off_device_verified': raw['off_device_verified'] is True,
            'startup_fixtures': nonnegative(raw.get('startup_fixtures', 0))}


def create_app(load_snapshot, access_key):
    if not isinstance(access_key, str) or len(access_key) < 32 or not access_key.isascii():
        raise ValueError('Monitoring requires a separate high-entropy access key')
    expected = b'Bearer ' + access_key.encode('ascii')
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

    @app.middleware('http')
    async def require_access(request: Request, call_next):
        headers = request.headers.getlist('authorization')
        if len(headers) != 1 or not hmac.compare_digest(headers[0].encode('latin-1'), expected):
            response = JSONResponse({'detail': 'Authentication required'}, status_code=401,
                                    headers={'WWW-Authenticate': 'Bearer'})
        else:
            response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1', 'localhost'])

    def snapshot_response(html):
        try:
            snapshot = public_snapshot(load_snapshot())
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
            return JSONResponse({'detail': 'Monitoring data unavailable'}, status_code=503)
        return HTMLResponse(render(snapshot)) if html else JSONResponse(snapshot)

    @app.get('/')
    def dashboard():
        return snapshot_response(html=True)

    @app.get('/status')
    def status():
        return snapshot_response(html=False)

    return app
