import uuid
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from ..deps import Ctx, get_ctx
from ..models import APPLICATION_STATUSES, SUBMITTED, Application, ApplicationDocument, ApplicationEvent, ApplicationStatus, Interview, Job, JobMatch, SavedJob
from ..security import delete_file, read_file, store_file
from ..services.discovery import safe_url
from ..services.notifier import zone
from .jobs import ensure_application
from .profile import attachment, clean_name, read_upload

router = APIRouter(prefix="/api", tags=["applications"])
LABELS = {"interested": "Interested", "saved": "Saved", "applied": "Applied", "assessment": "Assessment", "interview": "Interview scheduled",
          "selected": "Selected", "rejected": "Rejected", "on_hold": "On hold"}


class ApplicationIn(BaseModel):
    job_id: uuid.UUID | None = None
    title: str = Field("", max_length=400)
    company: str = Field("", max_length=300)
    location: str = Field("", max_length=400)
    url: str = Field("", max_length=3000)
    status: ApplicationStatus = ApplicationStatus.interested

    @field_validator("url")
    @classmethod
    def _url(cls, v):
        if v.strip() and not safe_url(v):
            raise ValueError("Enter a full web address that starts with https://")
        return v.strip()


class ApplicationPatch(BaseModel):
    status: ApplicationStatus | None = None
    position: float | None = None
    applied_on: date | None = None
    deadline: date | None = None
    follow_up_on: date | None = None
    recruiter_name: str | None = Field(None, max_length=200)
    recruiter_email: EmailStr | Literal[""] | None = None
    recruiter_phone: str | None = Field(None, max_length=40)
    notes: str | None = Field(None, max_length=20000)
    feedback: str | None = Field(None, max_length=20000)


class InterviewIn(BaseModel):
    round_name: str = Field(min_length=1, max_length=120)
    scheduled_at: datetime
    mode: Literal["video", "phone", "in_person"] = "video"
    place: str = Field("", max_length=1000)
    interviewer: str = Field("", max_length=200)
    feedback: str = Field("", max_length=10000)
    outcome: Literal["scheduled", "passed", "failed", "cancelled"] = "scheduled"

    @field_validator("scheduled_at")
    @classmethod
    def _aware(cls, v):
        if v.tzinfo is None:
            raise ValueError("The time zone is missing.")
        return v


def _interview(i: Interview) -> dict:
    return {k: getattr(i, k) for k in ("id", "application_id", "round_name", "scheduled_at", "mode", "place", "interviewer", "feedback", "outcome")}


def _out(a: Application, score: int | None = None, full: bool = False) -> dict:
    out = {k: getattr(a, k) for k in ("id", "job_id", "title", "company", "location", "url", "status", "position", "applied_on", "deadline", "follow_up_on", "recruiter_name", "recruiter_email",
                                      "recruiter_phone", "notes", "feedback", "created_at", "updated_at")}
    out |= {"score": score, "interviews": [_interview(i) for i in a.interviews],
            "documents": [{"id": d.id, "filename": d.filename, "size_bytes": d.size_bytes, "created_at": d.created_at} for d in a.documents]}
    if full:
        out["events"] = [{"id": e.id, "text": e.text, "at": e.at} for e in a.events]
    return out


def _own(ctx: Ctx, aid: uuid.UUID) -> Application:
    a = ctx.db.scalar(select(Application).where(Application.id == aid, Application.user_id == ctx.uid))
    if not a:
        raise HTTPException(404, "This application was not found.")
    return a


def _log(ctx: Ctx, a: Application, text: str) -> None:
    ctx.db.add(ApplicationEvent(user_id=ctx.uid, application_id=a.id, text=text))


def _today(ctx: Ctx) -> date:
    from ..models import SearchPreferences
    return datetime.now(zone(ctx.db.get(SearchPreferences, ctx.uid).timezone)).date()


def _move(ctx: Ctx, a: Application, status: str) -> None:
    if a.status == status:
        return
    _log(ctx, a, f"Moved from {LABELS[a.status]} to {LABELS[status]}")
    a.status = status
    if status in SUBMITTED and status != "on_hold" and not a.applied_on:
        a.applied_on = _today(ctx)
    if status == "saved" and a.job_id:
        ctx.db.execute(insert(SavedJob).values(user_id=ctx.uid, job_id=a.job_id).on_conflict_do_nothing())


def _full(ctx: Ctx, aid: uuid.UUID) -> dict:
    ctx.db.expire_all()
    a = _own(ctx, aid)
    return _out(a, ctx.db.scalar(select(JobMatch.score).where(JobMatch.user_id == ctx.uid, JobMatch.job_id == a.job_id)) if a.job_id else None, full=True)


@router.get("/applications")
def list_applications(ctx: Ctx = Depends(get_ctx)):
    rows = ctx.db.execute(select(Application, JobMatch.score).outerjoin(JobMatch, (JobMatch.job_id == Application.job_id) & (JobMatch.user_id == ctx.uid))
                          .where(Application.user_id == ctx.uid).order_by(Application.position.desc())).all()
    return {"statuses": [{"key": k, "label": LABELS[k]} for k in APPLICATION_STATUSES], "applications": [_out(a, sc) for a, sc in rows]}


@router.post("/applications", status_code=201)
def create_application(body: ApplicationIn, ctx: Ctx = Depends(get_ctx)):
    if body.job_id:
        j = ctx.db.get(Job, body.job_id)
        if not j:
            raise HTTPException(404, "This job was not found.")
        a = ensure_application(ctx, j, "interested")
        _move(ctx, a, body.status.value)
    else:
        if not body.title.strip() or not body.company.strip():
            raise HTTPException(422, "Enter the job title and the company.")
        a = Application(user_id=ctx.uid, title=body.title.strip(), company=body.company.strip(), location=body.location.strip(), url=body.url or None, status="interested",
                        position=datetime.now(UTC).timestamp())
        ctx.db.add(a)
        ctx.db.flush()
        _log(ctx, a, "Added to the tracker")
        _move(ctx, a, body.status.value)
    ctx.db.commit()
    return _full(ctx, a.id)


@router.get("/applications/{aid}")
def get_application(aid: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    return _full(ctx, aid)


@router.patch("/applications/{aid}")
def patch_application(aid: uuid.UUID, body: ApplicationPatch, ctx: Ctx = Depends(get_ctx)):
    a = _own(ctx, aid)
    data = body.model_dump(exclude_unset=True)
    status = data.pop("status", None)
    names = {"applied_on": "application date", "deadline": "deadline", "follow_up_on": "follow-up date", "recruiter_name": "recruiter", "recruiter_email": "recruiter email",
             "recruiter_phone": "recruiter phone", "notes": "notes", "feedback": "feedback"}
    changed = []
    for k, v in data.items():
        v = "" if v is None and k in ("notes", "feedback") else None if v == "" and k not in ("notes", "feedback") else v
        if k == "position":
            a.position = v if v is not None else a.position
        elif getattr(a, k) != v:
            setattr(a, k, v)
            changed.append(names[k])
    if status:
        _move(ctx, a, status.value)
    if changed:
        _log(ctx, a, "Updated " + ", ".join(changed))
    ctx.db.commit()
    return _full(ctx, aid)


@router.delete("/applications/{aid}", status_code=204)
def delete_application(aid: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    a = _own(ctx, aid)
    keys = [d.storage_key for d in a.documents]
    if a.job_id:
        ctx.db.execute(delete(SavedJob).where(SavedJob.user_id == ctx.uid, SavedJob.job_id == a.job_id))
    ctx.db.execute(delete(Application).where(Application.id == a.id))
    ctx.db.commit()
    for k in keys:
        delete_file(k)


# --------------------------------------------------------------------------- interviews
@router.get("/interviews")
def list_interviews(ctx: Ctx = Depends(get_ctx)):
    rows = ctx.db.execute(select(Interview, Application).join(Application, Application.id == Interview.application_id).where(Interview.user_id == ctx.uid)
                          .order_by(Interview.scheduled_at)).all()
    return [_interview(i) | {"title": a.title, "company": a.company, "job_id": a.job_id} for i, a in rows]


@router.post("/applications/{aid}/interviews", status_code=201)
def add_interview(aid: uuid.UUID, body: InterviewIn, ctx: Ctx = Depends(get_ctx)):
    a = _own(ctx, aid)
    ctx.db.add(Interview(user_id=ctx.uid, application_id=a.id, **body.model_dump()))
    _log(ctx, a, f"Scheduled an interview: {body.round_name}")
    if a.status in ("interested", "saved", "applied", "assessment", "on_hold"):
        _move(ctx, a, "interview")
    ctx.db.commit()
    return _full(ctx, aid)


def _own_interview(ctx: Ctx, iid: uuid.UUID) -> Interview:
    i = ctx.db.scalar(select(Interview).where(Interview.id == iid, Interview.user_id == ctx.uid))
    if not i:
        raise HTTPException(404, "This interview was not found.")
    return i


@router.put("/interviews/{iid}")
def update_interview(iid: uuid.UUID, body: InterviewIn, ctx: Ctx = Depends(get_ctx)):
    i = _own_interview(ctx, iid)
    a = _own(ctx, i.application_id)
    if body.outcome != i.outcome:
        _log(ctx, a, f"{body.round_name}: {body.outcome}")
    elif body.scheduled_at != i.scheduled_at:
        _log(ctx, a, f"Moved the interview: {body.round_name}")
    for k, v in body.model_dump().items():
        setattr(i, k, v)
    ctx.db.commit()
    return _full(ctx, a.id)


@router.delete("/interviews/{iid}")
def delete_interview(iid: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    i = _own_interview(ctx, iid)
    a = _own(ctx, i.application_id)
    _log(ctx, a, f"Removed the interview: {i.round_name}")
    ctx.db.execute(delete(Interview).where(Interview.id == iid))
    ctx.db.commit()
    return _full(ctx, a.id)


# --------------------------------------------------------------------------- documents
_ALLOWED = {"pdf": ("application/pdf", b"%PDF-"), "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", b"PK\x03\x04"),
            "png": ("image/png", b"\x89PNG"), "jpg": ("image/jpeg", b"\xff\xd8\xff"), "jpeg": ("image/jpeg", b"\xff\xd8\xff")}


@router.post("/applications/{aid}/documents", status_code=201)
async def add_document(aid: uuid.UUID, file: UploadFile = File(...), ctx: Ctx = Depends(get_ctx)):
    a = _own(ctx, aid)
    data, name = await read_upload(file), clean_name(file.filename)
    kind = _ALLOWED.get(name.lower().rsplit(".", 1)[-1])
    if not kind or not data.startswith(kind[1]):
        raise HTTPException(422, "Upload a PDF, DOCX, PNG or JPG file.")
    if ctx.db.scalar(select(func.count()).select_from(ApplicationDocument).where(ApplicationDocument.application_id == a.id)) >= 10:
        raise HTTPException(400, "An application can hold up to 10 files.")
    ctx.db.add(ApplicationDocument(user_id=ctx.uid, application_id=a.id, filename=name, content_type=kind[0], size_bytes=len(data), storage_key=store_file(data)))
    _log(ctx, a, f"Uploaded {name}")
    ctx.db.commit()
    return _full(ctx, aid)


def _own_doc(ctx: Ctx, did: uuid.UUID) -> ApplicationDocument:
    d = ctx.db.scalar(select(ApplicationDocument).where(ApplicationDocument.id == did, ApplicationDocument.user_id == ctx.uid))
    if not d:
        raise HTTPException(404, "This file was not found.")
    return d


@router.get("/documents/{did}/file")
def download_document(did: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    d = _own_doc(ctx, did)
    return attachment(read_file(d.storage_key), d.filename, d.content_type)


@router.delete("/documents/{did}")
def delete_document(did: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    d = _own_doc(ctx, did)
    a, key = _own(ctx, d.application_id), d.storage_key
    _log(ctx, a, f"Deleted {d.filename}")
    ctx.db.execute(delete(ApplicationDocument).where(ApplicationDocument.id == did))
    ctx.db.commit()
    delete_file(key)
    return _full(ctx, a.id)
