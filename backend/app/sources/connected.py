"""Sources with an official API or public feed. One small class each."""
import re

from ..services.taxonomy import country_code, country_name
from .base import Field_, RawJob, Source, SourceError, SourceInfo, as_list, get_json, when


class Adzuna(Source):
    COUNTRIES = "at au be br ca ch de es fr gb in it mx nl nz pl sg us za".split()
    info = SourceInfo(
        "adzuna", "Adzuna", "key", "https://www.adzuna.in",
        "Large job aggregator covering India and 18 other countries. The best general source for Indian city jobs here.",
        docs_url="https://developer.adzuna.com/",
        setup=["Create a free account at developer.adzuna.com.", "Open the Dashboard and find “API Access Details”.",
               "Copy the Application ID and Application Key into the fields here, then select Save and test."],
        credentials=[Field_("app_id", "Application ID", secret=False), Field_("app_key", "Application key")],
        daily_quota=200, attribution="Jobs by Adzuna")

    def fetch(self, http, q):
        cc = (q.country or "in").lower()
        if cc not in self.COUNTRIES:
            raise SourceError(f"Adzuna does not cover {country_name(cc.upper())}.")
        params = {**{k: self.credentials[k] for k in ("app_id", "app_key")}, "results_per_page": 50, "what": q.keywords,
                  "max_days_old": 30, "sort_by": "date", "content-type": "application/json"}
        if q.location and not country_code(q.location):
            params["where"] = q.location
        data = get_json(http, f"https://api.adzuna.com/v1/api/jobs/{cc}/search/1", params=params)
        currency = {"in": "INR", "gb": "GBP", "us": "USD", "au": "AUD", "ca": "CAD", "sg": "SGD", "nz": "NZD", "ch": "CHF", "pl": "PLN",
                    "br": "BRL", "mx": "MXN", "za": "ZAR"}.get(cc, "EUR")
        out = []
        for j in data.get("results", []):
            area = (j.get("location") or {})
            place = area.get("display_name", "")
            top = (area.get("area") or [""])[0]
            out.append(RawJob(
                str(j["id"]), j.get("title", ""), (j.get("company") or {}).get("display_name", ""), j.get("redirect_url", ""),
                j.get("description", ""), ", ".join(dict.fromkeys(x for x in (place, top or country_name(cc.upper())) if x)), is_snippet=True,
                employment_type=(j.get("contract_time") or "").replace("_", " ") or None,
                salary_min=j.get("salary_min"), salary_max=j.get("salary_max"),
                salary_currency=currency if j.get("salary_min") else None,
                salary_estimated=str(j.get("salary_is_predicted")) == "1", posted_at=when(j.get("created"))))
        return out


class Jooble(Source):
    info = SourceInfo(
        "jooble", "Jooble", "key", "https://in.jooble.org",
        "Job search engine with country sites, including India. Free keys allow 100 requests a day.",
        docs_url="https://in.jooble.org/api/about",
        setup=["Open in.jooble.org/api/about and request an API key. Each country has its own site and key.",
               "Jooble sends the key by email.", "Paste it here. Change the site address if your key is for another country."],
        credentials=[Field_("api_key", "API key")],
        options=[Field_("domain", "Jooble site", secret=False, help="For example in.jooble.org for India")],
        daily_quota=90)

    def fetch(self, http, q):
        domain = (self.config.get("domain") or "in.jooble.org").strip().lower()
        if not re.fullmatch(r"([a-z]{2}\.)?jooble\.org", domain):
            raise SourceError("The Jooble site must look like in.jooble.org.")
        data = get_json(http, f"https://{domain}/api/{self.credentials['api_key']}", method="POST",
                        json={"keywords": q.keywords, "location": q.location or (country_name(q.country) if q.country else ""), "page": 1})
        cc = domain.split(".")[0].upper() if domain.count(".") == 2 else None
        return [RawJob(
            str(j.get("id")), j.get("title", ""), j.get("company", ""), j.get("link", ""), j.get("snippet", ""),
            ", ".join(x for x in (j.get("location", ""), country_name(cc) if cc and country_code(cc) else "") if x), is_snippet=True,
            employment_type=j.get("type") or None, salary_text=j.get("salary") or None, posted_at=when(j.get("updated")))
            for j in data.get("jobs", [])]


class Himalayas(Source):
    info = SourceInfo(
        "himalayas", "Himalayas", "open", "https://himalayas.app",
        "Remote jobs worldwide, with the countries each job accepts. Works without a key.",
        docs_url="https://himalayas.app/docs/remote-jobs-api", daily_quota=300, attribution="Data sourced from Himalayas",
        check_domain="himalayas.app")

    def fetch(self, http, q):
        params = {"q": q.keywords, "sort": "recent"}
        if q.country:
            params["country"] = q.country
        out = []
        for page in (1, 2):
            data = get_json(http, "https://himalayas.app/jobs/api/search", params={**params, "page": page})
            jobs = data.get("jobs", [])
            for j in jobs:
                # The API has returned these both as names and as objects.
                places = [x.get("name", "") if isinstance(x, dict) else str(x) for x in as_list(j.get("locationRestrictions"))]
                url = j.get("applicationLink") or j.get("guid", "")
                per = {"hourly": 2080, "monthly": 12, "weekly": 52, "daily": 260}.get(str(j.get("salaryPeriod") or "").lower(), 1)
                lo, hi = j.get("minSalary"), j.get("maxSalary")
                out.append(RawJob(
                    j.get("guid") or url, j.get("title", ""), j.get("companyName", ""), url, j.get("description") or j.get("excerpt", ""),
                    "Remote" + (f" ({', '.join(places[:12])})" if places else " (Worldwide)"), logo_url=j.get("companyLogo"), work_mode="remote",
                    employment_type=j.get("employmentType"), salary_min=lo and lo * per, salary_max=hi and hi * per, salary_currency=j.get("currency"),
                    posted_at=when(j.get("pubDate")), deadline=when(j.get("expiryDate"))))
            if len(jobs) < 20:
                break
        return out


class Remotive(Source):
    info = SourceInfo(
        "remotive", "Remotive", "open", "https://remotive.com",
        "Hand-picked remote jobs. Remotive asks apps to fetch at most four times a day, so results refresh every six hours.",
        docs_url="https://remotive.com/remote-jobs/api", daily_quota=4, min_interval_minutes=360, is_feed=True,
        check_domain="remotive.com", attribution="Source: Remotive")

    def fetch(self, http, q):
        data = get_json(http, "https://remotive.com/api/remote-jobs")
        return [RawJob(
            str(j["id"]), j.get("title", ""), j.get("company_name", ""), j.get("url", ""), j.get("description", ""),
            f"Remote ({j.get('candidate_required_location') or 'Worldwide'})", logo_url=j.get("company_logo") or None, work_mode="remote",
            employment_type=(j.get("job_type") or "").replace("_", " ") or None, salary_text=j.get("salary") or None, tags=as_list(j.get("tags")),
            posted_at=when(j.get("publication_date"))) for j in data.get("jobs", [])]


class Arbeitnow(Source):
    info = SourceInfo(
        "arbeitnow", "Arbeitnow", "open", "https://www.arbeitnow.com",
        "Jobs in Germany and Europe, many with visa sponsorship or remote work. Works without a key.",
        docs_url="https://www.arbeitnow.com/api/job-board-api", daily_quota=24, min_interval_minutes=240, is_feed=True,
        check_domain="www.arbeitnow.com")

    def fetch(self, http, q):
        out = []
        for page in (1, 2, 3):
            data = get_json(http, "https://www.arbeitnow.com/api/job-board-api", params={"page": page})
            for j in data.get("data", []):
                place = j.get("location", "")
                out.append(RawJob(
                    j.get("slug", ""), j.get("title", ""), j.get("company_name", ""), j.get("url", ""), j.get("description", ""),
                    "Remote" + (f" ({place})" if place and place.lower() != "remote" else "") if j.get("remote") else place, work_mode="remote" if j.get("remote") else None,
                    employment_type=", ".join(map(str, as_list(j.get("job_types"))))[:60] or None, tags=as_list(j.get("tags")), posted_at=when(j.get("created_at"))))
            if not data.get("data") or not (data.get("links") or {}).get("next"):
                break
        return out


class Jobicy(Source):
    info = SourceInfo(
        "jobicy", "Jobicy", "open", "https://jobicy.com",
        "Remote jobs worldwide. Jobicy asks apps not to poll often, so results refresh every six hours.",
        docs_url="https://github.com/Jobicy/remote-jobs-api", daily_quota=6, min_interval_minutes=360, is_feed=True,
        check_domain="jobicy.com", attribution="Source: Jobicy")

    def fetch(self, http, q):
        data = get_json(http, "https://jobicy.com/api/jobs", params={"count": 200})
        per = {"hourly": 2080, "monthly": 12, "weekly": 52, "daily": 260}
        out = []
        for j in data.get("jobs", []):
            m = per.get(str(j.get("salaryPeriod") or "").lower(), 1)
            lo, hi = j.get("salaryMin"), j.get("salaryMax")
            out.append(RawJob(
                str(j["id"]), j.get("jobTitle", ""), j.get("companyName", ""), j.get("url", ""), j.get("jobDescription") or j.get("jobExcerpt", ""),
                f"Remote ({j.get('jobGeo') or 'Worldwide'})", logo_url=j.get("companyLogo") or None, work_mode="remote",
                employment_type=", ".join(as_list(j.get("jobType")))[:60] or None, salary_min=lo and float(lo) * m, salary_max=hi and float(hi) * m,
                salary_currency=j.get("salaryCurrency"), posted_at=when(j.get("pubDate")), deadline=when(j.get("expiryDate"))))
        return out


class _Boards(Source):
    """Career pages that companies publish through their hiring system."""

    def boards(self) -> list[str]:
        return [b for b in self.config.get("boards", []) if re.fullmatch(r"[\w.-]{1,100}", b)]

    def ready(self) -> bool:
        return bool(self.boards())

    def fetch_board(self, http, board: str) -> list[RawJob]:
        raise NotImplementedError


def _boards_info(id_, name, url, example, docs):
    return SourceInfo(
        id_, name, "boards", url, f"Reads the public careers page of companies that hire through {name}. You choose the companies.",
        docs_url=docs, setup=[f"Open the careers page of a company you like. If its address looks like {example}, the last part is the board name.",
                              "Add one or more board names here, then select Save and test."],
        daily_quota=400, min_interval_minutes=240, is_feed=True, full_listing=True)


class Greenhouse(_Boards):
    info = _boards_info("greenhouse", "Greenhouse", "https://www.greenhouse.com", "job-boards.greenhouse.io/company", "https://developers.greenhouse.io/job-board.html")

    def fetch_board(self, http, board):
        data = get_json(http, f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", params={"content": "true"},
                        not_found=f"Greenhouse has no board called “{board}”.")
        return [RawJob(
            f"{board}:{j['id']}", j.get("title", ""), j.get("company_name") or board.replace("-", " ").title(), j.get("absolute_url", ""), j.get("content", ""),
            (j.get("location") or {}).get("name", ""), posted_at=when(j.get("first_published") or j.get("updated_at")),
            deadline=when(j.get("application_deadline")), board=board) for j in data.get("jobs", [])]


class Lever(_Boards):
    info = _boards_info("lever", "Lever", "https://www.lever.co", "jobs.lever.co/company", "https://github.com/lever/postings-api")

    def fetch_board(self, http, board):
        data = get_json(http, f"https://api.lever.co/v0/postings/{board}", params={"mode": "json"}, not_found=f"Lever has no board called “{board}”.")
        out = []
        for j in data:
            cat, pay = j.get("categories") or {}, j.get("salaryRange") or {}
            lists = "\n".join(f"{x.get('text', '')}\n{x.get('content', '')}" for x in j.get("lists") or [])
            per = 2080 if "hour" in str(pay.get("interval")) else 12 if "month" in str(pay.get("interval")) else 1
            out.append(RawJob(
                f"{board}:{j['id']}", j.get("text", ""), board.replace("-", " ").title(), j.get("hostedUrl", ""),
                f"{j.get('descriptionPlain') or j.get('description', '')}\n{lists}\n{j.get('additionalPlain') or ''}",
                "; ".join(cat.get("allLocations") or as_list(cat.get("location"))), employment_type=cat.get("commitment"),
                work_mode={"remote": "remote", "hybrid": "hybrid", "on-site": "office", "onsite": "office"}.get(j.get("workplaceType") or ""),
                salary_min=pay.get("min") and pay["min"] * per, salary_max=pay.get("max") and pay["max"] * per, salary_currency=pay.get("currency"),
                posted_at=when(j.get("createdAt")), board=board))
        return out


class Ashby(_Boards):
    info = _boards_info("ashby", "Ashby", "https://www.ashbyhq.com", "jobs.ashbyhq.com/company", "https://developers.ashbyhq.com/docs/public-job-posting-api")

    def fetch_board(self, http, board):
        data = get_json(http, f"https://api.ashbyhq.com/posting-api/job-board/{board}", params={"includeCompensation": "true"},
                        not_found=f"Ashby has no board called “{board}”.")
        out = []
        for j in data.get("jobs", []):
            if j.get("isListed") is False:
                continue
            others = [x.get("location", "") if isinstance(x, dict) else str(x) for x in j.get("secondaryLocations") or []]
            out.append(RawJob(
                f"{board}:{j['id']}", j.get("title", ""), board.replace("-", " ").title(), j.get("jobUrl", ""),
                j.get("descriptionPlain") or j.get("descriptionHtml", ""), "; ".join(x for x in [j.get("location", ""), *others] if x)[:400],
                employment_type=re.sub(r"(?<=[a-z])(?=[A-Z])", " ", j.get("employmentType") or "") or None,
                work_mode={"remote": "remote", "hybrid": "hybrid", "onsite": "office"}.get(str(j.get("workplaceType") or "").lower()) or ("remote" if j.get("isRemote") else None),
                salary_text=(j.get("compensation") or {}).get("scrapeableCompensationSalarySummary"), posted_at=when(j.get("publishedAt")), board=board))
        return out
