import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, update
from sqlalchemy.sql import func

from ..deps import Ctx, get_ctx, limit
from ..models import AssistantMessage, Job, Notification
from ..services import assistant, notifier

router = APIRouter(prefix="/api", tags=["assistant"])


class Ask(BaseModel):
    message: str = Field("", max_length=6000)
    action: str | None = None
    job_id: uuid.UUID | None = None


def _out(m: AssistantMessage) -> dict:
    return {k: getattr(m, k) for k in ("id", "role", "content", "warnings", "created_at")}


@router.get("/assistant")
def thread(job_id: uuid.UUID | None = None, ctx: Ctx = Depends(get_ctx)):
    return {"messages": [_out(m) for m in assistant.history(ctx.db, ctx.uid, job_id)],
            "actions": [{"key": k, "label": v[0], "needs_job": v[1]} for k, v in assistant.ACTIONS.items()]}


@router.post("/assistant")
def ask(body: Ask, ctx: Ctx = Depends(get_ctx)):
    if body.action and body.action not in assistant.ACTIONS:
        raise HTTPException(422, "This action is not known.")
    if not body.action and not body.message.strip():
        raise HTTPException(422, "Type a question first.")
    job = None
    if body.job_id and not (job := ctx.db.get(Job, body.job_id)):
        raise HTTPException(404, "This job was not found.")
    limit(f"ai:{ctx.uid}", 60, 60)
    return _out(assistant.ask(ctx.db, ctx.user, body.message.strip(), body.action, job))


@router.delete("/assistant", status_code=204)
def clear(job_id: uuid.UUID | None = None, ctx: Ctx = Depends(get_ctx)):
    ctx.db.execute(delete(AssistantMessage).where(AssistantMessage.user_id == ctx.uid, AssistantMessage.job_id == job_id if job_id else AssistantMessage.job_id.is_(None)))
    ctx.db.commit()


# --------------------------------------------------------------------------- notifications
@router.get("/notifications")
def notifications(ctx: Ctx = Depends(get_ctx)):
    from sqlalchemy import select
    rows = ctx.db.scalars(select(Notification).where(Notification.user_id == ctx.uid).order_by(Notification.created_at.desc()).limit(100))
    return {"unread": notifier.unread(ctx.db, ctx.uid),
            "items": [{k: getattr(n, k) for k in ("id", "type", "title", "body", "link", "read_at", "email_status", "created_at")} for n in rows]}


class MarkRead(BaseModel):
    ids: list[uuid.UUID] | None = Field(None, max_length=200, description="Leave out to mark everything as read")


@router.post("/notifications/read", status_code=204)
def mark_read(body: MarkRead, ctx: Ctx = Depends(get_ctx)):
    q = update(Notification).where(Notification.user_id == ctx.uid, Notification.read_at.is_(None))
    if body.ids is not None:
        q = q.where(Notification.id.in_(body.ids))
    ctx.db.execute(q.values(read_at=func.now()))
    ctx.db.commit()
