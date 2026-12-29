"""Background worker: daily searches, reminders, email, and listing checks.

Run one with `python -m app.worker`. Everything it does is driven by what the database says is due,
so a missed hour is caught up, and an advisory lock means a second copy simply waits.
"""
import logging
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, text

from .db import engine, system_session
from .models import AuthAttempt, Job, JobMatch, PasswordReset, SearchHistory, SearchPreferences, User, UserSession
from .services import discovery, notifier, scoring
from .services import llm as ai

log = logging.getLogger("worker")
TICK_SECONDS = 60


def daily_searches(now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    with system_session() as s:
        due = [p.user_id for p in s.scalars(select(SearchPreferences).join(User, User.id == SearchPreferences.user_id).where(
            SearchPreferences.daily_search_enabled, User.is_active))
            if (local := now.astimezone(notifier.zone(p.timezone))).hour >= p.daily_search_hour and p.last_daily_run != local.date()]
    ran = 0
    for uid in due:
        with system_session() as s:
            p = s.get(SearchPreferences, uid)
            if p is None:
                continue
            p.last_daily_run = now.astimezone(notifier.zone(p.timezone)).date()
            c = scoring.candidate(s, uid)
            queries = discovery.queries_from(p, c.past_titles if c else [])
            s.commit()
        if not queries:
            continue  # nothing to look for until titles or a resume are added
        started = datetime.now(UTC)
        discovery.start_search(uid, queries, "daily", wait=True)
        scoring.refresh_advice(uid)
        _ai_top_matches(uid)
        notifier.after_search(uid, started - timedelta(hours=24))
        ran += 1
    return ran


def _ai_top_matches(uid) -> None:
    """Written analysis for the best new matches, up to the administrator's daily number."""
    from .services import settings_store
    most = int(settings_store.ai().get("auto_analyse", 0) or 0)
    if not most:
        return
    from .db import user_session
    with user_session(uid) as s:
        user = s.get(User, uid)
        if not ai.available_to(user):
            return
        ids = s.scalars(select(JobMatch.job_id).join(Job, Job.id == JobMatch.job_id).where(
            JobMatch.user_id == uid, JobMatch.score >= 75, JobMatch.ai_analysis.is_(None), ~JobMatch.hidden, Job.status == "open")
            .order_by(JobMatch.score.desc()).limit(most)).all()
        for jid in ids:
            try:
                scoring.analyse_with_ai(s, user, s.get(Job, jid))
            except ai.AIUnavailable as e:
                log.warning("AI analysis stopped: %s", e)
                return


def cleanup() -> None:
    now = datetime.now(UTC)
    with system_session() as s:
        s.execute(delete(UserSession).where(UserSession.expires_at < now))
        s.execute(delete(PasswordReset).where(PasswordReset.expires_at < now))
        s.execute(delete(AuthAttempt).where(AuthAttempt.at < now - timedelta(days=1)))
        # A search interrupted by a restart would otherwise look busy for ever.
        for h in s.scalars(select(SearchHistory).where(SearchHistory.status == "running", SearchHistory.created_at < now - timedelta(minutes=30))):
            h.status, h.finished_at = "failed", now
        s.commit()


def tick(last_hourly: float) -> float:
    steps = [daily_searches, notifier.reminders, notifier.deliver]
    if hourly := time.monotonic() - last_hourly > 3600:
        steps += [discovery.housekeeping, cleanup]
    for step in steps:
        try:
            step()
        except Exception:
            log.exception("%s failed", step.__name__)
    return time.monotonic() if hourly else last_hourly


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    for name in ("httpx", "httpx2"):
        logging.getLogger(name).setLevel(logging.WARNING)  # request lines would log API keys in URLs
    last_hourly = -1e9
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as lock:
        while not lock.scalar(text("SELECT pg_try_advisory_lock(724002)")):
            time.sleep(30)
        discovery.seed_sources()
        log.info("Worker started")
        while True:
            lock.execute(text("SELECT 1"))  # fails, and restarts the process, if the lock's connection is lost
            last_hourly = tick(last_hourly)
            time.sleep(TICK_SECONDS)


if __name__ == "__main__":
    main()
