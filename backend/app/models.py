import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def pk():
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def fk(target: str, ondelete: str = "CASCADE", **kw):
    return mapped_column(UUID(as_uuid=True), ForeignKey(target, ondelete=ondelete), **kw)


def created():
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def updated():
    return mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


def strings():
    return mapped_column(ARRAY(Text), nullable=False, default=list, server_default=text("'{}'"))


def jsonlist():
    return mapped_column(JSONB, nullable=False, default=list, server_default=text("'[]'"))


def jsondict():
    return mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'"))


class ApplicationStatus(enum.StrEnum):
    interested = "interested"
    saved = "saved"
    applied = "applied"
    assessment = "assessment"
    interview = "interview"
    selected = "selected"
    rejected = "rejected"
    on_hold = "on_hold"


APPLICATION_STATUSES = [s.value for s in ApplicationStatus]
# Statuses that mean an application was actually sent.
SUBMITTED = ["applied", "assessment", "interview", "selected", "rejected", "on_hold"]


def one_of(col: str, values) -> str:
    return f"{col} IN (" + ",".join(f"'{v}'" for v in values) + ")"


# --------------------------------------------------------------------------- accounts
class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(one_of("role", ["user", "admin"]), name="users_role"),)
    id: Mapped[uuid.UUID] = pk()
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(10), nullable=False, default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Null means resume content is never sent to an AI provider.
    ai_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created()
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserSession(Base):
    __tablename__ = "user_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = fk("users.id", nullable=False, index=True)
    user_agent: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = created()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PasswordReset(Base):
    __tablename__ = "password_resets"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = fk("users.id", nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AuthAttempt(Base):
    """Failed sign-ins and other limited actions, counted for rate limiting."""
    __tablename__ = "auth_attempts"
    __table_args__ = (Index("ix_auth_attempts_key_at", "key", "at"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(200), nullable=False)
    at: Mapped[datetime] = created()


# --------------------------------------------------------------------------- candidate
class CandidateProfile(Base):
    __tablename__ = "candidate_profiles"
    __table_args__ = (
        CheckConstraint("experience_years IS NULL OR experience_years BETWEEN 0 AND 60", name="profile_experience"),
        CheckConstraint("notice_period_days IS NULL OR notice_period_days BETWEEN 0 AND 365", name="profile_notice"),
    )
    user_id: Mapped[uuid.UUID] = fk("users.id", primary_key=True)
    full_name: Mapped[str | None] = mapped_column(String(200))
    contact_email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(40))
    location: Mapped[str | None] = mapped_column(String(200))
    links: Mapped[list[str]] = strings()
    headline: Mapped[str | None] = mapped_column(String(300))
    summary: Mapped[str | None] = mapped_column(Text)
    experience_years: Mapped[float | None] = mapped_column(Float)
    education_level: Mapped[int | None] = mapped_column(Integer)  # see taxonomy.DEGREES
    education: Mapped[list] = jsonlist()
    work_history: Mapped[list] = jsonlist()
    projects: Mapped[list] = jsonlist()
    certifications: Mapped[list[str]] = strings()
    industries: Mapped[list[str]] = strings()
    notice_period_days: Mapped[int | None] = mapped_column(Integer)
    available_from: Mapped[date | None] = mapped_column(Date)
    updated_at: Mapped[datetime] = updated()


class CandidateSkill(Base):
    __tablename__ = "candidate_skills"
    __table_args__ = (
        UniqueConstraint("user_id", "key", name="uq_candidate_skill"),
        CheckConstraint(one_of("kind", ["technical", "professional"]), name="candidate_skill_kind"),
    )
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    key: Mapped[str] = mapped_column(String(100), nullable=False)
    kind: Mapped[str] = mapped_column(String(15), nullable=False)
    source: Mapped[str] = mapped_column(String(10), nullable=False, default="manual")


class Resume(Base):
    __tablename__ = "resumes"
    __table_args__ = (
        Index("uq_resume_primary", "user_id", unique=True, postgresql_where=text("is_primary")),
    )
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(64), nullable=False)
    text_encrypted: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    extracted: Mapped[dict] = jsondict()
    analysis: Mapped[dict] = jsondict()
    parsed_by: Mapped[str] = mapped_column(String(10), nullable=False, default="rules")
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = created()


class SearchPreferences(Base):
    __tablename__ = "search_preferences"
    __table_args__ = (
        CheckConstraint("daily_search_hour BETWEEN 0 AND 23", name="pref_hour"),
        CheckConstraint(one_of("email_frequency", ["instant", "daily", "weekly", "off"]), name="pref_frequency"),
    )
    user_id: Mapped[uuid.UUID] = fk("users.id", primary_key=True)
    job_titles: Mapped[list[str]] = strings()
    cities: Mapped[list[str]] = strings()
    countries: Mapped[list[str]] = strings()  # ISO alpha-2
    work_modes: Mapped[list[str]] = strings()  # remote | hybrid | office
    expected_salary: Mapped[int | None] = mapped_column(BigInteger)
    salary_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    match_weights: Mapped[dict] = jsondict()
    daily_search_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    daily_search_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=8)
    timezone: Mapped[str] = mapped_column(String(60), nullable=False, default="Asia/Kolkata")
    last_daily_run: Mapped[date | None] = mapped_column(Date)
    last_digest_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_frequency: Mapped[str] = mapped_column(String(10), nullable=False, default="daily")
    notify: Mapped[dict] = jsondict()  # {notification type: bool}; a missing type counts as on
    follow_up_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    updated_at: Mapped[datetime] = updated()


class SearchHistory(Base):
    __tablename__ = "search_history"
    __table_args__ = (Index("ix_search_history_user_at", "user_id", "created_at"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", nullable=False)
    trigger: Mapped[str] = mapped_column(String(10), nullable=False)  # manual | daily
    query: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    location: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="running")
    results: Mapped[list] = jsonlist()  # one entry per source: status, fetched, new, duplicates, message
    jobs_found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    jobs_new: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# --------------------------------------------------------------------------- jobs
class JobSource(Base):
    __tablename__ = "job_sources"
    id: Mapped[str] = mapped_column(String(30), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    credentials_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary)
    config: Mapped[dict] = jsondict()
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_request_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    quota_date: Mapped[date | None] = mapped_column(Date)
    quota_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    key: Mapped[str] = mapped_column(String(300), nullable=False, unique=True)
    logo_url: Mapped[str | None] = mapped_column(Text)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        # One row per real vacancy. A job a person typed in is theirs alone.
        Index("uq_jobs_fingerprint", "fingerprint", unique=True, postgresql_where=text("owner_user_id IS NULL")),
        Index("uq_jobs_owner_fingerprint", "owner_user_id", "fingerprint", unique=True,
              postgresql_where=text("owner_user_id IS NOT NULL")),
        Index("ix_jobs_status_posted", "status", "posted_at"),
        Index("ix_jobs_first_seen", "first_seen_at"),
        Index("ix_jobs_search", "search", postgresql_using="gin"),
        CheckConstraint(one_of("status", ["open", "closed", "unverified"]), name="jobs_status"),
    )
    id: Mapped[uuid.UUID] = pk()
    owner_user_id: Mapped[uuid.UUID | None] = fk("users.id", index=True)
    company_id: Mapped[uuid.UUID] = fk("companies.id", ondelete="RESTRICT", nullable=False, index=True)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(400), nullable=False)
    title_key: Mapped[str] = mapped_column(String(400), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_snippet: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    location: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    cities: Mapped[list[str]] = strings()
    countries: Mapped[list[str]] = strings()
    work_mode: Mapped[str | None] = mapped_column(String(10))
    employment_type: Mapped[str | None] = mapped_column(String(60))
    salary_min: Mapped[int | None] = mapped_column(BigInteger)  # yearly
    salary_max: Mapped[int | None] = mapped_column(BigInteger)
    salary_currency: Mapped[str | None] = mapped_column(String(3))
    salary_text: Mapped[str | None] = mapped_column(String(200))
    salary_estimated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    exp_min: Mapped[float | None] = mapped_column(Float)
    exp_max: Mapped[float | None] = mapped_column(Float)
    exp_inferred: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    education_level: Mapped[int | None] = mapped_column(Integer)
    industries: Mapped[list[str]] = strings()
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="open")
    first_seen_at: Mapped[datetime] = created()
    last_checked_at: Mapped[datetime] = created()
    search: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed("setweight(to_tsvector('simple', title), 'A') || "
                 "setweight(to_tsvector('simple', left(description, 200000)), 'C')", persisted=True),
        deferred=True,
    )
    company: Mapped[Company] = relationship(lazy="joined")
    links: Mapped[list["JobSourceLink"]] = relationship(lazy="selectin", order_by="JobSourceLink.first_seen_at")
    skills: Mapped[list["JobSkill"]] = relationship(lazy="selectin", cascade="all, delete-orphan")


class JobSourceLink(Base):
    """Every place a vacancy was found, with its original URL."""
    __tablename__ = "job_source_links"
    __table_args__ = (UniqueConstraint("source_id", "external_id", name="uq_job_source_external"),)
    id: Mapped[uuid.UUID] = pk()
    job_id: Mapped[uuid.UUID] = fk("jobs.id", nullable=False, index=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("job_sources.id"), nullable=False)
    external_id: Mapped[str] = mapped_column(String(400), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    board: Mapped[str | None] = mapped_column(String(100))
    first_seen_at: Mapped[datetime] = created()
    last_seen_at: Mapped[datetime] = created()


class JobSkill(Base):
    __tablename__ = "job_skills"
    __table_args__ = (Index("ix_job_skills_key", "key"),)
    job_id: Mapped[uuid.UUID] = fk("jobs.id", primary_key=True)
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    kind: Mapped[str] = mapped_column(String(15), nullable=False)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class JobMatch(Base):
    __tablename__ = "job_matches"
    __table_args__ = (
        Index("ix_job_matches_user_score", "user_id", "score"),
        Index("ix_job_matches_job", "job_id"),
        CheckConstraint("score BETWEEN 0 AND 100", name="match_score"),
    )
    user_id: Mapped[uuid.UUID] = fk("users.id", primary_key=True)
    job_id: Mapped[uuid.UUID] = fk("jobs.id", primary_key=True)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    category: Mapped[str] = mapped_column(String(10), nullable=False)
    confidence: Mapped[str] = mapped_column(String(10), nullable=False)
    components: Mapped[dict] = jsondict()
    matching_skills: Mapped[list[str]] = strings()
    missing_skills: Mapped[list[str]] = strings()
    experience_gap: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    recommendation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ai_analysis: Mapped[dict | None] = mapped_column(JSONB)
    ai_analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hidden: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()


class SavedJob(Base):
    __tablename__ = "saved_jobs"
    user_id: Mapped[uuid.UUID] = fk("users.id", primary_key=True)
    job_id: Mapped[uuid.UUID] = fk("jobs.id", primary_key=True)
    created_at: Mapped[datetime] = created()


# --------------------------------------------------------------------------- applications
class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        Index("ix_applications_user_status", "user_id", "status"),
        Index("uq_application_job", "user_id", "job_id", unique=True, postgresql_where=text("job_id IS NOT NULL")),
        CheckConstraint(one_of("status", APPLICATION_STATUSES), name="application_status"),
    )
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", nullable=False)
    # Title and company are copied so the record survives if the listing is removed.
    job_id: Mapped[uuid.UUID | None] = fk("jobs.id", ondelete="SET NULL")
    title: Mapped[str] = mapped_column(String(400), nullable=False)
    company: Mapped[str] = mapped_column(String(300), nullable=False)
    location: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    url: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="interested")
    position: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    applied_on: Mapped[date | None] = mapped_column(Date)
    deadline: Mapped[date | None] = mapped_column(Date)
    follow_up_on: Mapped[date | None] = mapped_column(Date)
    recruiter_name: Mapped[str | None] = mapped_column(String(200))
    recruiter_email: Mapped[str | None] = mapped_column(String(254))
    recruiter_phone: Mapped[str | None] = mapped_column(String(40))
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    feedback: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = updated()
    interviews: Mapped[list["Interview"]] = relationship(lazy="selectin", order_by="Interview.scheduled_at")
    events: Mapped[list["ApplicationEvent"]] = relationship(lazy="select", order_by="ApplicationEvent.at.desc()")
    documents: Mapped[list["ApplicationDocument"]] = relationship(lazy="selectin")


class ApplicationEvent(Base):
    __tablename__ = "application_events"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", nullable=False)
    application_id: Mapped[uuid.UUID] = fk("applications.id", nullable=False, index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp(), nullable=False)


class ApplicationDocument(Base):
    __tablename__ = "application_documents"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", nullable=False)
    application_id: Mapped[uuid.UUID] = fk("applications.id", nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = created()


class Interview(Base):
    __tablename__ = "interviews"
    __table_args__ = (
        Index("ix_interviews_user_at", "user_id", "scheduled_at"),
        CheckConstraint(one_of("outcome", ["scheduled", "passed", "failed", "cancelled"]), name="interview_outcome"),
    )
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", nullable=False)
    application_id: Mapped[uuid.UUID] = fk("applications.id", nullable=False, index=True)
    round_name: Mapped[str] = mapped_column(String(120), nullable=False)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    mode: Mapped[str] = mapped_column(String(20), nullable=False, default="video")
    place: Mapped[str] = mapped_column(Text, nullable=False, default="")
    interviewer: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    feedback: Mapped[str] = mapped_column(Text, nullable=False, default="")
    outcome: Mapped[str] = mapped_column(String(12), nullable=False, default="scheduled")


# --------------------------------------------------------------------------- messages
class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key", name="uq_notification_key"),
        Index("ix_notifications_user_at", "user_id", "created_at"),
    )
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", nullable=False)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    link: Mapped[str | None] = mapped_column(String(300))
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False)
    urgent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # pending | sent | skipped (email off or not set up) | failed
    email_status: Mapped[str] = mapped_column(String(10), nullable=False, default="pending")
    created_at: Mapped[datetime] = created()


class AssistantMessage(Base):
    __tablename__ = "assistant_messages"
    __table_args__ = (Index("ix_assistant_user_at", "user_id", "created_at"),)
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", nullable=False)
    job_id: Mapped[uuid.UUID | None] = fk("jobs.id", ondelete="CASCADE")
    role: Mapped[str] = mapped_column(String(10), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    warnings: Mapped[list[str]] = strings()
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp(), nullable=False)


class AppSetting(Base):
    """AI and email provider settings. The value is encrypted because it holds keys."""
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value_encrypted: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    updated_at: Mapped[datetime] = updated()


# Tables whose rows belong to one user, for the row-level security migration and its test.
USER_TABLES = [
    "candidate_profiles", "candidate_skills", "resumes", "search_preferences", "search_history", "job_matches",
    "saved_jobs", "applications", "application_events", "application_documents", "interviews", "notifications",
    "assistant_messages",
]
SYSTEM_TABLES = ["user_sessions", "password_resets", "auth_attempts", "app_settings"]
