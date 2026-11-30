"""Login, logout and the player's profile."""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from ...infra.db import Session
from ...infra.models import User
from ...infra.security import COOKIE, current_user, issue_session, passwords, revoke_session

router = APIRouter(tags=["auth"])


class LoginBody(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=200)


class PasswordBody(BaseModel):
    old: str = Field(min_length=1, max_length=200)
    new: str = Field(min_length=8, max_length=200)


# Failed logins per username within the window (per process; enough to slow guessing).
_FAILURES: dict[str, list[float]] = {}
WINDOW, MAX_FAILURES = 300.0, 8


def _throttled(username: str) -> bool:
    now = time.monotonic()
    recent = [t for t in _FAILURES.get(username, []) if now - t < WINDOW]
    _FAILURES[username] = recent
    return len(recent) >= MAX_FAILURES


class ProfileBody(BaseModel):
    bio: str = Field(default="", max_length=300)
    goal: str = Field(default="", max_length=300)


def profile(user: User, default_password: bool | None = None) -> dict:
    out = {"id": user.id, "name": user.name, "bio": user.bio, "goal": user.goal}
    if default_password is not None:
        out["default_password"] = default_password
    return out


@router.post("/api/auth/login")
def login(body: LoginBody, response: Response) -> dict:
    username = body.username.strip()
    if _throttled(username):
        raise HTTPException(429, "尝试次数太多，请过几分钟再试")
    with Session() as db:
        user = db.get(User, username)
        if not user or not passwords.verify(body.password, user.password_hash):
            _FAILURES.setdefault(username, []).append(time.monotonic())
            raise HTTPException(401, "用户名或密码不正确")
        _FAILURES.pop(username, None)
        issue_session(db, user, response)
        db.commit()
        return profile(user, default_password=body.password == user.id)


@router.post("/api/auth/logout")
def logout(request: Request, response: Response) -> dict:
    with Session() as db:
        revoke_session(db, request.cookies.get(COOKIE), response)
        db.commit()
    return {"ok": True}


@router.get("/api/me")
def me(user: User = Depends(current_user)) -> dict:
    return profile(user, default_password=passwords.verify(user.id, user.password_hash))


@router.post("/api/me/password")
def change_password(body: PasswordBody, user: User = Depends(current_user)) -> dict:
    if body.new == user.id:
        raise HTTPException(400, "新密码不能和用户名相同")
    with Session() as db:
        row = db.get(User, user.id)
        if not passwords.verify(body.old, row.password_hash):
            raise HTTPException(400, "原密码不正确")
        row.password_hash = passwords.hash(body.new)
        db.commit()
    return {"ok": True}


@router.put("/api/me")
def update_me(body: ProfileBody, user: User = Depends(current_user)) -> dict:
    with Session() as db:
        row = db.get(User, user.id)
        row.bio, row.goal = body.bio.strip(), body.goal.strip()
        db.commit()
        return profile(row)
