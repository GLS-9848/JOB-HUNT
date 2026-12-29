import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import SessionLocal, system_session
from .models import User, UserSession
from .security import hash_token, record_attempt, too_many

COOKIE = "jobhunt_session"


@dataclass
class Ctx:
    db: Session
    user: User

    @property
    def uid(self) -> uuid.UUID:
        return self.user.id


def client_ip(request: Request) -> str:
    if get_settings().trust_proxy_headers and (fwd := request.headers.get("x-forwarded-for")):
        return fwd.split(",")[-1].strip()  # the last hop is the one our own proxy added
    return request.client.host if request.client else "unknown"


def get_ctx(request: Request) -> Iterator[Ctx]:
    token = request.cookies.get(COOKIE)
    user_id = None
    if token:
        with system_session() as s:
            user_id = s.scalar(
                select(UserSession.user_id).join(User, User.id == UserSession.user_id).where(
                    UserSession.token_hash == hash_token(token),
                    UserSession.expires_at > datetime.now(UTC), User.is_active))
    if not user_id:
        raise HTTPException(401, "Sign in to continue.")
    with SessionLocal(info={"user_id": user_id}) as db:
        user = db.get(User, user_id)
        if user is None:
            raise HTTPException(401, "Sign in to continue.")
        yield Ctx(db, user)


def require_admin(ctx: Ctx = Depends(get_ctx)) -> Ctx:
    if ctx.user.role != "admin":
        raise HTTPException(403, "Only an administrator can change this.")
    return ctx


def limit(key: str, max_calls: int, minutes: int) -> None:
    """Counts one call against a limit, or refuses it."""
    with system_session() as s:
        if too_many(s, key, max_calls, minutes):
            raise HTTPException(429, "Too many requests. Wait a few minutes and try again.")
        record_attempt(s, key)
        s.commit()
