import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import AfterValidator, BaseModel, EmailStr, Field
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError

from ..config import get_settings
from ..db import system_session
from ..deps import COOKIE, Ctx, client_ip, get_ctx, limit
from ..models import ApplicationDocument, CandidateProfile, PasswordReset, Resume, SearchPreferences, User, UserSession
from ..security import clear_attempts, delete_file, hash_password, hash_token, new_token, record_attempt, too_many, verify_password
from ..services import llm, mailer, notifier

router = APIRouter(prefix="/api", tags=["account"])


def _strong(pw: str) -> str:
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"[^A-Za-z]", pw):
        raise ValueError("Use at least one letter and one number or symbol.")
    return pw


Password = Annotated[str, Field(min_length=10, max_length=200), AfterValidator(_strong)]


class Register(BaseModel):
    email: EmailStr
    password: Password
    full_name: str = Field("", max_length=200)
    timezone: str = Field("Asia/Kolkata", max_length=60)


class Login(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)


class Forgot(BaseModel):
    email: EmailStr


class Reset(BaseModel):
    token: str = Field(max_length=100)
    password: Password


class ChangePassword(BaseModel):
    current: str = Field(max_length=200)
    password: Password


class Consent(BaseModel):
    allow: bool


class DeleteAccount(BaseModel):
    password: str = Field(max_length=200)


def _start_session(s, response: Response, request: Request, user: User) -> None:
    cfg = get_settings()
    token, hashed = new_token()
    now = datetime.now(UTC)
    s.add(UserSession(token_hash=hashed, user_id=user.id, user_agent=(request.headers.get("user-agent") or "")[:300], expires_at=now + timedelta(days=cfg.session_days)))
    user.last_login_at = now
    response.set_cookie(COOKIE, token, max_age=cfg.session_days * 86400, httponly=True, secure=cfg.cookie_secure, samesite="lax", path="/")


def _me(user: User, unread: int = 0, name: str | None = None) -> dict:
    return {"id": user.id, "email": user.email, "role": user.role, "full_name": name, "ai_consent": user.ai_consent_at is not None,
            "ai_connected": llm.configured() is not None, "email_connected": mailer.configured(), "unread": unread}


@router.get("/auth/options")
def options():
    return {"allow_registration": get_settings().allow_registration, "password_reset": mailer.configured()}


@router.post("/auth/register", status_code=201)
def register(body: Register, request: Request, response: Response):
    cfg = get_settings()
    if not cfg.allow_registration:
        raise HTTPException(403, "New accounts are turned off on this server.")
    limit(f"register:{client_ip(request)}", 10, 60)
    email = body.email.lower()
    with system_session() as s:
        s.execute(text("SELECT pg_advisory_xact_lock(724003)"))  # two first sign-ups cannot both become admin
        if s.scalar(select(User.id).where(User.email == email)):
            raise HTTPException(409, "An account with this email already exists. Sign in instead.")
        first = not s.scalar(select(func.count()).select_from(User))
        user = User(email=email, password_hash=hash_password(body.password), role="admin" if (email == cfg.admin_email if cfg.admin_email else first) else "user")
        s.add(user)
        s.flush()
        s.add(CandidateProfile(user_id=user.id, full_name=body.full_name.strip() or None, contact_email=email))
        s.add(SearchPreferences(user_id=user.id, timezone=notifier.zone(body.timezone).key))
        _start_session(s, response, request, user)
        try:
            s.commit()
        except IntegrityError:
            raise HTTPException(409, "An account with this email already exists. Sign in instead.") from None
        return _me(user, name=body.full_name.strip() or None)


@router.post("/auth/login")
def login(body: Login, request: Request, response: Response):
    email = body.email.lower()
    by_email, by_ip = f"login:{email}", f"login-ip:{client_ip(request)}"
    with system_session() as s:
        if too_many(s, by_email, 8, 15) or too_many(s, by_ip, 40, 15):
            raise HTTPException(429, "Too many failed attempts. Wait 15 minutes and try again.")
        user = s.scalar(select(User).where(User.email == email))
        if not verify_password(user.password_hash if user else None, body.password) or not user.is_active:
            record_attempt(s, by_email)
            record_attempt(s, by_ip)
            s.commit()
            raise HTTPException(401, "The email or password is not correct.")
        clear_attempts(s, by_email)
        _start_session(s, response, request, user)
        s.commit()
        return _me(user, notifier.unread(s, user.id), s.get(CandidateProfile, user.id).full_name)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response):
    if token := request.cookies.get(COOKIE):
        with system_session() as s:
            s.execute(delete(UserSession).where(UserSession.token_hash == hash_token(token)))
            s.commit()
    response.delete_cookie(COOKIE, path="/")


@router.get("/auth/me")
def me(ctx: Ctx = Depends(get_ctx)):
    return _me(ctx.user, notifier.unread(ctx.db, ctx.uid), ctx.db.get(CandidateProfile, ctx.uid).full_name)


@router.post("/auth/forgot", status_code=202)
def forgot(body: Forgot, request: Request):
    limit(f"forgot:{client_ip(request)}", 5, 60)
    if not mailer.configured():
        raise HTTPException(503, "This server cannot send email yet, so passwords cannot be reset by email. Ask the administrator.")
    with system_session() as s:
        user = s.scalar(select(User).where(User.email == body.email.lower(), User.is_active))
        if user and not too_many(s, f"forgot-user:{user.id}", 3, 60):
            record_attempt(s, f"forgot-user:{user.id}")
            token, hashed = new_token()
            s.add(PasswordReset(token_hash=hashed, user_id=user.id, expires_at=datetime.now(UTC) + timedelta(hours=1)))
            s.commit()
            try:
                mailer.send(user.email, "Reset your password", [{"title": "Choose a new password", "body": "This link works once and expires in one hour.", "link": f"/reset?token={token}"}],
                            footer="If you did not ask for this, you can ignore this email.")
            except mailer.MailError:
                pass  # the reply below is the same whether or not the account exists
    return {"message": "If that email has an account, a reset link is on its way."}


@router.post("/auth/reset", status_code=204)
def reset(body: Reset, request: Request):
    limit(f"reset:{client_ip(request)}", 20, 60)
    with system_session() as s:
        row = s.get(PasswordReset, hash_token(body.token))
        if not row or row.expires_at < datetime.now(UTC):
            raise HTTPException(400, "This reset link has expired or was already used. Ask for a new one.")
        s.get(User, row.user_id).password_hash = hash_password(body.password)
        s.execute(delete(PasswordReset).where(PasswordReset.user_id == row.user_id))
        s.execute(delete(UserSession).where(UserSession.user_id == row.user_id))
        s.commit()


def _confirm(ctx: Ctx, password: str) -> None:
    limit(f"confirm:{ctx.uid}", 10, 15)
    if not verify_password(ctx.user.password_hash, password):
        raise HTTPException(400, "The current password is not correct.")


@router.post("/account/password", status_code=204)
def change_password(body: ChangePassword, request: Request, ctx: Ctx = Depends(get_ctx)):
    _confirm(ctx, body.current)
    ctx.user.password_hash = hash_password(body.password)
    ctx.db.commit()
    with system_session() as s:  # sign out everywhere else
        s.execute(delete(UserSession).where(UserSession.user_id == ctx.uid, UserSession.token_hash != hash_token(request.cookies[COOKIE])))
        s.commit()


@router.put("/account/ai-consent", status_code=204)
def consent(body: Consent, ctx: Ctx = Depends(get_ctx)):
    ctx.user.ai_consent_at = datetime.now(UTC) if body.allow else None
    ctx.db.commit()


@router.get("/account/export")
def export(ctx: Ctx = Depends(get_ctx)):
    """Everything stored about this person, as JSON. Files are downloaded separately."""
    from fastapi.encoders import jsonable_encoder

    from ..models import USER_TABLES, Base
    out = {"exported_at": datetime.now(UTC), "account": {"email": ctx.user.email, "created_at": ctx.user.created_at, "ai_consent_at": ctx.user.ai_consent_at}}
    for name in USER_TABLES:
        t = Base.metadata.tables[name]
        cols = [c for c in t.c if c.name not in ("text_encrypted", "storage_key", "user_id")]
        out[name] = [dict(r) for r in ctx.db.execute(select(*cols).where(t.c.user_id == ctx.uid)).mappings()]
    from fastapi.responses import JSONResponse
    return JSONResponse(jsonable_encoder(out), headers={"Content-Disposition": f'attachment; filename="job-hunt-data-{secrets.token_hex(3)}.json"'})


@router.post("/account/delete", status_code=204)
def delete_account(body: DeleteAccount, response: Response, ctx: Ctx = Depends(get_ctx)):
    _confirm(ctx, body.password)
    files = [*ctx.db.scalars(select(Resume.storage_key).where(Resume.user_id == ctx.uid)),
             *ctx.db.scalars(select(ApplicationDocument.storage_key).where(ApplicationDocument.user_id == ctx.uid))]
    uid = ctx.uid
    ctx.db.rollback()
    with system_session() as s:
        s.execute(delete(User).where(User.id == uid))  # every related row goes with it
        s.commit()
    for key in files:
        delete_file(key)
    response.delete_cookie(COOKIE, path="/")
