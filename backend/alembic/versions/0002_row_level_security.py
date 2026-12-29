"""row level security and app role grants"""
import re

from alembic import op
from sqlalchemy.engine import make_url

from app.config import get_settings

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

UID = "(SELECT nullif(current_setting('app.user_id', true), '')::uuid)"
SYSTEM = "(SELECT coalesce(current_setting('app.system', true), 'off') = 'on')"
USER_TABLES = [
    "candidate_profiles", "candidate_skills", "resumes", "search_preferences", "search_history", "job_matches",
    "saved_jobs", "applications", "application_events", "application_documents", "interviews", "notifications",
    "assistant_messages",
]
SYSTEM_TABLES = ["user_sessions", "password_resets", "auth_attempts", "app_settings"]
JOB_CHILDREN = ["job_source_links", "job_skills"]


def secure(table: str, using: str, check: str | None = None) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    # FORCE applies the policies to the table owner too, for hosts that give you a single role.
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY {table}_access ON {table} USING ({using}) WITH CHECK ({check or using})")


def upgrade() -> None:
    for t in USER_TABLES:
        secure(t, f"user_id = {UID} OR {SYSTEM}")
    for t in SYSTEM_TABLES:
        secure(t, SYSTEM)
    secure("users", f"id = {UID} OR {SYSTEM}")
    secure("jobs", f"owner_user_id IS NULL OR owner_user_id = {UID} OR {SYSTEM}", f"owner_user_id = {UID} OR {SYSTEM}")
    for t in JOB_CHILDREN:
        # jobs has its own policy, so this only finds jobs the caller may see.
        secure(t, f"{SYSTEM} OR EXISTS (SELECT 1 FROM jobs j WHERE j.id = job_id)", SYSTEM)

    s = get_settings()
    app_role = make_url(s.database_url).username
    owner = make_url(s.migration_database_url or s.database_url).username
    if app_role and app_role != owner:
        if not re.fullmatch(r"[A-Za-z0-9_\-]+", app_role):
            raise ValueError("Unexpected database role name")
        op.execute(f'GRANT USAGE ON SCHEMA public TO "{app_role}"')
        op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "{app_role}"')
        op.execute(f'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO "{app_role}"')
        op.execute(f'ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO "{app_role}"')
        op.execute(f'ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO "{app_role}"')


def downgrade() -> None:
    for t in [*USER_TABLES, *SYSTEM_TABLES, "users", "jobs", *JOB_CHILDREN]:
        op.execute(f"DROP POLICY {t}_access ON {t}")
        op.execute(f"ALTER TABLE {t} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY")
