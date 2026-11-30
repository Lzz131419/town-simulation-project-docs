"""Passwords, login sessions, and encryption of stored model keys."""

from __future__ import annotations

import hashlib
import os
import secrets
import time

from cryptography.fernet import Fernet
from fastapi import HTTPException, Request, WebSocket
from pwdlib import PasswordHash

from .config import LOCAL, settings
from .db import Session
from .models import LoginSession, User

passwords = PasswordHash.recommended()
COOKIE = "town_session"


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def find_user(token: str | None) -> User | None:
    if not token:
        return None
    with Session() as db:
        row = db.get(LoginSession, digest(token))
        if not row or row.expires <= time.time():
            return None
        return db.get(User, row.user_id)


def current_user(request: Request) -> User:
    user = find_user(request.cookies.get(COOKIE))
    if not user:
        raise HTTPException(401, "请先登录")
    return user


def socket_user(ws: WebSocket) -> User | None:
    return find_user(ws.cookies.get(COOKIE))


def issue_session(db, user: User, response) -> None:
    token = secrets.token_urlsafe(40)
    db.add(LoginSession(id=digest(token), user_id=user.id, expires=time.time() + settings.session_hours * 3600))
    response.set_cookie(COOKIE, token, httponly=True, secure=settings.cookie_secure, samesite="strict",
                        max_age=settings.session_hours * 3600, path="/")


def revoke_session(db, token: str | None, response) -> None:
    if token:
        row = db.get(LoginSession, digest(token))
        if row:
            db.delete(row)
    response.delete_cookie(COOKIE, path="/")


_fernet: Fernet | None = None


def fernet() -> Fernet:
    """Key from TOWN_ENCRYPTION_KEY, else a local key file created once with 0600 permissions."""
    global _fernet
    if _fernet is None:
        if settings.encryption_key:
            _fernet = Fernet(settings.encryption_key.encode())
        else:
            LOCAL.mkdir(exist_ok=True)
            path = LOCAL / "secret.key"
            if not path.exists():
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                with os.fdopen(fd, "wb") as f:
                    f.write(Fernet.generate_key())
            _fernet = Fernet(path.read_bytes().strip())
    return _fernet


def encrypt(text: str) -> str:
    return fernet().encrypt(text.encode()).decode()


def decrypt(token: str) -> str:
    return fernet().decrypt(token.encode()).decode()
