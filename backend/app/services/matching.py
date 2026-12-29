"""The Job Match Score.

Each part is scored 0-100 and combined with the weights below, which every person can change.
The arithmetic is deterministic, so the same resume and job always give the same score and every
point can be explained. An AI provider, when connected, adds a written analysis on top; it never
sets the number.
"""
from collections.abc import Iterable
from dataclasses import dataclass, field

from . import taxonomy as tx
from .titles import similarity

DEFAULT_WEIGHTS = {"skills": 35, "experience": 25, "role": 15, "education": 10, "location": 10, "industry": 5}
LABELS = {"skills": "Technical skills", "experience": "Experience", "role": "Job role", "education": "Education",
          "location": "Location and work preference", "industry": "Industry experience"}
TITLE_WEIGHT = 2.5  # a skill named in the job title is the heart of the job
PREFERRED_WEIGHT = 0.4  # a "nice to have" skill counts less than a required one


@dataclass
class Candidate:
    skills: dict[str, str]  # key -> name
    experience_years: float | None = None
    education_level: int | None = None
    titles: list[str] = field(default_factory=list)       # what they want
    past_titles: list[str] = field(default_factory=list)  # what they have done
    industries: list[str] = field(default_factory=list)
    cities: list[str] = field(default_factory=list)
    countries: list[str] = field(default_factory=list)
    work_modes: list[str] = field(default_factory=list)

    def __post_init__(self):
        self.expanded = tx.expand(self.skills)


@dataclass
class JobFacts:
    title: str
    text: str
    skills: list[tuple[str, str, bool]]  # key, name, required
    exp_min: float | None = None
    exp_max: float | None = None
    exp_inferred: bool = False
    education_level: int | None = None
    industries: list[str] = field(default_factory=list)
    cities: list[str] = field(default_factory=list)
    countries: list[str] = field(default_factory=list)
    work_mode: str | None = None
    is_snippet: bool = False
    location: str = ""


@dataclass
class Result:
    score: int
    category: str
    confidence: str
    components: dict
    matching: list[str]
    missing: list[str]
    experience_gap: float
    recommendation: str


def category(score: int) -> str:
    return "excellent" if score >= 90 else "strong" if score >= 75 else "moderate" if score >= 60 else "low"


def years(n: float) -> str:
    return f"{n:g} year" + ("" if n == 1 else "s")


def join(items: Iterable[str], most: int = 4) -> str:
    items = list(items)
    extra = len(items) - most
    items = items[:most] + ([f"{extra} more"] if extra > 0 else [])
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def _skills(c: Candidate, j: JobFacts):
    need = list(j.skills)
    known = {k for k, _, _ in need}
    # Skills outside the built-in list still count when the job names them.
    folded = j.text.lower()
    for k, name in c.skills.items():
        if k not in known and k not in tx.SKILLS and tx.mentions(folded, name):
            need.append((k, name, True))
    if not need:
        return 50, "The listing does not name specific skills, so this part is neutral.", [], [], False
    got = [(n, r) for k, n, r in need if k in c.expanded]
    miss = [(n, r) for k, n, r in need if k not in c.expanded]
    headline = {tx.SKILLS[k].name for k in tx.find_skills(j.title)}

    def w(xs):
        return sum((TITLE_WEIGHT if n in headline else 1) if r else PREFERRED_WEIGHT for n, r in xs)

    score = round(100 * w(got) / (w(got) + w(miss)))
    req_missing = [n for n, r in miss if r]
    why = f"You have {len(got)} of the {len(need)} skills named."
    if req_missing:
        why += f" Missing: {join(req_missing)}."
    return score, why, [n for n, _ in got], req_missing + [n for n, r in miss if not r], len(need) >= 3


def _experience(c: Candidate, j: JobFacts):
    if c.experience_years is None:
        return 50, "Add your total experience to your profile to score this part.", 0.0, False
    y = c.experience_years
    if j.exp_min is None and j.exp_max is None:
        return 75, "The listing does not state how much experience is needed.", 0.0, False
    lo, hi = j.exp_min or 0, j.exp_max
    asks = f"{lo:g} to {hi:g} years" if hi else f"{years(lo)} or more"
    source = f"The job title suggests {asks}" if j.exp_inferred else f"The job asks for {asks}"
    if y < lo:
        gap = round(lo - y, 1)
        return max(0, round(100 * (1 - 1.2 * gap / lo))), f"{source} and you have {years(y)}, a gap of {years(gap)}.", gap, not j.exp_inferred
    if hi and y > hi + 2:
        return max(40, round(100 - 12 * (y - hi - 2))), f"{source} and you have {years(y)}, so you may be seen as overqualified.", 0.0, not j.exp_inferred
    return 100, f"{source} and you have {years(y)}.", 0.0, not j.exp_inferred


def _role(c: Candidate, j: JobFacts):
    wanted = max(((similarity(t, j.title), t) for t in c.titles), default=(0, ""))
    past = max(((similarity(t, j.title), t) for t in c.past_titles), default=(0, ""))
    if not c.titles and not c.past_titles:
        return 50, "Add preferred job titles to score this part.", False
    # A past job shows fit, but a title you asked for shows it better.
    score, title = max(wanted, (round(past[0] * (0.9 if c.titles else 1)), past[1]))
    if score >= 80:
        why = f"Close to “{title}”."
    elif score >= 50:
        why = f"Related to “{title}”, but not the same role."
    else:
        why = "Different from the roles you want and have held."
    return score, why, True


def _education(c: Candidate, j: JobFacts):
    if not j.education_level:
        return 100, "The listing does not ask for a specific qualification."
    need = tx.DEGREES[j.education_level]
    if not c.education_level:
        return 50, f"Asks for a {need.lower()} or equivalent. Add your education to score this part."
    have = tx.DEGREES[c.education_level]
    if c.education_level >= j.education_level:
        return 100, f"Asks for a {need.lower()} or equivalent; you have a {have.lower()}."
    short = j.education_level - c.education_level
    return max(0, 100 - 45 * short), f"Asks for a {need.lower()}; your highest qualification is a {have.lower()}."


def _location(c: Candidate, j: JobFacts):
    home = set(c.countries) | {tx.CITIES[x][0] for x in c.cities if x in tx.CITIES}
    wants, notes = set(c.work_modes), []
    if j.work_mode == "remote":
        if j.countries and home and not home & set(j.countries):
            where = join([tx.country_name(x) for x in j.countries], 3)
            return 10, f"Remote, but open only to people in {where}."
        score, note = 100, "Remote, and open to your location." if j.countries else "Remote."
    elif not (c.cities or home):
        score, note = 60, "Add preferred cities or countries to score this part."
    elif set(c.cities) & set(j.cities) and (home & set(j.countries)):
        score, note = 100, f"In {join([x for x in j.cities if x in c.cities])}, one of your preferred cities."
    elif not j.cities and not j.countries:
        # A place outside the built-in list. Compare it with what the person typed.
        if any(x.lower() in j.location.lower() for x in c.cities):
            score, note = 100, f"In {j.location}, one of your preferred cities."
        elif j.location:
            score, note = 20, f"{j.location} does not match your preferred places."
        else:
            score, note = 50, "The listing does not give a location."
    elif home & set(j.countries):
        if c.cities:
            score, note = 45, "In your country, but not in a preferred city."
        else:
            score, note = 100, "In one of your preferred countries."
    else:
        score, note = 5, "Outside your preferred locations."
    notes.append(note)
    if wants and j.work_mode and j.work_mode not in wants:
        score = max(0, score - 40)
        label = {"office": "Office-based", "hybrid": "Hybrid", "remote": "Remote"}[j.work_mode]
        notes.append(f"{label} work is not one of your preferences.")
    return score, " ".join(notes)


def _industry(c: Candidate, j: JobFacts):
    if not j.industries:
        return 70, "The industry is not clear from the listing."
    if not c.industries:
        return 50, "Add the industries you have worked in to score this part."
    both = [i for i in j.industries if i in c.industries]
    return (100, f"You have worked in {join(both)}.") if both else (30, f"The job is in {join(j.industries, 2)}, which is new to you.")


def score(c: Candidate, j: JobFacts, weights: dict | None = None) -> Result:
    w = {k: (weights or {}).get(k, d) for k, d in DEFAULT_WEIGHTS.items()}
    total = sum(w.values()) or 1
    s_skill, why_skill, matching, missing, sure_skill = _skills(c, j)
    s_exp, why_exp, gap, sure_exp = _experience(c, j)
    s_role, why_role, _ = _role(c, j)
    s_edu, why_edu = _education(c, j)
    s_loc, why_loc = _location(c, j)
    s_ind, why_ind = _industry(c, j)
    parts = {"skills": (s_skill, why_skill), "experience": (s_exp, why_exp), "role": (s_role, why_role),
             "education": (s_edu, why_edu), "location": (s_loc, why_loc), "industry": (s_ind, why_ind)}
    overall = int(sum(w[k] * v for k, (v, _) in parts.items()) / total + 0.5)

    confidence = "high" if sure_skill and sure_exp and not j.is_snippet else "medium" if sure_skill or sure_exp else "low"
    if confidence == "low":
        overall = min(overall, 74)  # too little detail in the listing to call it a strong match

    comps = {k: {"label": LABELS[k], "score": v, "weight": w[k], "points": round(w[k] * v / total, 1), "reason": why}
             for k, (v, why) in parts.items()}
    cat = category(overall)
    if cat == "excellent":
        rec = "Apply soon. You meet nearly everything this job asks for."
    elif cat == "strong":
        rec = "Worth applying." + (f" Address {join(missing, 2)} in your cover letter." if missing else "")
    elif cat == "moderate":
        weakest = min((k for k in parts if w[k]), key=lambda k: parts[k][0], default="skills")
        rec = f"Apply if the role appeals to you. The weakest area is {LABELS[weakest].lower()}."
    else:
        rec = "Probably not the best use of your time. Focus on stronger matches first."
    if s_loc <= 10 and w["location"] and cat != "low":
        rec = "Check the location rules before you apply. " + parts["location"][1]
    if confidence == "low":
        rec += " The listing has little detail, so open the original before deciding."
    return Result(overall, cat, confidence, comps, matching, missing, gap, rec)
