"""Comparing job titles."""
import re

from .taxonomy import fold

_SYN = {"sr": "senior", "snr": "senior", "jr": "junior", "dev": "developer", "eng": "engineer", "engg": "engineer", "mgr": "manager",
        "swe": "software engineer", "sde": "software developer", "exec": "executive", "asst": "assistant", "qa": "quality",
        "fullstack": "full stack", "frontend": "front end", "backend": "back end", "programmer": "developer", "hr": "human resources",
        "ml": "machine learning", "ai": "artificial intelligence", "ui": "user interface", "ux": "user experience", "ops": "operations",
        "admin": "administrator", "coder": "developer", "reactjs": "react", "nodejs": "node", "sdet": "test engineer", "ta": "talent acquisition"}
SENIORITY = {"intern": (0, 1), "internship": (0, 1), "trainee": (0, 1), "fresher": (0, 1), "graduate": (0, 2), "entry": (0, 2),
             "junior": (0, 2), "associate": (1, 4), "mid": (2, 5), "senior": (5, None), "lead": (6, None), "staff": (7, None),
             "principal": (9, None), "architect": (8, None), "head": (10, None), "director": (10, None), "vp": (12, None), "chief": (14, None)}
_LEVEL = set(SENIORITY) - {"architect", "graduate", "head", "director", "chief"} | {"level", "ii", "iii", "iv", "i", "1", "2", "3", "l1", "l2", "l3"}
_STOP = set("and of the a an for in at with to on or m f d w x remote hybrid onsite office full time part contract job role position "
            "hiring urgent immediate opening based team india usa uk europe".split())
_GENERIC = {"engineer", "developer", "manager", "analyst", "specialist", "consultant", "executive", "officer", "administrator",
            "coordinator", "assistant", "representative", "expert", "professional", "software", "associate", "lead", "end", "full", "back", "front", "stack"}
_SAME = {"developer": "engineer"}

FAMILIES = {
    "software": r"software (engineer|developer)|(back end|full stack|front end|web|application|java|python|dot net|\.net|node|react|php|golang|ruby|c\+\+) .*(engineer|developer)|(engineer|developer) .*(back end|full stack|front end)",
    "data science": r"data scien|machine learning|artificial intelligence|\bnlp\b|computer vision|applied scientist",
    "data analytics": r"data analy|business intelligence|\bbi\b|reporting analyst|mis (executive|analyst)|analytics",
    "data engineering": r"data engineer|etl|big data|data warehouse|database (developer|engineer|administrator)",
    "devops": r"devops|site reliability|\bsre\b|cloud engineer|platform engineer|infrastructure engineer|system administrator|systems administrator",
    "testing": r"quality (assurance|analyst|engineer)|test (engineer|automation|analyst)|tester|automation engineer",
    "mobile": r"android|ios|mobile|flutter|react native",
    "security": r"security (engineer|analyst|consultant|architect)|penetration|cyber",
    "design": r"designer|user (interface|experience)|graphic",
    "product": r"product (manager|owner|lead)",
    "project": r"(project|program|programme|delivery) manager|scrum master|project coordinator",
    "business analysis": r"business analyst|systems analyst|functional consultant",
    "sales": r"sales|business development|account (executive|manager)|inside sales",
    "marketing": r"marketing|seo|content|social media|brand|growth",
    "human resources": r"human resources|recruit|talent|people operations|payroll",
    "finance": r"account(ant|ing|s )|finance|financial|audit|tax|treasury|controller",
    "support": r"support|help ?desk|customer (success|service|care)|technical support",
    "operations": r"operations|supply chain|logistics|procurement|warehouse",
}
_FAM = {k: re.compile(v) for k, v in FAMILIES.items()}


def normalise(title: str) -> str:
    t = re.sub(r"\([^)]*\)", " ", fold(title))
    t = re.sub(r"[^a-z0-9+#.\- ]", " ", t).replace("-", " ")
    t = " ".join(_SYN.get(w.strip("."), w.strip(".")) for w in t.split())
    return re.sub(r"\s+", " ", t).strip()


def words(title: str) -> set[str]:
    return {_SAME.get(w, w) for w in normalise(title).split() if w not in _STOP and w not in _LEVEL}


def families(title: str) -> set[str]:
    t = normalise(title)
    return {k for k, rx in _FAM.items() if rx.search(t)}


def seniority_years(title: str) -> tuple[float, float | None] | None:
    found = [SENIORITY[w] for w in normalise(title).split() if w in SENIORITY]
    return max(found, key=lambda r: r[0]) if found else None


def similarity(target: str, job_title: str) -> int:
    """0-100. Specific words (payroll, react) count double generic ones (engineer, manager)."""
    a, b = words(target), words(job_title)
    if not a or not b:
        return 0

    def weight(ws):
        return sum(1 if w in _GENERIC else 2 for w in ws)

    both = weight(a & b)
    score = 100 * (0.7 * both / weight(a) + 0.3 * both / weight(b))
    if families(target) & families(job_title):
        score = max(score, 70)
    return round(min(score, 100))
