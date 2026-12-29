"""Job sources, AI provider and email settings. Saved secrets can be replaced but never read back."""
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, select

from ..db import system_session
from ..deps import Ctx, get_ctx, require_admin
from ..models import JobSource, JobSourceLink
from ..security import decrypt_json, encrypt_json
from ..services import discovery, llm, mailer, settings_store
from ..sources.base import Query
from ..sources.registry import ALL, CONNECTORS

router = APIRouter(prefix="/api", tags=["integrations"])


def _source_out(row: JobSource, jobs: int, admin: bool) -> dict:
    info = ALL[row.id]
    src = discovery.load(row)
    ready = bool(src and src.ready())
    if info.access == "none":
        state = "unavailable"
    elif not ready:
        state = "needs_setup"
    elif not row.enabled:
        state = "off"
    else:
        state = "error" if row.last_error and not (row.last_success_at and row.last_error_at and row.last_success_at > row.last_error_at) else "connected" if row.last_success_at else "ready"
    out = {"id": row.id, "name": info.name, "access": info.access, "homepage": info.homepage, "about": info.about, "docs_url": info.docs_url, "setup": info.setup, "state": state,
           "enabled": row.enabled, "jobs": jobs, "last_success_at": row.last_success_at, "last_error": row.last_error, "search_url": info.search_url, "daily_quota": info.daily_quota,
           "quota_used": row.quota_used if row.quota_date and row.last_request_at and row.quota_date == func_today() else 0}
    if admin:
        saved = decrypt_json(row.credentials_encrypted)
        out |= {"credentials": [{"key": f.key, "label": f.label, "secret": f.secret, "saved": bool(saved.get(f.key))} for f in info.credentials],
                "options": [{"key": f.key, "label": f.label, "help": f.help, "value": row.config.get(f.key, "")} for f in info.options],
                "boards": row.config.get("boards", []) if info.access == "boards" else None}
    return out


def func_today():
    from datetime import UTC, datetime
    return datetime.now(UTC).date()


@router.get("/sources")
def sources(ctx: Ctx = Depends(get_ctx)):
    counts = dict(ctx.db.execute(select(JobSourceLink.source_id, func.count()).group_by(JobSourceLink.source_id)).all())
    rows = {r.id: r for r in ctx.db.scalars(select(JobSource))}
    return [_source_out(rows[k], counts.get(k, 0), ctx.user.role == "admin") for k in ALL if k != "manual" and k in rows]


class SourceIn(BaseModel):
    enabled: bool = True
    credentials: dict[str, str] = {}
    options: dict[str, str] = {}
    boards: list[str] | None = Field(None, max_length=60)

    @field_validator("boards")
    @classmethod
    def _boards(cls, v):
        # People paste the whole careers address; keep the board name.
        return None if v is None else list(dict.fromkeys(b.strip().rstrip("/").split("?")[0].split("/")[-1][:100] for b in v if b.strip()))


@router.put("/admin/sources/{sid}")
def save_source(sid: str, body: SourceIn, ctx: Ctx = Depends(require_admin)):
    if sid not in CONNECTORS:
        raise HTTPException(404, "This source cannot be connected.")
    info = ALL[sid]
    with system_session() as s:
        row = s.get(JobSource, sid)
        saved = decrypt_json(row.credentials_encrypted)
        allowed = {f.key for f in info.credentials}
        saved |= {k: v.strip()[:500] for k, v in body.credentials.items() if k in allowed and v.strip()}
        row.credentials_encrypted = encrypt_json(saved) if saved else None
        row.config = {k: v.strip()[:200] for k, v in body.options.items() if k in {f.key for f in info.options}} | ({"boards": body.boards or []} if info.access == "boards" else {})
        row.enabled = body.enabled
        row.last_error = row.last_error_at = None
        s.commit()
    return next(x for x in sources(ctx) if x["id"] == sid)


@router.post("/admin/sources/{sid}/test")
def test_source(sid: str, ctx: Ctx = Depends(require_admin)):
    """Makes one real request and keeps the jobs it returns."""
    if sid not in CONNECTORS:
        raise HTTPException(404, "This source cannot be connected.")
    out = discovery.fetch_source(sid, Query("software engineer", "", "IN" if sid != "arbeitnow" else None), force=True)
    out.pop("ids", None)
    return out


@router.delete("/admin/sources/{sid}/credentials", status_code=204)
def clear_source(sid: str, _: Ctx = Depends(require_admin)):
    with system_session() as s:
        row = s.get(JobSource, sid)
        if row:
            row.credentials_encrypted, row.last_error, row.last_error_at = None, None, None
            s.commit()


# --------------------------------------------------------------------------- AI provider
class AIIn(BaseModel):
    provider: Literal["", "anthropic", "openai_compatible"]
    model: str = Field("", max_length=120)
    api_key: str = Field("", max_length=500, description="Leave empty to keep the saved key")
    base_url: str = Field("", max_length=300)
    auto_analyse: int = Field(0, ge=0, le=50)

    @field_validator("base_url")
    @classmethod
    def _url(cls, v):
        v = v.strip()
        if v and (urlsplit(v).scheme not in ("http", "https") or not urlsplit(v).netloc):
            raise ValueError("Enter a full address, such as https://api.example.com/v1")
        return v


class EmailIn(BaseModel):
    host: str = Field("", max_length=200)
    port: int = Field(587, ge=1, le=65535)
    security: Literal["starttls", "ssl", "none"] = "starttls"
    username: str = Field("", max_length=300)
    password: str = Field("", max_length=500, description="Leave empty to keep the saved password")
    from_address: EmailStr | Literal[""] = ""


@router.get("/admin/settings")
def get_settings_(_: Ctx = Depends(require_admin)):
    a, e = settings_store.ai(), settings_store.email()
    return {"ai": {k: a.get(k, d) for k, d in (("provider", ""), ("model", ""), ("base_url", ""), ("auto_analyse", 0))} | {"key_saved": bool(a.get("api_key")), "default_model": llm.DEFAULT_MODEL},
            "email": {k: e.get(k, d) for k, d in (("host", ""), ("port", 587), ("security", "starttls"), ("username", ""), ("from_address", ""))} | {"password_saved": bool(e.get("password"))}}


@router.put("/admin/settings/ai", status_code=204)
def save_ai(body: AIIn, _: Ctx = Depends(require_admin)):
    old = settings_store.ai()
    if not body.provider:
        settings_store.save("ai", {})
        return
    # A saved key belongs to one provider and address. Never send it to a different one.
    same = old.get("provider") == body.provider and old.get("base_url", "") == body.base_url
    key = body.api_key.strip() or (old.get("api_key", "") if same else "")
    if body.provider == "anthropic" and not key:
        raise HTTPException(422, "Enter the API key.")
    if body.provider == "openai_compatible" and not (body.base_url and body.model.strip()):
        raise HTTPException(422, "Enter the provider's address and a model name.")
    settings_store.save("ai", body.model_dump() | {"api_key": key, "model": body.model.strip()})


@router.post("/admin/settings/ai/test")
def test_ai(_: Ctx = Depends(require_admin)):
    p = llm.configured()
    if not p:
        raise HTTPException(409, "Save an AI provider first.")
    p.text("Reply with one short sentence.", [{"role": "user", "content": "Say that the connection works."}], 2000)
    return {"message": f"Connected. {p.model} answered."}


@router.put("/admin/settings/email", status_code=204)
def save_email(body: EmailIn, _: Ctx = Depends(require_admin)):
    old = settings_store.email()
    if not body.host.strip():
        settings_store.save("email", {})
        return
    if not body.from_address:
        raise HTTPException(422, "Enter the address that emails are sent from.")
    same = old.get("host") == body.host.strip()
    settings_store.save("email", body.model_dump() | {"host": body.host.strip(), "password": body.password or (old.get("password", "") if same else "")})


@router.post("/admin/settings/email/test")
def test_email(ctx: Ctx = Depends(require_admin)):
    try:
        mailer.send(ctx.user.email, "Email is working", [{"title": "Email is set up", "body": "JOB HUNT can now send you job alerts and reminders.", "link": "/settings"}])
    except mailer.MailError as e:
        raise HTTPException(502, str(e)) from None
    return {"message": f"Test email sent to {ctx.user.email}."}
