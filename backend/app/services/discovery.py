"""Finding jobs: fetch from sources, remove duplicates, store, check availability, and score."""
import hashlib
import logging
import re
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import httpx
from rapidfuzz import fuzz
from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..db import system_session
from ..models import Company, Job, JobSkill, JobSource, JobSourceLink, SearchHistory, SearchPreferences
from ..security import decrypt_json
from ..sources.base import Query, RawJob, Source, SourceError, client
from ..sources.registry import ALL, CONNECTORS
from . import job_text, scoring
from .taxonomy import country_code, fold
from .titles import normalise

log = logging.getLogger(__name__)
STALE_DAYS = 45


def seed_sources() -> None:
    with system_session() as s:
        for info in ALL.values():
            s.execute(insert(JobSource).values(id=info.id, enabled=info.access == "open").on_conflict_do_nothing())
        s.commit()


def load(row: JobSource) -> Source | None:
    cls = CONNECTORS.get(row.id)
    return cls(decrypt_json(row.credentials_encrypted), row.config) if cls else None


# --------------------------------------------------------------------------- storing
_SUFFIX = re.compile(r"\b(pvt|private|ltd|limited|inc|incorporated|llc|llp|gmbh|corp|corporation|co|company|plc|ag|sa|bv|technologies|technology|india|the)\b")


def company_key(name: str) -> str:
    base = re.sub(r"[^a-z0-9 ]", " ", fold(name))
    return (re.sub(r"\s+", " ", _SUFFIX.sub(" ", base)).strip() or base.strip() or "unknown")[:300]


def place_key(mode: str | None, cities: list[str], countries: list[str], location: str) -> str:
    if mode == "remote":
        return "remote"
    if cities:
        return ",".join(sorted(cities)).lower()
    # The first part of an address is the city: "Kompally, Hyderabad" and so on.
    return normalise(re.split(r"[,;(|]", location)[0]) or ",".join(sorted(countries))


def fingerprint(company: str, title_key: str, place: str) -> str:
    return hashlib.sha256(f"{company}|{title_key}|{place}".encode()).hexdigest()


def safe_url(url: str) -> str | None:
    url = (url or "").strip()
    parts = urlsplit(url)
    return url if parts.scheme in ("http", "https") and parts.netloc and len(url) < 4000 else None


def _whole(v) -> int | None:
    try:
        return int(v) if v and 0 < float(v) < 2_000_000_000 else None
    except (TypeError, ValueError):
        return None


@dataclass
class Counts:
    fetched: int = 0
    new: int = 0
    duplicates: int = 0  # already known, from this or another source


def store(s: Session, source_id: str, raws: list[RawJob], owner: uuid.UUID | None = None) -> tuple[Counts, list[uuid.UUID]]:
    """Saves jobs. The same vacancy from two sources becomes one job with two links."""
    counts, ids = Counts(), []
    now = datetime.now(UTC)
    # One writer at a time keeps duplicate detection exact when searches overlap.
    s.execute(text("SELECT pg_advisory_xact_lock(724001)"))
    for r in raws:
        url, title, company = safe_url(r.url), job_text.html_to_text(r.title or "")[:400].strip(), job_text.html_to_text(r.company or "")[:300].strip()
        if not title or not (url or owner):
            continue
        counts.fetched += 1
        company = company or "Company not named"
        external = (r.external_id or url or uuid.uuid4().hex)[:400]
        link = s.scalar(select(JobSourceLink).where(JobSourceLink.source_id == source_id, JobSourceLink.external_id == external))
        if link:
            link.last_seen_at = now
            s.execute(update(Job).where(Job.id == link.job_id).values(last_checked_at=now, status="open"))
            counts.duplicates += 1
            ids.append(link.job_id)
            continue

        desc = job_text.html_to_text(r.description or "")
        location = re.sub(r"\s+", " ", r.location or "").strip()[:400]
        req = job_text.requirements(title, desc, location, [str(t) for t in r.tags], r.work_mode)
        ckey, tkey = company_key(company), normalise(title)[:400]
        place = place_key(req.work_mode, req.cities, req.countries, location)
        fp = fingerprint(ckey, tkey, place)
        co = s.scalar(select(Company).where(Company.key == ckey))
        if co is None:
            co = Company(name=company, key=ckey, logo_url=safe_url(r.logo_url or ""))
            s.add(co)
            s.flush()
        elif not co.logo_url and r.logo_url:
            co.logo_url = safe_url(r.logo_url)

        scope = Job.owner_user_id == owner if owner else Job.owner_user_id.is_(None)
        job = s.scalar(select(Job).where(scope, Job.fingerprint == fp))
        if job is None:  # near-identical titles at the same company and place
            for cand in s.scalars(select(Job).where(scope, Job.company_id == co.id)):
                if place_key(cand.work_mode, cand.cities, cand.countries, cand.location) == place and fuzz.token_sort_ratio(cand.title_key, tkey) >= 95:
                    job = cand
                    break
        if job:
            counts.duplicates += 1
            job.last_checked_at, job.status = now, "open"
            if job.is_snippet and not r.is_snippet and len(desc) > len(job.description):
                _fill(s, job, r, desc, location, req)  # a fuller copy of a job known only by its excerpt
        else:
            counts.new += 1
            job = Job(owner_user_id=owner, company_id=co.id, fingerprint=fp, title=title, title_key=tkey)
            _fill(s, job, r, desc, location, req)
            s.add(job)
            s.flush()
        s.add(JobSourceLink(job_id=job.id, source_id=source_id, external_id=external, url=url or "", board=r.board))
        s.flush()
        ids.append(job.id)
    return counts, list(dict.fromkeys(ids))


def _fill(s: Session, job: Job, r: RawJob, desc: str, location: str, req: job_text.Requirements) -> None:
    lo, hi, cur = _whole(r.salary_min), _whole(r.salary_max), (r.salary_currency or "").upper()[:3] or None
    if not (lo or hi) and r.salary_text:
        lo, hi, cur = job_text.parse_salary(r.salary_text)
    job.description, job.summary, job.is_snippet = desc, job_text.summarise(desc), r.is_snippet
    job.location, job.cities, job.countries, job.work_mode = location, req.cities, req.countries, req.work_mode
    job.employment_type = (r.employment_type or "")[:60] or None
    job.salary_min, job.salary_max, job.salary_currency = lo, hi, cur if lo or hi else None
    job.salary_text, job.salary_estimated = (r.salary_text or "")[:200] or None, r.salary_estimated
    job.exp_min, job.exp_max, job.exp_inferred = req.exp_min, req.exp_max, req.exp_inferred
    job.education_level, job.industries = req.education_level, req.industries
    job.posted_at = r.posted_at if r.posted_at and r.posted_at <= datetime.now(UTC) + timedelta(days=1) else None
    job.deadline, job.last_checked_at, job.status = r.deadline, datetime.now(UTC), "open"
    job.skills = [JobSkill(key=k.key, name=k.name, kind=k.kind, required=need) for k, need in req.skills]


# --------------------------------------------------------------------------- fetching
def _claim(source_id: str, respect_interval: bool = True) -> str | None:
    """Counts one request against the source's limits. Returns a reason if it must not be called now."""
    info = ALL[source_id]
    now = datetime.now(UTC)
    with system_session() as s:
        row = s.scalar(select(JobSource).where(JobSource.id == source_id).with_for_update())
        used = row.quota_used if row.quota_date == now.date() else 0
        if respect_interval and info.min_interval_minutes and row.last_request_at and now - row.last_request_at < timedelta(minutes=info.min_interval_minutes):
            return "fresh"
        if info.daily_quota and used >= info.daily_quota:
            return "quota"
        row.quota_date, row.quota_used, row.last_request_at = now.date(), used + 1, now
        s.commit()
    return None


def fetch_source(source_id: str, q: Query, *, force: bool = False) -> dict:
    """Runs one source and returns a result line for the search history."""
    info = ALL[source_id]
    out = {"source": source_id, "name": info.name, "status": "ok", "fetched": 0, "new": 0, "duplicates": 0, "message": ""}
    with system_session() as s:
        row = s.get(JobSource, source_id)
        src = load(row)
    if not src or not src.ready():
        return out | {"status": "error", "message": "Not set up."}
    problem, raws, seen_boards = None, [], []
    try:
        with client() as http:
            if info.access == "boards":
                claimed = _claim(source_id, not force)
                if claimed:
                    return out | _limited(claimed)
                for board in src.boards():
                    try:
                        raws += src.fetch_board(http, board)
                        seen_boards.append(board)
                    except SourceError as e:
                        problem = str(e)
                if problem and not seen_boards:
                    raise SourceError(problem)
            else:
                claimed = _claim(source_id, not force)
                if claimed:
                    return out | _limited(claimed)
                raws = src.fetch(http, q)
    except SourceError as e:
        problem = str(e)
        out |= {"status": "error", "message": problem}
    except Exception:
        log.exception("Source %s failed", source_id)
        problem = "The source sent data in an unexpected format."
        out |= {"status": "error", "message": problem}

    with system_session() as s:
        now = datetime.now(UTC)
        if out["status"] == "ok":
            counts, ids = store(s, source_id, raws)
            if info.full_listing and raws:
                _close_missing(s, source_id, now, seen_boards)
            out |= {"fetched": counts.fetched, "new": counts.new, "duplicates": counts.duplicates, "ids": ids, "message": problem or ""}
        row = s.get(JobSource, source_id)
        if out["status"] == "ok":
            row.last_success_at = now
        row.last_error, row.last_error_at = problem, now if problem else None
        s.commit()
    return out


def _limited(reason: str) -> dict:
    return {"status": "cached", "message": "Fetched recently, so stored results were used."} if reason == "fresh" else \
        {"status": "limited", "message": "Today's request limit for this source is used up."}


def _close_missing(s: Session, source_id: str, now: datetime, boards: list[str]) -> None:
    """A complete listing no longer contains these jobs, and no other source still shows them."""
    fresh = now - timedelta(minutes=10)
    q = select(JobSourceLink.job_id).where(JobSourceLink.source_id == source_id, JobSourceLink.last_seen_at < fresh)
    if boards:
        q = q.where(JobSourceLink.board.in_(boards))
    elsewhere = select(JobSourceLink.job_id).where(JobSourceLink.last_seen_at >= now - timedelta(days=3), JobSourceLink.source_id != source_id)
    s.execute(update(Job).where(Job.id.in_(q), Job.id.not_in(elsewhere), Job.status != "closed").values(status="closed", last_checked_at=now)
              .execution_options(synchronize_session=False))


# --------------------------------------------------------------------------- searches
def enabled_sources() -> list[str]:
    with system_session() as s:
        rows = s.scalars(select(JobSource).where(JobSource.enabled)).all()
        return [r.id for r in rows if (src := load(r)) and src.ready()]


def run_search(history_id: uuid.UUID, user_id: uuid.UUID, queries: list[Query]) -> dict:
    """Runs every query against every enabled source. Used by manual and daily searches."""
    try:
        sources = enabled_sources()
        tasks = [(sid, q) for sid in sources for q in ([queries[0]] if ALL[sid].is_feed else queries)]
        with ThreadPoolExecutor(6) as pool:
            lines = list(pool.map(lambda t: fetch_source(*t), tasks))
        rank = ["error", "limited", "cached", "ok"]
        merged: dict[str, dict] = {}
        all_ids: set[uuid.UUID] = set()
        for line in lines:  # a source may have run several queries; show it once
            all_ids |= set(line.pop("ids", []))
            m = merged.setdefault(line["source"], line)
            if m is not line:
                for k in ("fetched", "new", "duplicates"):
                    m[k] += line[k]
                if rank.index(line["status"]) > rank.index(m["status"]):
                    m["status"], m["message"] = line["status"], line["message"]
        results = list(merged.values())
        scoring.score_user(user_id)
        ok = any(r["status"] in ("ok", "cached") for r in results)
        done = {"status": "done" if ok else "failed", "results": results, "jobs_found": len(all_ids), "jobs_new": sum(r["new"] for r in results)}
    except Exception:
        log.exception("Search failed")
        done = {"status": "failed", "results": [], "jobs_found": 0, "jobs_new": 0}
    with system_session() as s:
        s.execute(update(SearchHistory).where(SearchHistory.id == history_id).values(**done, finished_at=datetime.now(UTC)))
        s.commit()
    return done


def start_search(user_id: uuid.UUID, queries: list[Query], trigger: str = "manual", wait: bool = False) -> uuid.UUID:
    with system_session() as s:
        h = SearchHistory(user_id=user_id, trigger=trigger, query=", ".join(dict.fromkeys(q.keywords for q in queries if q.keywords))[:300],
                          location=", ".join(dict.fromkeys(q.location for q in queries if q.location))[:200])
        s.add(h)
        s.commit()
        hid = h.id
    if wait:
        run_search(hid, user_id, queries)
    else:
        threading.Thread(target=run_search, args=(hid, user_id, queries), daemon=True).start()
    return hid


def queries_from(p: SearchPreferences, fallback_titles: list[str], most: int = 6) -> list[Query]:
    """What the daily search looks for: preferred titles in preferred places, within request limits."""
    titles = (p.job_titles or fallback_titles)[:3]
    places: list[tuple[str, str | None]] = [(c, _country_of(c, p.countries)) for c in p.cities[:3]]
    if not places:
        places = [("", c) for c in p.countries[:2]] or [("", None)]
    return [Query(t, loc, cc) for t in titles for loc, cc in places][:most]


def _country_of(city: str, countries: list[str]) -> str | None:
    from .taxonomy import CITIES
    return CITIES[city][0] if city in CITIES else (countries[0] if countries else None)


def make_query(keywords: str, location: str, prefs: SearchPreferences) -> Query:
    from .taxonomy import places_in
    cc = country_code(location) if location else None
    found = places_in(location)[1] if location else []
    return Query(keywords, location, cc or (found[0] if found else (prefs.countries[0] if prefs.countries else None)))


# --------------------------------------------------------------------------- availability
def verify(job_id: uuid.UUID) -> str:
    """Opens the listing on its own site when that source allows it. Returns the job's status."""
    with system_session() as s:
        job = s.get(Job, job_id)
        checks = [(l.url, ALL[l.source_id].check_domain) for l in job.links if ALL[l.source_id].check_domain]
        status = None
        with client() as http:
            for url, domain in checks:
                if urlsplit(url).hostname != domain:
                    continue
                try:
                    code = http.get(url, headers={"Accept": "text/html"}, follow_redirects=False).status_code
                except httpx.HTTPError:
                    continue
                if code == 200:
                    status = "open"
                    break
                if code in (404, 410):
                    status = "closed"
        if status:
            job.status, job.last_checked_at = status, datetime.now(UTC)
        elif job.status == "open" and job.last_checked_at < datetime.now(UTC) - timedelta(days=14):
            job.status = "unverified"
        s.commit()
        return job.status


def housekeeping(batch: int = 25) -> None:
    now = datetime.now(UTC)
    with system_session() as s:
        s.execute(update(Job).where(Job.deadline < now, Job.status != "closed", Job.owner_user_id.is_(None)).values(status="closed"))
        # Search-only sources cannot confirm that a job is gone, so say so instead of guessing.
        s.execute(update(Job).where(Job.last_checked_at < now - timedelta(days=14), Job.status == "open", Job.owner_user_id.is_(None)).values(status="unverified"))
        s.execute(update(Job).where(Job.last_checked_at < now - timedelta(days=STALE_DAYS), Job.status == "unverified").values(status="closed"))
        checkable = [k for k, i in ALL.items() if i.check_domain]
        due = s.scalars(select(Job.id).join(JobSourceLink).where(
            JobSourceLink.source_id.in_(checkable), Job.status.in_(["open", "unverified"]), Job.last_checked_at < now - timedelta(days=5))
            .order_by(Job.last_checked_at).limit(batch)).unique().all()
        s.commit()
    for job_id in due:
        verify(job_id)
