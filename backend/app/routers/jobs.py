import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import and_, case, delete, exists, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from ..db import system_session
from ..deps import Ctx, get_ctx, limit
from ..models import SUBMITTED, Application, ApplicationEvent, Company, Interview, Job, JobMatch, JobSkill, JobSourceLink, SavedJob, SearchHistory, SearchPreferences
from ..services import discovery, scoring, taxonomy
from ..services.notifier import zone
from ..sources.base import RawJob
from ..sources.registry import ALL

router = APIRouter(prefix="/api", tags=["jobs"])


def job_out(j: Job, m: JobMatch | None, saved: bool, app_status: str | None, full: bool = False) -> dict:
    out = {"id": j.id, "title": j.title, "company": j.company.name, "logo_url": j.company.logo_url, "location": j.location, "work_mode": j.work_mode,
           "employment_type": j.employment_type, "salary_min": j.salary_min, "salary_max": j.salary_max, "salary_currency": j.salary_currency, "salary_text": j.salary_text,
           "salary_estimated": j.salary_estimated, "exp_min": j.exp_min, "exp_max": j.exp_max, "exp_inferred": j.exp_inferred, "summary": j.summary, "posted_at": j.posted_at,
           "deadline": j.deadline, "status": j.status, "first_seen_at": j.first_seen_at, "last_checked_at": j.last_checked_at, "is_snippet": j.is_snippet, "mine": j.owner_user_id is not None,
           "skills": [{"name": k.name, "required": k.required} for k in j.skills],
           "sources": [{"id": x.source_id, "name": ALL[x.source_id].name, "url": x.url, "attribution": ALL[x.source_id].attribution, "homepage": ALL[x.source_id].homepage} for x in j.links],
           "saved": saved, "application_status": app_status, "match": None}
    if m:
        out["match"] = {"score": m.score, "category": m.category, "confidence": m.confidence, "matching_skills": m.matching_skills, "missing_skills": m.missing_skills,
                        "experience_gap": m.experience_gap, "recommendation": m.recommendation, "hidden": m.hidden}
        if full:
            out["match"] |= {"components": m.components, "ai_analysis": m.ai_analysis, "ai_analyzed_at": m.ai_analyzed_at}
    if full:
        out |= {"description": j.description, "education": taxonomy.DEGREES.get(j.education_level or 0), "industries": j.industries}
    return out


def _joined(ctx: Ctx, *extra):
    return (select(Job, JobMatch, SavedJob.job_id.is_not(None), Application.status, *extra)
            .outerjoin(JobMatch, and_(JobMatch.job_id == Job.id, JobMatch.user_id == ctx.uid))
            .outerjoin(SavedJob, and_(SavedJob.job_id == Job.id, SavedJob.user_id == ctx.uid))
            .outerjoin(Application, and_(Application.job_id == Job.id, Application.user_id == ctx.uid)))


def _get(ctx: Ctx, jid: uuid.UUID) -> Job:
    j = ctx.db.get(Job, jid)  # row-level security hides other people's private jobs
    if not j:
        raise HTTPException(404, "This job was not found.")
    return j


def like(s: str) -> str:
    return "%" + s.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"


@router.get("/jobs")
def list_jobs(
    ctx: Ctx = Depends(get_ctx),
    q: str = Query("", max_length=200), title: str = Query("", max_length=200), company: str = Query("", max_length=200), location: str = Query("", max_length=200),
    skills: list[str] = Query([], max_length=15), work_mode: list[Literal["remote", "hybrid", "office"]] = Query([]), source: list[str] = Query([], max_length=20),
    experience: float | None = Query(None, ge=0, le=60, description="My years of experience"), salary: int | None = Query(None, ge=0), currency: str = Query("INR", pattern="^[A-Z]{3}$"),
    min_match: int = Query(0, ge=0, le=100), max_match: int = Query(100, ge=0, le=100), posted_within: int | None = Query(None, ge=1, le=365), saved: bool = False,
    include_closed: bool = False, hidden: bool = False, sort: Literal["match", "newest", "salary"] = "match", page: int = Query(1, ge=1, le=1000), per_page: int = Query(20, ge=1, le=50),
):
    stmt = _joined(ctx)
    if q.strip():
        stmt = stmt.where(or_(Job.search.op("@@")(func.websearch_to_tsquery("simple", q)), Company.name.ilike(like(q.strip()))))
    if title.strip():
        stmt = stmt.where(*[Job.title.ilike(like(w)) for w in title.split()[:8]])
    if company.strip() or q.strip():
        stmt = stmt.join(Company, Company.id == Job.company_id)
    if company.strip():
        stmt = stmt.where(Company.name.ilike(like(company.strip())))
    if location.strip():
        cities, countries = taxonomy.places_in(location)
        code = taxonomy.country_code(location)
        tests = [Job.location.ilike(like(location.strip()))]
        if cities:
            tests.append(Job.cities.overlap(cities))
        elif code or countries:
            tests.append(Job.countries.overlap([code] if code else countries))
        stmt = stmt.where(or_(*tests))
    for name in skills:
        stmt = stmt.where(exists().where(JobSkill.job_id == Job.id, JobSkill.key == taxonomy.canonical(name).key))
    if work_mode:
        stmt = stmt.where(Job.work_mode.in_(work_mode))
    if source:
        stmt = stmt.where(exists().where(JobSourceLink.job_id == Job.id, JobSourceLink.source_id.in_(source)))
    if experience is not None:
        stmt = stmt.where(or_(Job.exp_min.is_(None), Job.exp_min <= experience), or_(Job.exp_max.is_(None), Job.exp_max >= experience))
    if salary:  # only listings that state pay in this currency can be compared
        stmt = stmt.where(Job.salary_currency == currency, func.coalesce(Job.salary_max, Job.salary_min) >= salary)
    if posted_within:
        stmt = stmt.where(func.coalesce(Job.posted_at, Job.first_seen_at) >= datetime.now(UTC) - timedelta(days=posted_within))
    if min_match:
        stmt = stmt.where(JobMatch.score >= min_match)
    if max_match < 100:
        stmt = stmt.where(JobMatch.score <= max_match)
    if saved:
        stmt = stmt.where(SavedJob.job_id.is_not(None))
    elif not include_closed:
        stmt = stmt.where(Job.status != "closed")
    stmt = stmt.where(JobMatch.hidden) if hidden else stmt.where(func.coalesce(JobMatch.hidden, False).is_(False))

    total = ctx.db.scalar(select(func.count()).select_from(stmt.with_only_columns(Job.id).order_by(None).subquery()))
    recent = func.coalesce(Job.posted_at, Job.first_seen_at).desc()
    pay = func.coalesce(Job.salary_max, Job.salary_min)
    order = {"match": [JobMatch.score.desc().nulls_last(), recent], "newest": [recent],
             "salary": [case((Job.salary_currency == currency, 0), else_=1), pay.desc().nulls_last(), recent]}[sort]
    rows = ctx.db.execute(stmt.order_by(*order, Job.id).offset((page - 1) * per_page).limit(per_page)).unique().all()
    return {"total": total, "page": page, "per_page": per_page, "jobs": [job_out(*r) for r in rows]}


@router.get("/jobs/{jid}")
def get_job(jid: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    row = ctx.db.execute(_joined(ctx, Application.id).where(Job.id == jid)).unique().first()
    if not row:
        raise HTTPException(404, "This job was not found.")
    return job_out(*row[:4], full=True) | {"application_id": row[4]}


class ManualJob(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    company: str = Field(min_length=1, max_length=200)
    url: str = Field("", max_length=3000)
    location: str = Field("", max_length=300)
    description: str = Field(min_length=30, max_length=60000)
    salary_text: str = Field("", max_length=150)
    work_mode: Literal["remote", "hybrid", "office"] | None = None

    @field_validator("url")
    @classmethod
    def _url(cls, v):
        if v.strip() and not discovery.safe_url(v):
            raise ValueError("Enter a full web address that starts with https://")
        return v.strip()


@router.post("/jobs", status_code=201)
def add_job(body: ManualJob, ctx: Ctx = Depends(get_ctx)):
    """A listing the person found elsewhere. Only they can see it, and the server never opens its link."""
    limit(f"add-job:{ctx.uid}", 60, 60)
    raw = RawJob(f"{ctx.uid}:{body.url or uuid.uuid4().hex}"[:400], body.title, body.company, body.url, body.description, body.location, work_mode=body.work_mode,
                 salary_text=body.salary_text or None)
    with system_session() as s:
        counts, ids = discovery.store(s, "manual", [raw], owner=ctx.uid)
        s.commit()
    scoring.score_user(ctx.uid, ids)
    return get_job(ids[0], ctx) | {"already_added": counts.new == 0}


@router.delete("/jobs/{jid}", status_code=204)
def remove_job(jid: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    if _get(ctx, jid).owner_user_id != ctx.uid:
        raise HTTPException(403, "You can remove only jobs you added. Hide this one instead.")
    ctx.db.execute(delete(Job).where(Job.id == jid))
    ctx.db.commit()


# --------------------------------------------------------------------------- actions on a job
@router.put("/jobs/{jid}/save", status_code=204)
def save_job(jid: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    j = _get(ctx, jid)
    ctx.db.execute(insert(SavedJob).values(user_id=ctx.uid, job_id=jid).on_conflict_do_nothing())
    ensure_application(ctx, j, "saved")
    ctx.db.commit()


@router.delete("/jobs/{jid}/save", status_code=204)
def unsave_job(jid: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    ctx.db.execute(delete(SavedJob).where(SavedJob.user_id == ctx.uid, SavedJob.job_id == jid))
    # Remove the tracker card too, unless something has been recorded on it.
    a = ctx.db.scalar(select(Application).where(Application.user_id == ctx.uid, Application.job_id == jid, Application.status == "saved"))
    if a and not (a.notes or a.interviews or a.documents or a.recruiter_name or a.deadline):
        ctx.db.execute(delete(Application).where(Application.id == a.id))
    ctx.db.commit()


def ensure_application(ctx: Ctx, j: Job, status: str) -> Application:
    a = ctx.db.scalar(select(Application).where(Application.user_id == ctx.uid, Application.job_id == j.id))
    if a:
        return a
    a = Application(user_id=ctx.uid, job_id=j.id, title=j.title, company=j.company.name, location=j.location, url=j.links[0].url if j.links else None, status=status,
                    deadline=j.deadline.date() if j.deadline and status in ("saved", "interested") else None, position=datetime.now(UTC).timestamp())
    ctx.db.add(a)
    ctx.db.flush()
    ctx.db.add(ApplicationEvent(user_id=ctx.uid, application_id=a.id, text="Saved from job search" if status == "saved" else "Added to the tracker"))
    return a


class Hide(BaseModel):
    hidden: bool


@router.put("/jobs/{jid}/hidden", status_code=204)
def hide_job(jid: uuid.UUID, body: Hide, ctx: Ctx = Depends(get_ctx)):
    r = ctx.db.execute(update(JobMatch).where(JobMatch.user_id == ctx.uid, JobMatch.job_id == jid).values(hidden=body.hidden))
    if not r.rowcount:
        raise HTTPException(409, "Complete your profile first, so jobs can be scored and hidden.")
    ctx.db.commit()


@router.post("/jobs/{jid}/verify")
def verify_job(jid: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    j = _get(ctx, jid)
    if not any(ALL[x.source_id].check_domain for x in j.links):
        raise HTTPException(409, "This source does not allow automatic checks. Open the original listing to see if it is still available.")
    limit(f"verify:{ctx.uid}", 20, 60)
    ctx.db.rollback()
    return {"status": discovery.verify(jid)}


@router.post("/jobs/{jid}/analyse")
def analyse_job(jid: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    limit(f"ai:{ctx.uid}", 60, 60)
    m = scoring.analyse_with_ai(ctx.db, ctx.user, _get(ctx, jid))
    return {"ai_analysis": m.ai_analysis, "ai_analyzed_at": m.ai_analyzed_at}


# --------------------------------------------------------------------------- searching
class SearchIn(BaseModel):
    keywords: str = Field("", max_length=200)
    location: str = Field("", max_length=200)


def _history_out(h: SearchHistory) -> dict:
    return {k: getattr(h, k) for k in ("id", "trigger", "query", "location", "status", "results", "jobs_found", "jobs_new", "created_at", "finished_at")}


@router.post("/search", status_code=202)
def search(body: SearchIn, ctx: Ctx = Depends(get_ctx)):
    prefs = ctx.db.get(SearchPreferences, ctx.uid)
    if body.keywords.strip():
        queries = [discovery.make_query(body.keywords.strip(), body.location.strip(), prefs)]
    else:
        c = scoring.candidate(ctx.db, ctx.uid)
        queries = discovery.queries_from(prefs, c.past_titles if c else [])
        if not queries:
            raise HTTPException(422, "Enter a job title or keyword, or add preferred job titles to your profile.")
    busy = ctx.db.scalar(select(SearchHistory).where(SearchHistory.user_id == ctx.uid, SearchHistory.status == "running", SearchHistory.created_at > datetime.now(UTC) - timedelta(minutes=5)))
    if busy:
        return _history_out(busy)
    limit(f"search:{ctx.uid}", 30, 60)
    ctx.db.rollback()
    hid = discovery.start_search(ctx.uid, queries)
    return _history_out(ctx.db.get(SearchHistory, hid))


@router.get("/search/history")
def search_history(ctx: Ctx = Depends(get_ctx)):
    return [_history_out(h) for h in ctx.db.scalars(select(SearchHistory).where(SearchHistory.user_id == ctx.uid).order_by(SearchHistory.created_at.desc()).limit(20))]


@router.get("/search/{hid}")
def search_status(hid: uuid.UUID, ctx: Ctx = Depends(get_ctx)):
    h = ctx.db.scalar(select(SearchHistory).where(SearchHistory.id == hid, SearchHistory.user_id == ctx.uid))
    if not h:
        raise HTTPException(404, "This search was not found.")
    return _history_out(h)


# --------------------------------------------------------------------------- dashboard
@router.get("/dashboard")
def dashboard(ctx: Ctx = Depends(get_ctx)):
    db, uid = ctx.db, ctx.uid
    prefs = db.get(SearchPreferences, uid)
    tz = zone(prefs.timezone)
    today = datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0)

    def count(*where, of=Job):
        return db.scalar(select(func.count()).select_from(of).where(*where)) or 0

    live = Job.status != "closed"
    bands = dict(db.execute(select(JobMatch.category, func.count()).join(Job, Job.id == JobMatch.job_id).where(JobMatch.user_id == uid, live, ~JobMatch.hidden).group_by(JobMatch.category)).all())
    stages = dict(db.execute(select(Application.status, func.count()).where(Application.user_id == uid).group_by(Application.status)).all())
    day = func.date(func.timezone(prefs.timezone, Job.first_seen_at))
    start = today - timedelta(days=13)
    per_day = dict(db.execute(select(day, func.count()).where(Job.first_seen_at >= start).group_by(day)).all())
    strong_day = dict(db.execute(select(day, func.count()).join(JobMatch, JobMatch.job_id == Job.id).where(JobMatch.user_id == uid, JobMatch.score >= 75, Job.first_seen_at >= start).group_by(day)).all())
    days = [(start + timedelta(days=i)).date() for i in range(14)]
    top = db.execute(_joined(ctx).where(live, JobMatch.score >= 60, ~JobMatch.hidden, or_(Application.status.is_(None), Application.status.in_(["saved", "interested"])))
                     .order_by(JobMatch.score.desc(), func.coalesce(Job.posted_at, Job.first_seen_at).desc()).limit(5)).unique().all()
    nxt = db.execute(select(Interview, Application).join(Application, Application.id == Interview.application_id).where(
        Interview.user_id == uid, Interview.outcome == "scheduled", Interview.scheduled_at > datetime.now(UTC)).order_by(Interview.scheduled_at).limit(4)).all()
    last = db.scalar(select(SearchHistory).where(SearchHistory.user_id == uid).order_by(SearchHistory.created_at.desc()).limit(1))
    from .profile import profile_out
    return {
        "stats": {"jobs": count(live), "new_today": count(live, Job.first_seen_at >= today), "excellent": bands.get("excellent", 0), "strong": bands.get("strong", 0),
                  "saved": count(SavedJob.user_id == uid, of=SavedJob), "applied": sum(stages.get(x, 0) for x in SUBMITTED),
                  "interviews": count(Interview.user_id == uid, Interview.outcome == "scheduled", Interview.scheduled_at > datetime.now(UTC), of=Interview), "rejected": stages.get("rejected", 0)},
        "bands": {k: bands.get(k, 0) for k in ("excellent", "strong", "moderate", "low")}, "stages": stages,
        "per_day": [{"date": d, "jobs": per_day.get(d, 0), "strong": strong_day.get(d, 0)} for d in days],
        "top": [job_out(*r) for r in top],
        "interviews": [{"id": i.id, "application_id": a.id, "title": a.title, "company": a.company, "round_name": i.round_name, "scheduled_at": i.scheduled_at, "mode": i.mode} for i, a in nxt],
        "last_search": _history_out(last) if last else None, "sources_on": len(discovery.enabled_sources()), "completeness": profile_out(ctx)["completeness"],
        "daily_search": {"enabled": prefs.daily_search_enabled, "hour": prefs.daily_search_hour},
    }
