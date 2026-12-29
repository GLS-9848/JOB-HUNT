from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx

USER_AGENT = "JobHunt/1.0 (personal job search app)"


class SourceError(Exception):
    """The message is shown to people, so it never contains a key or a full URL."""


@dataclass
class Query:
    keywords: str = ""
    location: str = ""
    country: str | None = None  # ISO alpha-2
    remote_ok: bool = True


@dataclass
class RawJob:
    external_id: str
    title: str
    company: str
    url: str
    description: str = ""
    location: str = ""
    is_snippet: bool = False
    logo_url: str | None = None
    work_mode: str | None = None
    employment_type: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    salary_text: str | None = None
    salary_estimated: bool = False
    tags: list[str] = field(default_factory=list)
    posted_at: datetime | None = None
    deadline: datetime | None = None
    board: str | None = None


@dataclass
class Field_:
    key: str
    label: str
    secret: bool = True
    help: str = ""


@dataclass
class SourceInfo:
    """What the settings page needs to explain a source."""
    id: str
    name: str
    access: str  # open | key | boards | none
    homepage: str
    about: str
    docs_url: str | None = None
    setup: list[str] = field(default_factory=list)
    credentials: list[Field_] = field(default_factory=list)
    options: list[Field_] = field(default_factory=list)
    daily_quota: int | None = None
    # Whole-feed sources are fetched on this schedule at most; searches use the stored copy in between.
    min_interval_minutes: int = 0
    is_feed: bool = False
    full_listing: bool = False  # each fetch returns every open job, so a missing one has closed
    check_domain: str | None = None  # listing pages on this domain may be opened to see if a job is still up
    search_url: str | None = None  # for sources that are not connected: their own search page
    attribution: str | None = None


class Source:
    info: SourceInfo

    def __init__(self, credentials: dict | None = None, config: dict | None = None):
        self.credentials, self.config = credentials or {}, config or {}

    def ready(self) -> bool:
        return all(self.credentials.get(f.key) for f in self.info.credentials)

    def fetch(self, http: httpx.Client, q: Query) -> list[RawJob]:
        raise NotImplementedError


def client() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(25, connect=8), headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                        follow_redirects=True)


def get_json(http: httpx.Client, url: str, *, method: str = "GET", not_found: str | None = None, **kw) -> Any:
    try:
        r = http.request(method, url, **kw)
    except httpx.TimeoutException:
        raise SourceError("The source took too long to answer.") from None
    except httpx.HTTPError:
        raise SourceError("Could not connect to the source.") from None
    if r.status_code in (401, 403):
        raise SourceError("The source refused access. Check the API credentials.")
    if r.status_code == 404 and not_found:
        raise SourceError(not_found)
    if r.status_code == 429:
        raise SourceError("The source's request limit was reached. It will be tried again later.")
    if r.status_code >= 400:
        raise SourceError(f"The source returned an error ({r.status_code}).")
    try:
        return r.json()
    except ValueError:
        raise SourceError("The source sent a response this app could not read.") from None


def when(v: Any) -> datetime | None:
    """Reads ISO strings, epoch seconds and epoch milliseconds."""
    if v in (None, "", 0):
        return None
    try:
        if isinstance(v, (int, float)) or str(v).isdigit():
            n = float(v)
            return datetime.fromtimestamp(n / 1000 if n > 1e11 else n, UTC)
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=UTC)
    except (ValueError, OverflowError, OSError):
        return None


def as_list(v: Any) -> list:
    return v if isinstance(v, list) else [v] if v else []
