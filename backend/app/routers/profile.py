import re
import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select, update

from ..config import get_settings
from ..deps import Ctx, get_ctx, limit
from ..models import CandidateProfile, CandidateSkill, Resume, SearchPreferences
from ..security import delete_file, encrypt, read_file, store_file
from ..services import llm, matching, notifier, resume, scoring, taxonomy

router = APIRouter(prefix="/api", tags=["profile"])
Short = Field("", max_length=200)
Line = str | None


class SkillIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    kind: Literal["technical", "professional"] | None = None


class EducationIn(BaseModel):
    qualification: str = Field(max_length=300)
    institution: str = Field("", max_length=300)
    year: str = Field("", max_length=20)


class WorkIn(BaseModel):
    title: str = Short
    company: str = Short
    start: str = Field("", max_length=20)
    end: str = Field("", max_length=20)
    description: str = Field("", max_length=3000)


class ProjectIn(BaseModel):
    name: str = Field(max_length=200)
    description: str = Field("", max_length=2000)


class ProfileIn(BaseModel):
    full_name: str = Short
    contact_email: str = Field("", max_length=254)
    phone: str = Field("", max_length=40)
    location: str = Short
    links: list[str] = Field([], max_length=10)
    headline: str = Field("", max_length=300)
    summary: str = Field("", max_length=4000)
    experience_years: float | None = Field(None, ge=0, le=60)
    education_level: int | None = Field(None, ge=1, le=5)
    education: list[EducationIn] = Field([], max_length=15)
    work_history: list[WorkIn] = Field([], max_length=40)
    projects: list[ProjectIn] = Field([], max_length=30)
    certifications: list[str] = Field([], max_length=40)
    industries: list[str] = Field([], max_length=10)
    notice_period_days: int | None = Field(None, ge=0, le=365)
    available_from: date | None = None
    skills: list[SkillIn] = Field([], max_length=150)

    @field_validator("industries")
    @classmethod
    def _known(cls, v):
        return [i for i in v if i in taxonomy.INDUSTRIES]

    @field_validator("certifications", "links")
    @classmethod
    def _trim(cls, v):
        return [x.strip()[:300] for x in v if x.strip()]


class PreferencesIn(BaseModel):
    job_titles: list[str] = Field([], max_length=10)
    cities: list[str] = Field([], max_length=15)
    countries: list[str] = Field([], max_length=15)
    work_modes: list[Literal["remote", "hybrid", "office"]] = []
    expected_salary: int | None = Field(None, ge=0, le=10**12)
    salary_currency: str = Field("INR", pattern=r"^[A-Z]{3}$")
    match_weights: dict[str, int] = {}
    daily_search_enabled: bool = True
    daily_search_hour: int = Field(8, ge=0, le=23)
    timezone: str = Field("Asia/Kolkata", max_length=60)
    email_frequency: Literal["instant", "daily", "weekly", "off"] = "daily"
    notify: dict[str, bool] = {}
    follow_up_days: int = Field(7, ge=1, le=60)

    @field_validator("job_titles")
    @classmethod
    def _titles(cls, v):
        return list(dict.fromkeys(x.strip()[:120] for x in v if x.strip()))

    @field_validator("cities")
    @classmethod
    def _cities(cls, v):
        return list(dict.fromkeys(taxonomy.city_name(x)[:100] for x in v if x.strip()))

    @field_validator("countries")
    @classmethod
    def _countries(cls, v):
        codes = [taxonomy.country_code(x) for x in v]
        if None in codes:
            raise ValueError("One of the countries is not recognised.")
        return list(dict.fromkeys(codes))

    @field_validator("match_weights")
    @classmethod
    def _weights(cls, v):
        if not v:
            return {}
        if set(v) != set(matching.DEFAULT_WEIGHTS) or any(not 0 <= n <= 100 for n in v.values()) or sum(v.values()) != 100:
            raise ValueError("The six weights must add up to 100.")
        return v

    @field_validator("timezone")
    @classmethod
    def _zone(cls, v):
        if notifier.zone(v).key != v:
            raise ValueError("This time zone is not recognised.")
        return v

    @field_validator("notify")
    @classmethod
    def _notify(cls, v):
        return {k: b for k, b in v.items() if k in notifier.TYPES}


def _row(obj, skip=()) -> dict:
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns if c.name not in {"user_id", *skip}}


def profile_out(ctx: Ctx) -> dict:
    p = ctx.db.get(CandidateProfile, ctx.uid)
    skills = ctx.db.scalars(select(CandidateSkill).where(CandidateSkill.user_id == ctx.uid).order_by(func.lower(CandidateSkill.name))).all()
    prefs = ctx.db.get(SearchPreferences, ctx.uid)
    out = _row(p) | {"skills": [{"name": k.name, "kind": k.kind, "source": k.source} for k in skills]}
    checks = [("Upload your resume", bool(ctx.db.scalar(select(func.count()).select_from(Resume).where(Resume.user_id == ctx.uid)))),
              ("Add at least five skills", len(skills) >= 5), ("Add your total experience", p.experience_years is not None),
              ("Add your education", p.education_level is not None), ("Choose preferred job titles", bool(prefs.job_titles)),
              ("Choose preferred cities or countries", bool(prefs.cities or prefs.countries)), ("Choose remote, hybrid or office work", bool(prefs.work_modes))]
    out["completeness"] = {"percent": round(100 * sum(ok for _, ok in checks) / len(checks)), "todo": [t for t, ok in checks if not ok]}
    return out


def rescore(uid: uuid.UUID) -> None:
    scoring.score_user(uid)
    scoring.refresh_advice(uid)


@router.get("/meta")
def meta():
    """Choices for form fields."""
    return {"skills": [{"name": s.name, "kind": s.kind} for s in taxonomy.SKILLS.values()], "cities": sorted(taxonomy.CITIES),
            "countries": sorted(({"code": c, "name": taxonomy.country_name(c)} for c in taxonomy.COUNTRIES), key=lambda c: c["name"]),
            "industries": list(taxonomy.INDUSTRIES), "degrees": [{"level": k, "name": v} for k, v in taxonomy.DEGREES.items()],
            "weights": [{"key": k, "label": matching.LABELS[k], "default": v} for k, v in matching.DEFAULT_WEIGHTS.items()],
            "notification_types": [{"key": k, "label": v} for k, v in notifier.TYPES.items()]}


@router.get("/profile")
def get_profile(ctx: Ctx = Depends(get_ctx)):
    return profile_out(ctx)


@router.put("/profile")
def put_profile(body: ProfileIn, ctx: Ctx = Depends(get_ctx)):
    p = ctx.db.get(CandidateProfile, ctx.uid)
    data = body.model_dump(exclude={"skills"})
    for k, v in data.items():
        setattr(p, k, v if v != "" else None)
    _set_skills(ctx, [(s.name, s.kind) for s in body.skills], "manual", replace=True)
    ctx.db.commit()
    rescore(ctx.uid)
    ctx.db.expire_all()
    return profile_out(ctx)


def _set_skills(ctx: Ctx, items: list[tuple[str, str | None]], source: str, replace: bool) -> None:
    have = {k.key: k for k in ctx.db.scalars(select(CandidateSkill).where(CandidateSkill.user_id == ctx.uid))}
    wanted = {}
    for name, kind in items:
        if name.strip():
            c = taxonomy.canonical(name)
            wanted.setdefault(c.key, (c.name, c.kind if c.key in taxonomy.SKILLS else kind or "technical"))
    if replace:
        gone = [v.id for k, v in have.items() if k not in wanted]
        ctx.db.execute(delete(CandidateSkill).where(CandidateSkill.id.in_(gone)))
    for key, (name, kind) in wanted.items():
        if key not in have:
            ctx.db.add(CandidateSkill(user_id=ctx.uid, key=key, name=name, kind=kind, source=source))


@router.get("/preferences")
def get_preferences(ctx: Ctx = Depends(get_ctx)):
    p = ctx.db.get(SearchPreferences, ctx.uid)
    out = _row(p, ("last_digest_at", "updated_at"))
    out["match_weights"] = matching.DEFAULT_WEIGHTS | p.match_weights
    out["notify"] = {k: p.notify.get(k, True) for k in notifier.TYPES}
    return out


@router.put("/preferences")
def put_preferences(body: PreferencesIn, ctx: Ctx = Depends(get_ctx)):
    p = ctx.db.get(SearchPreferences, ctx.uid)
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    ctx.db.commit()
    rescore(ctx.uid)
    ctx.db.expire_all()
    return get_preferences(ctx)


# --------------------------------------------------------------------------- resumes
def _resume_out(r: Resume) -> dict:
    return {"id": r.id, "filename": r.filename, "size_bytes": r.size_bytes, "is_primary": r.is_primary, "parsed_by": r.parsed_by, "created_at": r.created_at,
            "extracted": r.extracted, "analysis": r.analysis}


def _own(ctx: Ctx, rid: uuid.UUID) -> Resume:
    r = ctx.db.scalar(select(Resume).where(Resume.id == rid, Resume.user_id == ctx.uid))
    if not r:
        raise HTTPException(404, "This resume was not found.")
    return r


def clean_name(name: str | None) -> str:
    base = re.split(r"[\\/]", name or "file")[-1]
    return re.sub(r"[\x00-\x1f\x7f\"<>|:*?]", "_", base)[-200:] or "file"


async def read_upload(file: UploadFile) -> bytes:
    most = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(most + 1)
    if len(data) > most:
        raise HTTPException(413, f"The file is larger than {get_settings().max_upload_mb} MB.")
    if not data:
        raise HTTPException(400, "The file is empty.")
    return data


def attachment(data: bytes, filename: str, content_type: str) -> Response:
    from urllib.parse import quote
    return Response(data, media_type=content_type, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}", "Cache-Control": "no-store"})


def apply_to_profile(ctx: Ctx, x: resume.Extracted, replace: bool) -> None:
    """Fills empty fields and adds skills. With replace, the resume wins over what was there."""
    p = ctx.db.get(CandidateProfile, ctx.uid)
    levels = [lvl for e in x.education for lvl in taxonomy.degrees_in(e.qualification)]
    new = {"full_name": x.full_name, "contact_email": x.email, "phone": x.phone, "location": x.location, "links": x.links, "headline": x.headline[:300], "summary": x.summary[:4000],
           "experience_years": x.experience_years, "education_level": max(levels, default=None), "education": [e.model_dump() for e in x.education],
           "work_history": [w.model_dump() for w in x.work_history], "projects": [q.model_dump() for q in x.projects], "certifications": x.certifications, "industries": x.industries}
    for k, v in new.items():
        if v not in (None, "", []) and (replace or getattr(p, k) in (None, "", [])):
            setattr(p, k, v)
    _set_skills(ctx, [(s, "technical") for s in x.technical_skills] + [(s, "professional") for s in x.professional_skills], "resume", replace)


@router.get("/resumes")
def list_resumes(ctx: Ctx = Depends(get_ctx)):
    return [_resume_out(r) for r in ctx.db.scalars(select(Resume).where(Resume.user_id == ctx.uid).order_by(Resume.is_primary.desc(), Resume.created_at.desc()))]


@router.post("/resumes", status_code=201)
async def upload_resume(file: UploadFile = File(...), ctx: Ctx = Depends(get_ctx)):
    data = await read_upload(file)
    from fastapi.concurrency import run_in_threadpool
    return await run_in_threadpool(_ingest, ctx, clean_name(file.filename), data)


def _ingest(ctx: Ctx, filename: str, data: bytes) -> dict:
    limit(f"upload:{ctx.uid}", 20, 60)
    if ctx.db.scalar(select(func.count()).select_from(Resume).where(Resume.user_id == ctx.uid)) >= 10:
        raise HTTPException(400, "You can keep up to 10 resumes. Delete one first.")
    try:
        kind = resume.detect_type(filename, data)
        text = resume.extract_text(kind, data)
    except resume.ResumeError as e:
        raise HTTPException(422, str(e)) from None
    notice, by = "", "rules"
    x = None
    if llm.available_to(ctx.user):
        ctx.db.commit()
        try:
            x, by = resume.parse_with_ai(llm.for_user(ctx.user), text), "ai"
        except llm.AIUnavailable as e:
            notice = f"The AI reader was not available, so the built-in reader was used. {e}"
    x = x or resume.parse_with_rules(text)
    ctx.db.execute(update(Resume).where(Resume.user_id == ctx.uid).values(is_primary=False))
    r = Resume(user_id=ctx.uid, filename=filename, content_type=kind, size_bytes=len(data), storage_key=store_file(data), text_encrypted=encrypt(text.encode()),
               extracted=x.model_dump(), parsed_by=by, is_primary=True)
    ctx.db.add(r)
    apply_to_profile(ctx, x, replace=False)
    ctx.db.commit()
    rescore(ctx.uid)
    ctx.db.refresh(r)
    if not r.analysis:
        r.analysis = resume.advice(text, x, [], 0, set())
        ctx.db.commit()
    return _resume_out(r) | {"notice": notice}


@router.post("/resumes/{rid}/apply")
def apply_resume(rid: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    """Replaces the profile with what this resume says and makes it the main one."""
    r = _own(ctx, rid)
    ctx.db.execute(update(Resume).where(Resume.user_id == ctx.uid).values(is_primary=False))
    ctx.db.execute(update(Resume).where(Resume.id == r.id).values(is_primary=True))
    apply_to_profile(ctx, resume.Extracted.model_validate(r.extracted), replace=True)
    ctx.db.commit()
    rescore(ctx.uid)
    ctx.db.expire_all()
    return profile_out(ctx)


@router.get("/resumes/{rid}/file")
def download_resume(rid: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    r = _own(ctx, rid)
    return attachment(read_file(r.storage_key), r.filename, r.content_type)


@router.delete("/resumes/{rid}", status_code=204)
def delete_resume(rid: uuid.UUID, tasks: BackgroundTasks, ctx: Ctx = Depends(get_ctx)):
    r = _own(ctx, rid)
    key, primary = r.storage_key, r.is_primary
    ctx.db.delete(r)
    ctx.db.flush()
    if primary and (nxt := ctx.db.scalar(select(Resume).where(Resume.user_id == ctx.uid).order_by(Resume.created_at.desc()).limit(1))):
        nxt.is_primary = True
        tasks.add_task(scoring.refresh_advice, ctx.uid)
    ctx.db.commit()
    delete_file(key)
