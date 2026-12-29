"""Creates notifications and sends them by email as each person has chosen."""
import logging
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..db import system_session
from ..models import Application, Interview, Job, JobMatch, Notification, SearchPreferences, User
from . import mailer

log = logging.getLogger(__name__)
TYPES = {"new_jobs": "Newly discovered jobs", "excellent_match": "Jobs with a match of 90% or higher", "deadline": "Application deadlines",
         "interview": "Upcoming interviews", "follow_up": "Application follow-ups"}


def zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def notify(s: Session, prefs: SearchPreferences, type_: str, key: str, title: str, body: str, link: str, urgent: bool = False) -> None:
    """The key makes each event notify once, however often the worker looks."""
    if not prefs.notify.get(type_, True):
        return
    s.execute(insert(Notification).values(
        id=uuid.uuid4(), user_id=prefs.user_id, type=type_, title=title[:300], body=body, link=link, dedupe_key=key[:200], urgent=urgent)
        .on_conflict_do_nothing(constraint="uq_notification_key"))


def after_search(user_id: uuid.UUID, since: datetime) -> None:
    """Called when a daily search finishes: one summary, plus one notice per excellent match."""
    with system_session() as s:
        prefs = s.get(SearchPreferences, user_id)
        rows = s.execute(select(Job, JobMatch).join(JobMatch, JobMatch.job_id == Job.id).where(
            JobMatch.user_id == user_id, Job.first_seen_at >= since, Job.status == "open", ~JobMatch.hidden).order_by(JobMatch.score.desc())).unique().all()
        good = [(j, m) for j, m in rows if m.score >= 60]
        if good:
            top = "; ".join(f"{j.title} at {j.company.name} ({m.score}%)" for j, m in good[:3])
            notify(s, prefs, "new_jobs", f"new:{since.date()}", f"{len(good)} new job{'s' if len(good) != 1 else ''} worth a look", f"Best matches: {top}.", "/matches")
        for j, m in good:
            if m.score >= 90:
                notify(s, prefs, "excellent_match", f"excellent:{j.id}", f"{m.score}% match: {j.title} at {j.company.name}", m.recommendation, f"/jobs/{j.id}", urgent=True)
        s.commit()


def reminders(now: datetime | None = None) -> None:
    now = now or datetime.now(UTC)
    with system_session() as s:
        prefs = {p.user_id: p for p in s.scalars(select(SearchPreferences))}
        rows = s.execute(select(Interview, Application).join(Application, Application.id == Interview.application_id).where(
            Interview.outcome == "scheduled", Interview.scheduled_at > now, Interview.scheduled_at <= now + timedelta(hours=24))).all()
        for i, a in rows:
            p = prefs[i.user_id]
            local = i.scheduled_at.astimezone(zone(p.timezone))
            soon = i.scheduled_at - now <= timedelta(hours=2)
            stamp = int(i.scheduled_at.timestamp())  # a moved interview notifies again
            notify(s, p, "interview", f"interview:{i.id}:{stamp}:{'2h' if soon else '24h'}", f"Interview {'soon' if soon else 'coming up'}: {a.title} at {a.company}",
                   f"{i.round_name} on {local:%d %b at %I:%M %p}. {i.place}".strip(), "/interviews", urgent=True)
        for a in s.scalars(select(Application).where(Application.deadline.is_not(None), Application.status.in_(["interested", "saved"]))):
            p = prefs[a.user_id]
            left = (a.deadline - now.astimezone(zone(p.timezone)).date()).days
            if 0 <= left <= 3:
                when = "today" if left == 0 else "tomorrow" if left == 1 else f"in {left} days"
                notify(s, p, "deadline", f"deadline:{a.id}:{a.deadline}:{'last' if left <= 1 else 'early'}", f"Deadline {when}: {a.title} at {a.company}",
                       "You have not marked this as applied yet.", f"/applications?open={a.id}", urgent=left <= 1)
        for a in s.scalars(select(Application).where(Application.status == "applied")):
            p = prefs[a.user_id]
            due = a.follow_up_on or (a.applied_on + timedelta(days=p.follow_up_days) if a.applied_on else None)
            if due and due <= now.astimezone(zone(p.timezone)).date():
                notify(s, p, "follow_up", f"follow:{a.id}:{due}", f"Follow up with {a.company}", f"You applied for {a.title}{f' on {a.applied_on:%d %b}' if a.applied_on else ''}. A short, polite message can help.",
                       f"/applications?open={a.id}")
        s.commit()


def deliver(now: datetime | None = None) -> None:
    """Instant: everything now. Daily or weekly: urgent items now, the rest in a digest."""
    now = now or datetime.now(UTC)
    ready = mailer.configured()
    with system_session() as s:
        pending = s.scalars(select(Notification.user_id).where(Notification.email_status == "pending").distinct()).all()
        for uid in pending:
            p, u = s.get(SearchPreferences, uid), s.get(User, uid)
            mine = (Notification.user_id == uid) & (Notification.email_status == "pending")
            if not ready or p.email_frequency == "off" or not u.is_active:
                s.execute(update(Notification).where(mine).values(email_status="skipped"))
                s.commit()
                continue
            local = now.astimezone(zone(p.timezone))
            gap = timedelta(days=7) if p.email_frequency == "weekly" else timedelta(hours=20)
            digest = p.email_frequency == "instant" or (local.hour >= p.daily_search_hour and (not p.last_digest_at or now - p.last_digest_at > gap))
            q = select(Notification).where(mine).order_by(Notification.created_at)
            items = s.scalars(q if digest else q.where(Notification.urgent)).all()
            if not items:
                continue
            subject = items[0].title if len(items) == 1 else f"{len(items)} updates on your job search"
            try:
                mailer.send(u.email, subject, [{"title": n.title, "body": n.body, "link": n.link} for n in items])
                status = "sent"
            except mailer.MailError as e:
                log.warning("Email to user %s failed: %s", uid, e)
                # Try again on later runs, then give up after a day.
                status = "failed" if now - items[0].created_at > timedelta(days=1) else "pending"
            for n in items:
                n.email_status = status
            if status == "sent" and digest:
                p.last_digest_at = now
            s.commit()


def unread(s: Session, user_id: uuid.UUID) -> int:
    return s.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == user_id, Notification.read_at.is_(None))) or 0
