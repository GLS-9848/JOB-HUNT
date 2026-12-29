"""Turns a raw job description into the structured requirements the matcher uses."""
import html
import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup

from . import taxonomy as tx
from .titles import families, seniority_years

_BLOCK = ["p", "div", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "ul", "ol"]


def html_to_text(raw: str, _depth: int = 0) -> str:
    """Plain text only. The app never renders markup that came from a job board."""
    if "&lt;" in raw and "<" not in raw:
        raw = html.unescape(raw)
    if "<" in raw or "&" in raw:
        soup = BeautifulSoup(raw, "html.parser")
        for t in soup(["script", "style"]):
            t.decompose()
        for li in soup("li"):
            li.insert(0, "- ")
        for t in soup(_BLOCK):
            t.append("\n")
        raw = soup.get_text()
    if _depth < 2 and re.search(r"</?(p|div|ul|li|br|strong|span|h\d)\b[^<>]*>", raw):
        return html_to_text(raw, _depth + 1)  # some feeds escape their markup twice
    raw = raw.replace("\xa0", " ").replace("\x00", "")
    raw = re.sub(r"[ \t]+", " ", raw)
    raw = re.sub(r"-\s*\n+\s*", "- ", raw)
    return re.sub(r"\n\s*\n\s*(\n\s*)*", "\n\n", raw).strip()


_ABOUT_US = re.compile(r"^\W*(about (us|the company|[A-Z]\w+)|who we are|our (company|mission|story)|benefits|what we offer|perks|equal opportunity)", re.I)


_THE_ROLE = re.compile(r"^\W*(an? )?(role|job|position)? ?(overview|summary|purpose|description)|^\W*(about )?(the|this|your) (role|job|position|opportunity)|"
                       r"^\W*(what you('ll| will)|responsibilities|key responsibilities)", re.I)


def summarise(text: str, limit: int = 280) -> str:
    """First sentences that describe the work, skipping company boilerplate where it is labelled."""
    skip, picked = False, []
    paras = [p.strip() for p in text.split("\n") if p.strip()]
    start = next((i for i, p in enumerate(paras[:-1]) if len(p) < 70 and _THE_ROLE.search(p)), 0)
    for para in paras[start:]:
        heading = len(para) < 70 and not para.endswith(".")
        if heading:
            skip = bool(_ABOUT_US.search(para))
            continue
        if not skip:
            picked.append(para.lstrip("-• "))
        if sum(map(len, picked)) > limit:
            break
    s = " ".join(picked) or re.sub(r"\s+", " ", text)
    return s if len(s) <= limit else s[:limit].rsplit(" ", 1)[0].rstrip(",.;:") + "…"


_NUM = r"(\d{1,2}(?:\.\d)?)"
_YRS = r"\s*\+?\s*(?:years?|yrs?)\b"
_EXP_RANGE = re.compile(_NUM + r"\s*(?:-|–|—|to)\s*" + _NUM + _YRS, re.I)
_EXP_MIN = re.compile(_NUM + r"\s*\+?\s*(?:or more\s*)?(?:years?|yrs?)\b", re.I)
_EXP_CONTEXT = re.compile(r"experience|exp\b|background|working (with|in|as)|hands[- ]on|track record|expertise", re.I)
_EXP_NOT = re.compile(r"(founded|history|anniversary|for (over|more than|the past)|in business|we have|our (company|team)|years old|years ago|\bage\b|duration|warranty|over the (last|past|next)\b)", re.I)
_FRESHER = re.compile(r"\b(freshers?|no (prior )?experience (is )?(required|needed|necessary)|0\s*-\s*1 years?|entry[- ]level)\b", re.I)


def _line_around(text: str, start: int, end: int) -> str:
    a = max(text.rfind("\n", 0, start) + 1, start - 90)
    b = text.find("\n", end)
    return text[a: min(b if b != -1 else len(text), end + 90)]


def experience_required(text: str) -> tuple[float | None, float | None]:
    mins, maxs, spans = [], [], []
    for m in _EXP_RANGE.finditer(text):
        lo, hi = float(m[1]), float(m[2])
        near = _line_around(text, *m.span())
        if lo < hi <= 40 and _EXP_CONTEXT.search(near) and not _EXP_NOT.search(near):
            mins.append(lo), maxs.append(hi), spans.append(m.span())
    if mins:  # the first range is normally the headline requirement
        return mins[0], maxs[0]
    for m in _EXP_MIN.finditer(text):
        near = _line_around(text, *m.span())
        if 0 < float(m[1]) <= 25 and _EXP_CONTEXT.search(near) and not _EXP_NOT.search(near):
            mins.append(float(m[1]))
    if mins:
        return max(mins[:4]), None
    if _FRESHER.search(text):
        return 0, 1
    return None, None


_REMOTE = re.compile(r"\b(fully remote|100% remote|remote[- ]first|work from (home|anywhere)|wfh|remote)\b", re.I)
_HYBRID = re.compile(r"\bhybrid\b", re.I)
_NOT_REMOTE = re.compile(r"\b(no remote|not (a )?remote|remote (work )?is not|on[- ]?site only|not eligible for remote)\b", re.I)


def work_mode(location: str, title: str, text: str, hint: str | None = None) -> str | None:
    if hint in ("remote", "hybrid", "office"):
        return hint
    head = f"{location} {title}"
    if _HYBRID.search(head):
        return "hybrid"
    if _REMOTE.search(head):
        return "remote"
    if re.search(r"\bhybrid (work|model|role|position|working|schedule|setup|office)|(work|location|job) (mode|type|model)?\W{0,3}hybrid", text, re.I):
        return "hybrid"
    if _NOT_REMOTE.search(text) or re.search(r"\b(work from office|wfo|on[- ]?site|in[- ]office)\b", text, re.I):
        return "office"
    if re.search(r"\b(fully remote|100% remote|remote[- ]first|work from anywhere|this is a remote|remote (role|position|job|opportunity))\b", text, re.I):
        return "remote"
    return "office" if location.strip() else None


_CUR = {"₹": "INR", "rs": "INR", "rs.": "INR", "inr": "INR", "$": "USD", "usd": "USD", "us$": "USD", "€": "EUR", "eur": "EUR", "£": "GBP", "gbp": "GBP",
        "cad": "CAD", "c$": "CAD", "aud": "AUD", "a$": "AUD", "sgd": "SGD", "s$": "SGD", "aed": "AED"}
_MONEY = re.compile(r"(₹|US\$|C\$|A\$|S\$|\$|€|£|\bRs\.?|\bINR|\bUSD|\bEUR|\bGBP|\bCAD|\bAUD|\bSGD|\bAED)?\s*(\d[\d,.]*)\s*(k|lpa|lakhs?|lacs?|l\b|cr(?:ore)?s?)?", re.I)
PER_YEAR = {"year": 1, "yearly": 1, "annual": 1, "annually": 1, "month": 12, "monthly": 12, "week": 52, "weekly": 52, "day": 260, "daily": 260,
            "hour": 2080, "hourly": 2080}


def parse_salary(s: str | None) -> tuple[int | None, int | None, str | None]:
    """Reads '₹12-18 LPA', '$80k - $120k' or '€3,000 per month' as a yearly range."""
    if not s:
        return None, None, None
    period = next((f for w, f in PER_YEAR.items() if re.search(rf"\b{w}\b", s, re.I)), 1)
    cur, vals, units = None, [], []
    for sym, num, unit in _MONEY.findall(s):
        num = num.rstrip(".,")
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", num):
            num = num.replace(".", "")
        try:
            v = float(num.replace(",", ""))
        except ValueError:
            continue
        cur = cur or _CUR.get(sym.strip().lower())
        vals.append(v), units.append(unit.lower())
    unit = next((u for u in reversed(units) if u), "")
    out = []
    for v, u in zip(vals, units, strict=False):
        u = u or (unit if v < 1000 else "")
        mult = 1000 if u == "k" else 1e5 if u.startswith("l") else 1e7 if u.startswith("cr") else 1
        if mult >= 1e5:
            cur = cur or "INR"
        out.append(int(v * mult * (1 if mult >= 1e5 else period)))
    out = [v for v in out if 1000 <= v <= 2_000_000_000][:2]
    if not out or not cur:
        return None, None, None
    return min(out), max(out) if len(out) > 1 else None, cur


_OPTIONAL = re.compile(r"(nice[- ]to[- ]have|good[- ]to[- ]have|preferred|bonus|desirable|desired|optional|a plus|an advantage|added advantage|plus points|brownie)", re.I)
_REQUIRED = re.compile(r"(must[- ]have|required|requirements|mandatory|essential|minimum qualifications|basic qualifications|responsibilities|you will|what you('ll| will))", re.I)
_BOILER = re.compile(r"^\W*(benefits|perks|what we offer|why join|equal opportunity|about (us|the company))", re.I)


def split_sections(text: str) -> tuple[str, str]:
    """(required text, optional text). A heading switches the mode; an inline phrase affects its line."""
    req, opt, mode = [], [], "req"
    for line in text.split("\n"):
        s = line.strip()
        if not s:
            continue
        if len(s) < 80 and not s.startswith("-"):
            if _BOILER.search(s):
                mode = "skip"
            elif _OPTIONAL.search(s):
                mode = "opt"
            elif _REQUIRED.search(s) or s.endswith(":"):
                mode = "req"
            elif mode == "skip" and len(s) < 50 and not s.endswith("."):
                mode = "req"
        if mode == "skip":
            continue
        for sentence in re.split(r"(?<=[.;])\s+(?=[A-Z])", s):
            (opt if mode == "opt" or _OPTIONAL.search(sentence) else req).append(sentence)
    return "\n".join(req), "\n".join(opt)


@dataclass
class Requirements:
    skills: list[tuple[tx.Skill, bool]] = field(default_factory=list)
    exp_min: float | None = None
    exp_max: float | None = None
    exp_inferred: bool = False
    education_level: int | None = None
    industries: list[str] = field(default_factory=list)
    work_mode: str | None = None
    cities: list[str] = field(default_factory=list)
    countries: list[str] = field(default_factory=list)


SOFT = {"communication", "collaboration", "time management", "problem solving", "critical thinking", "presentation", "team leadership", "mentoring", "negotiation", "onboarding"}
_TECH_FAMILIES = {"software", "data science", "data engineering", "data analytics", "devops", "testing", "mobile", "security"}
_USEFUL_IN_TECH = {"agile", "scrum", "kanban", "project management", "product management", "stakeholder management", "team leadership", "mentoring", "business analysis",
                   "requirements gathering", "technical support", "itil", "technical writing", "ui design", "ux design"}


def _drop_boilerplate(found: dict[str, int], in_title: dict[str, int]) -> tuple[dict[str, int], dict[str, int]]:
    """Splits skills into (technical ones and those named in the title, work-style ones worth showing as optional)."""
    main = {k: v for k, v in found.items() if tx.SKILLS[k].kind == "technical" or k in in_title}
    return main, {k: v for k, v in found.items() if k not in main and k in _USEFUL_IN_TECH}


def requirements(title: str, description: str, location: str, tags: list[str] = (), mode_hint: str | None = None) -> Requirements:
    req_text, opt_text = split_sections(description)
    required = tx.find_skills(f"{title}\n{req_text}")
    optional = tx.find_skills(opt_text)
    for t in tags:
        c = tx.canonical(t)
        if c.key in tx.SKILLS:
            required.setdefault(c.key, 0)
    in_title = tx.find_skills(title)
    if families(title) & _TECH_FAMILIES:
        # Words such as "recruitment" or "compliance" in an engineering listing describe the company, not the job.
        required, extra = _drop_boilerplate(required, in_title)
        optional = _drop_boilerplate(optional, in_title)[0] | extra
    else:
        for k in [k for k in required if tx.SKILLS[k].kind == "professional" and k not in in_title and (k in SOFT or len(tx.skill_count(k, req_text)) < 2)]:
            optional[k] = required.pop(k)
    skills = [(tx.SKILLS[k], True) for k in sorted(required, key=required.get)]
    skills += [(tx.SKILLS[k], False) for k in sorted(optional, key=optional.get) if k not in required]

    lo, hi = experience_required(description)
    inferred = False
    if lo is None and (rng := seniority_years(title)):
        (lo, hi), inferred = rng, True

    # Several degrees named together mean the lowest one is enough. Optional ones do not count.
    levels = tx.degrees_in(req_text)
    cities, countries = tx.places_in(location)
    return Requirements(
        skills=skills[:40], exp_min=lo, exp_max=hi, exp_inferred=inferred,
        education_level=min(levels) if levels else None,
        industries=tx.industries_in(description), work_mode=work_mode(location, title, description, mode_hint),
        cities=cities, countries=countries)
