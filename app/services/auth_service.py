"""One private owner, opaque SQLite sessions, and stdlib password hashing."""
import asyncio
from contextlib import closing
import hashlib
import hmac
import ipaddress
import secrets
import sqlite3
import time
from urllib.parse import urlsplit
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from app.config.settings import settings

OWNER_ID = 12345
COOKIE = 'mentor_session'
SESSION_SECONDS = 30 * 86400
router = APIRouter(prefix='/api/auth', tags=['Private login'])


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    derived = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=32768, r=8, p=3, maxmem=64 * 1024 * 1024)
    return f'scrypt${salt}${derived.hex()}'


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, salt, expected = encoded.split('$')
        if algorithm != 'scrypt' or len(salt) != 32 or len(expected) != 128:
            return False
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=32768, r=8, p=3, maxmem=64 * 1024 * 1024)
        return hmac.compare_digest(actual.hex(), expected)
    except (ValueError, TypeError):
        return False


def session_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def db_path(request):
    if hasattr(request.app.state, 'auth_db_path'):
        return request.app.state.auth_db_path
    from app.main import memory_manager
    return memory_manager.db_path


def auth_connection(path):
    conn = sqlite3.connect(path, timeout=10)
    conn.execute('CREATE TABLE IF NOT EXISTS owner_sessions (token_hash TEXT PRIMARY KEY, expires_at REAL NOT NULL, credential_hash TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS login_failures (client_hash TEXT NOT NULL, attempted_at REAL NOT NULL)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_login_failures ON login_failures(client_hash, attempted_at)')
    conn.commit()
    return conn


def check_session(path, token):
    if not token or len(token) > 256:
        return False
    with closing(auth_connection(path)) as conn:
        return conn.execute('SELECT 1 FROM owner_sessions WHERE token_hash=? AND expires_at>? AND credential_hash=?',
                            (session_digest(token), time.time(), session_digest(settings.OWNER_PASSWORD_HASH))).fetchone() is not None


def require_same_origin(request):
    # A custom header forces cross-origin browser requests through CORS preflight.
    if request.headers.get('X-Mentor-Request') != '1':
        raise HTTPException(403, 'Refresh the app before trying this action.')
    origin = request.headers.get('origin')
    allowed = {str(request.base_url).rstrip('/'), settings.PUBLIC_ORIGIN.rstrip('/')}
    if origin and origin.rstrip('/') not in allowed:
        raise HTTPException(403, 'Cross-site requests are not allowed.')


def require_known_host(request):
    """Without a password, refuse unknown host names so a website cannot reach the app by DNS rebinding."""
    host = (request.url.hostname or '').lower()
    allowed = {'localhost', '127.0.0.1', '::1', 'backend'}
    if settings.PUBLIC_ORIGIN:
        allowed.add((urlsplit(settings.PUBLIC_ORIGIN).hostname or '').lower())
    if host not in allowed and not host.endswith('.ts.net') and not _is_private_ip(host):
        raise HTTPException(403, 'Open the app from this laptop, its home Wi-Fi address, or your private Tailscale address.')


def _is_private_ip(host):
    # A literal private address (home Wi-Fi like 192.168.x.x) is safe to allow: a rebinding
    # attack arrives with the attacker's host name, never a bare IP.
    try:
        return ipaddress.ip_address(host.strip('[]')).is_private
    except ValueError:
        return False


async def require_owner(request: Request):
    if request.url.path in ('/', '/health', '/api/auth/login', '/api/auth/session'):
        return
    if not settings.LOGIN_REQUIRED:
        require_known_host(request)
    elif not await asyncio.to_thread(check_session, db_path(request), request.cookies.get(COOKIE)):
        raise HTTPException(401, 'Please sign in to your private mentor.')
    request.state.user_id = OWNER_ID
    if request.method not in ('GET', 'HEAD', 'OPTIONS'):
        require_same_origin(request)
    sources = [dict(request.query_params), request.path_params]
    if request.headers.get('content-type', '').startswith('application/json'):
        body = await request.json()
        if isinstance(body, dict):
            sources.append(body)
    for values in sources:
        if 'user_id' in values and str(values['user_id']) != str(OWNER_ID):
            raise HTTPException(403, 'This app is private to its owner.')
        await asyncio.to_thread(check_ownership, db_path(request), values)


def check_ownership(path, values):
    resources = {'session_hash': ('chat_sessions', 'session_hash'), 'memory_id': ('user_memories', 'id'),
                 'goal_id': ('user_goals', 'id'), 'routine_id': ('user_routines', 'id'),
                 'task_id': ('scheduled_tasks', 'id'), 'directive_id': ('mentor_directives', 'id'),
                 'commitment_id': ('commitments', 'id'), 'instance_id': ('commitment_instances', 'id'),
                 'nudge_id': ('checkin_nudges', 'id')}
    with closing(sqlite3.connect(path)) as conn:
        for key, (table, column) in resources.items():
            if values.get(key) is None or (key == 'session_hash' and values[key] == 'temporary'):
                continue
            owner = conn.execute(f'SELECT user_id FROM {table} WHERE {column}=?', (values[key],)).fetchone()
            if owner and owner[0] != OWNER_ID:
                raise HTTPException(404, 'Item not found.')
        if values.get('message_id') is not None:
            owner = conn.execute('SELECT cs.user_id FROM chat_messages cm JOIN chat_sessions cs ON cs.session_hash=cm.session_hash WHERE cm.id=?', (values['message_id'],)).fetchone()
            if owner and owner[0] != OWNER_ID:
                raise HTTPException(404, 'Message not found.')


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


def login(path, password, client, old_token):
    if not settings.OWNER_PASSWORD_HASH:
        raise HTTPException(503, 'Private login is not configured. Run the local login setup.')
    now = time.time()
    client_hash = session_digest(client)
    # ponytail: serialize this single owner's login attempts; per-account locks if multi-user ever exists.
    with closing(auth_connection(path)) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('DELETE FROM login_failures WHERE attempted_at<?', (now - 900,))
        if conn.execute('SELECT COUNT(*) FROM login_failures WHERE client_hash=?', (client_hash,)).fetchone()[0] >= 5:
            raise HTTPException(429, 'Too many attempts. Try again in 15 minutes.')
        if not verify_password(password, settings.OWNER_PASSWORD_HASH):
            conn.execute('INSERT INTO login_failures VALUES (?,?)', (client_hash, now))
            conn.commit()
            raise HTTPException(401, 'Incorrect password.')
        conn.execute('DELETE FROM login_failures WHERE client_hash=?', (client_hash,))
        conn.execute('DELETE FROM owner_sessions WHERE expires_at<=?', (now,))
        if old_token:
            conn.execute('DELETE FROM owner_sessions WHERE token_hash=?', (session_digest(old_token),))
        token = secrets.token_urlsafe(32)
        conn.execute('INSERT INTO owner_sessions VALUES (?,?,?)', (session_digest(token), now + SESSION_SECONDS, session_digest(settings.OWNER_PASSWORD_HASH)))
        return token


@router.post('/login')
async def login_route(body: LoginRequest, request: Request, response: Response):
    require_same_origin(request)
    token = await asyncio.to_thread(login, db_path(request), body.password,
                                   request.client.host if request.client else 'local', request.cookies.get(COOKIE))
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                        secure=settings.SESSION_COOKIE_SECURE, samesite='strict', path='/')
    response.headers['Cache-Control'] = 'no-store'
    return {'authenticated': True, 'user_id': OWNER_ID}


@router.get('/session')
async def session_route(request: Request, response: Response):
    response.headers['Cache-Control'] = 'no-store'
    if not settings.LOGIN_REQUIRED:
        require_known_host(request)
        return {'authenticated': True, 'user_id': OWNER_ID, 'login_required': False}
    valid = await asyncio.to_thread(check_session, db_path(request), request.cookies.get(COOKIE))
    return {'authenticated': valid, 'user_id': OWNER_ID if valid else None, 'login_required': True}


@router.post('/logout')
async def logout_route(request: Request, response: Response):
    with closing(auth_connection(db_path(request))) as conn, conn:
        conn.execute('DELETE FROM owner_sessions WHERE token_hash=?', (session_digest(request.cookies.get(COOKIE, '')),))
    response.delete_cookie(COOKIE, path='/', httponly=True, samesite='strict', secure=settings.SESSION_COOKIE_SECURE)
    return {'authenticated': False}
