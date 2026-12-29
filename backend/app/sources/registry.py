from .base import Source, SourceInfo
from .connected import Adzuna, Arbeitnow, Ashby, Greenhouse, Himalayas, Jobicy, Jooble, Lever, Remotive

CONNECTORS: dict[str, type[Source]] = {c.info.id: c for c in (Adzuna, Jooble, Himalayas, Remotive, Arbeitnow, Jobicy, Greenhouse, Lever, Ashby)}

_ADD = " Open a search there, then use “Add a job” to paste any listing you like and score it here."
# {q} is the search words and {l} the place, both already URL-encoded.
UNAVAILABLE = [
    SourceInfo("linkedin", "LinkedIn Jobs", "none", "https://www.linkedin.com/jobs/",
               "Not connected. LinkedIn's job APIs are for approved partners that post jobs; there is no public API for searching them." + _ADD,
               search_url="https://www.linkedin.com/jobs/search/?keywords={q}&location={l}"),
    SourceInfo("naukri", "Naukri", "none", "https://www.naukri.com",
               "Not connected. Naukri does not publish a job search API or developer keys." + _ADD, search_url="https://www.naukri.com/jobs-in-india?k={q}&l={l}"),
    SourceInfo("indeed", "Indeed", "none", "https://in.indeed.com",
               "Not connected. Indeed retired its public job search API, and its terms forbid automated collection." + _ADD, search_url="https://in.indeed.com/jobs?q={q}&l={l}"),
    SourceInfo("foundit", "Foundit", "none", "https://www.foundit.in",
               "Not connected. No official public job search API was found for Foundit (formerly Monster India)." + _ADD, search_url="https://www.foundit.in/srp/results?query={q}&locations={l}"),
    SourceInfo("instahyre", "Instahyre", "none", "https://www.instahyre.com",
               "Not connected. No official public job search API was found for Instahyre, and its listings need an account." + _ADD, search_url="https://www.instahyre.com/search-jobs/"),
    SourceInfo("wellfound", "Wellfound", "none", "https://wellfound.com",
               "Not connected. No official public job search API was found for Wellfound (formerly AngelList Talent)." + _ADD, search_url="https://wellfound.com/jobs"),
]
MANUAL = SourceInfo("manual", "Added by you", "none", "", "Jobs you add by hand.")

ALL: dict[str, SourceInfo] = {**{k: c.info for k, c in CONNECTORS.items()}, **{i.id: i for i in UNAVAILABLE}, "manual": MANUAL}
