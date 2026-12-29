import io
import uuid
import zipfile
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select, text

from app import worker
from app.db import SessionLocal, system_session, user_session
from app.models import SYSTEM_TABLES, USER_TABLES, Application, Interview, Job, JobSource, JobSourceLink, Notification, SearchPreferences, User
from app.security import decrypt_json
from app.services import discovery, llm, mailer, notifier, scoring, settings_store
from app.sources import base
from app.sources.base import Query, RawJob
from app.sources.registry import CONNECTORS

from .conftest import PASSWORD, new_client
from .samples import JD, RESUME, pdf, word

PDF, DOCX = "application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def raw(n=1, **kw):
    return RawJob(**({"external_id": f"x{n}", "title": f"Python Developer {n}", "company": "Acme Pvt Ltd", "url": f"https://jobs.example.com/{n}", "description": JD, "location": "Hyderabad, India",
                      "posted_at": datetime.now(UTC)} | kw))


def put(*jobs, source="himalayas"):
    with system_session() as s:
        out = discovery.store(s, source, list(jobs))
        s.commit()
        return out


def upload(c, data=None, name="resume.pdf"):
    return c.post("/api/resumes", files={"file": (name, data or pdf(), PDF)})


@pytest.fixture
def net(monkeypatch):
    """Replaces the internet with canned answers: {part of URL: response}."""
    routes, calls = {}, []

    def handle(req):
        calls.append(req)
        for part, resp in routes.items():
            if part in str(req.url):
                return resp(req) if callable(resp) else resp
        return httpx.Response(500)

    make = lambda: httpx.Client(transport=httpx.MockTransport(handle))  # noqa: E731
    monkeypatch.setattr(base, "client", make)
    monkeypatch.setattr(discovery, "client", make)
    routes["_calls"] = calls
    yield routes


# --------------------------------------------------------------------------- accounts
def test_sign_up_sign_out_sign_in(ravi):
    assert ravi.get("/api/auth/me").json()["role"] == "admin"
    ravi.post("/api/auth/logout")
    assert ravi.get("/api/auth/me").status_code == 401
    assert ravi.post("/api/auth/login", json={"email": "RAVI@example.com", "password": PASSWORD}).status_code == 200
    assert ravi.get("/api/auth/me").status_code == 200


def test_second_account_is_not_admin(meena):
    assert meena.get("/api/auth/me").json()["role"] == "user"
    for method, path in [("get", "/api/admin/settings"), ("put", "/api/admin/sources/adzuna"), ("put", "/api/admin/settings/ai"), ("post", "/api/admin/settings/email/test")]:
        r = getattr(meena, method)(path, **({"json": {"provider": ""}} if method == "put" else {}))
        assert r.status_code == 403


@pytest.mark.parametrize("pw", ["short1", "onlyletterslong"])
def test_weak_passwords_are_refused(pw):
    r = new_client().post("/api/auth/register", json={"email": "a@example.com", "password": pw})
    assert r.status_code == 422 and pw not in r.text


def test_password_is_hashed_and_session_cookie_is_protected():
    c = new_client()
    r = c.post("/api/auth/register", json={"email": "a@example.com", "password": PASSWORD})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    with system_session() as s:
        assert s.scalar(select(User.password_hash)).startswith("$argon2id$")
        assert s.scalar(text("SELECT token_hash FROM user_sessions")) not in cookie


def test_repeated_bad_passwords_are_blocked(ravi):
    c = new_client()
    codes = [c.post("/api/auth/login", json={"email": "ravi@example.com", "password": "wrong-pass-1"}).status_code for _ in range(9)]
    assert codes[:8] == [401] * 8 and codes[8] == 429


def test_forged_cross_site_requests_are_refused(ravi):
    assert ravi.put("/api/account/ai-consent", json={"allow": True}, headers={"X-Requested-With": ""}).status_code == 403


def test_everything_needs_a_session():
    from app.main import app
    open_paths = {"/api/health", "/api/meta", "/api/auth/options", "/api/auth/register", "/api/auth/login", "/api/auth/logout", "/api/auth/forgot", "/api/auth/reset"}
    c, checked = new_client(), 0
    for path, methods in app.openapi()["paths"].items():
        if path in open_paths:
            continue
        for m in methods:
            url = path
            for name in ("jid", "aid", "iid", "did", "rid", "hid"):
                url = url.replace("{" + name + "}", str(uuid.uuid4()))
            url = url.replace("{sid}", "adzuna")
            r = c.request(m.upper(), url, json={} if m != "get" else None)
            assert r.status_code == 401, (m, path, r.status_code)
            checked += 1
    assert checked > 40


def test_changing_the_password_signs_out_other_devices(ravi):
    other = new_client()
    other.post("/api/auth/login", json={"email": "ravi@example.com", "password": PASSWORD})
    assert ravi.post("/api/account/password", json={"current": "nope-nope-1", "password": "another-pass-7"}).status_code == 400
    assert ravi.post("/api/account/password", json={"current": PASSWORD, "password": "another-pass-7"}).status_code == 204
    assert other.get("/api/auth/me").status_code == 401 and ravi.get("/api/auth/me").status_code == 200


def test_password_reset(ravi, monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda to, subject, items, **k: sent.append(items[0]["link"]))
    c = new_client()
    known, unknown = (c.post("/api/auth/forgot", json={"email": e}) for e in ("ravi@example.com", "nobody@example.com"))
    assert known.status_code == unknown.status_code == 202 and known.json() == unknown.json() and len(sent) == 1
    token = sent[0].split("token=")[1]
    assert c.post("/api/auth/reset", json={"token": token, "password": "brand-new-pass-1"}).status_code == 204
    assert c.post("/api/auth/reset", json={"token": token, "password": "brand-new-pass-2"}).status_code == 400
    assert c.post("/api/auth/login", json={"email": "ravi@example.com", "password": "brand-new-pass-1"}).status_code == 200


def test_account_deletion_removes_everything(ravi, meena):
    upload(meena)
    meena.post("/api/jobs", json={"title": "Private job", "company": "X", "description": JD})
    from app.config import get_settings
    before = len(list(get_settings().storage_dir.iterdir()))
    assert meena.post("/api/account/delete", json={"password": "wrong-pass-1"}).status_code == 400
    assert meena.post("/api/account/delete", json={"password": PASSWORD}).status_code == 204
    assert meena.get("/api/auth/me").status_code == 401
    assert len(list(get_settings().storage_dir.iterdir())) == before - 1
    with system_session() as s:
        for t in USER_TABLES:
            assert s.scalar(text(f"SELECT count(*) FROM {t} WHERE user_id = :u"), {"u": meena.uid}) == 0, t
        assert s.scalar(select(Job.id).where(Job.title == "Private job")) is None


def test_export_has_my_data_and_no_internals(ravi):
    upload(ravi)
    d = ravi.get("/api/account/export").json()
    assert d["candidate_skills"] and "storage_key" not in str(d) and "password" not in str(d)


# --------------------------------------------------------------------------- isolation
def test_database_hides_other_peoples_rows(ravi, meena):
    upload(ravi)
    put(raw())
    scoring.score_user(uuid.UUID(ravi.uid))
    ravi.post("/api/applications", json={"title": "A", "company": "B"})
    with user_session(uuid.UUID(meena.uid)) as s:  # no user filter in these queries, on purpose
        for t in USER_TABLES:
            assert not s.execute(text(f"SELECT 1 FROM {t} WHERE user_id = :u"), {"u": ravi.uid}).first(), t
        assert s.scalars(select(User.id)).all() == [uuid.UUID(meena.uid)]
        for t in SYSTEM_TABLES:
            assert s.scalar(text(f"SELECT count(*) FROM {t}")) == 0, t
    with SessionLocal() as s:  # a connection that never said who it is for
        assert s.scalar(text("SELECT count(*) FROM resumes")) == 0


def test_every_user_table_has_a_policy():
    with system_session() as s:
        secured = set(s.scalars(text("SELECT relname FROM pg_class WHERE relrowsecurity AND relforcerowsecurity")))
        has_user = set(s.scalars(text("SELECT table_name FROM information_schema.columns WHERE table_schema='public' AND column_name IN ('user_id','owner_user_id')")))
        assert not s.scalar(text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user"))
    assert has_user <= secured and set(USER_TABLES + SYSTEM_TABLES) <= secured


def test_ids_from_another_account_do_not_work(ravi, meena):
    rid = upload(ravi).json()["id"]
    aid = ravi.post("/api/applications", json={"title": "A", "company": "B"}).json()["id"]
    jid = ravi.post("/api/jobs", json={"title": "Secret job", "company": "X", "description": JD}).json()["id"]
    did = ravi.post(f"/api/applications/{aid}/documents", files={"file": ("offer.pdf", pdf(), PDF)}).json()["documents"][0]["id"]
    for m, p in [("get", f"/api/resumes/{rid}/file"), ("delete", f"/api/resumes/{rid}"), ("post", f"/api/resumes/{rid}/apply"), ("get", f"/api/applications/{aid}"),
                 ("delete", f"/api/applications/{aid}"), ("get", f"/api/jobs/{jid}"), ("put", f"/api/jobs/{jid}/save"), ("delete", f"/api/jobs/{jid}"), ("get", f"/api/documents/{did}/file"),
                 ("delete", f"/api/documents/{did}")]:
        assert getattr(meena, m)(p).status_code == 404, (m, p)
    assert meena.get("/api/jobs").json()["total"] == 0
    assert meena.post("/api/assistant", json={"action": "analyse_job", "job_id": jid}).status_code == 404


# --------------------------------------------------------------------------- resumes and profile
@pytest.mark.parametrize("data,name", [(pdf, "cv.pdf"), (word, "cv.docx")])
def test_resume_fills_the_profile(ravi, data, name):
    r = upload(ravi, data(), name)
    assert r.status_code == 201, r.text
    p = ravi.get("/api/profile").json()
    assert p["phone"] == "+91 98765 43210" and p["experience_years"] == 5 and p["education_level"] == 3
    assert {"Python", "Django", "Docker"} <= {s["name"] for s in p["skills"]}
    assert r.json()["analysis"]["improvements"]
    assert ravi.get(f"/api/resumes/{r.json()['id']}/file").content == ravi.get(f"/api/resumes/{r.json()['id']}/file").content


def test_resume_is_encrypted_at_rest(ravi):
    data = pdf()
    rid = upload(ravi, data).json()["id"]
    from app.config import get_settings
    for f in get_settings().storage_dir.iterdir():
        assert b"%PDF" not in f.read_bytes()
    assert ravi.get(f"/api/resumes/{rid}/file").content == data
    with system_session() as s:
        assert b"RAVI" not in bytes(s.scalar(text("SELECT text_encrypted FROM resumes")))


def test_bad_files_are_refused_with_a_reason(ravi):
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", b"0" * (61 * 1024 * 1024))
    cases = [(b"MZ not a pdf", "cv.pdf", 422), (b"hello", "cv.txt", 422), (pdf("Hi"), "scan.pdf", 422), (b"%PDF-1.4 broken", "cv.pdf", 422), (bomb.getvalue(), "cv.docx", 422),
             (b"%PDF-" + b"0" * (5 * 1024 * 1024 + 10), "big.pdf", 413)]
    for data, name, code in cases:
        r = upload(ravi, data, name)
        assert r.status_code == code and r.json()["detail"], name
    assert ravi.get("/api/resumes").json() == []


def test_manual_edits_survive_a_second_upload(ravi):
    upload(ravi)
    p = ravi.get("/api/profile").json()
    p |= {"phone": "+91 11111 11111", "experience_years": 9}
    p["skills"] = [s for s in p["skills"] if s["name"] != "Docker"]
    assert ravi.put("/api/profile", json=p).status_code == 200
    r = upload(ravi, word(), "new.docx").json()
    p = ravi.get("/api/profile").json()
    assert p["phone"] == "+91 11111 11111" and p["experience_years"] == 9
    assert ravi.post(f"/api/resumes/{r['id']}/apply").json()["experience_years"] == 5


def test_preferences_are_checked(ravi):
    p = ravi.get("/api/preferences").json()
    ok = p | {"cities": ["bangalore", "Hyderabad"], "countries": ["India"], "job_titles": ["Python Developer"], "work_modes": ["remote"], "expected_salary": 1500000}
    r = ravi.put("/api/preferences", json=ok)
    assert r.status_code == 200 and r.json()["cities"] == ["Bengaluru", "Hyderabad"] and r.json()["countries"] == ["IN"]
    assert ravi.put("/api/preferences", json=ok | {"match_weights": {**p["match_weights"], "skills": 50}}).status_code == 422
    assert ravi.put("/api/preferences", json=ok | {"timezone": "Mars/Base"}).status_code == 422


# --------------------------------------------------------------------------- jobs
def test_same_vacancy_from_two_sources_is_one_job():
    c1, ids1 = put(raw(1))
    c2, ids2 = put(raw(2, title="Python Developer 1", company="ACME Private Limited", url="https://other.example.com/9", location="Hyderabad"), source="remotive")
    c3, ids3 = put(raw(1))
    assert (c1.new, c2.new, c3.new) == (1, 0, 0) and ids1 == ids2 == ids3
    with system_session() as s:
        j = s.get(Job, ids1[0])
        assert {x.source_id for x in j.links} == {"himalayas", "remotive"} and all(x.url.startswith("https://") for x in j.links)


def test_a_full_description_replaces_an_excerpt():
    _, a = put(raw(1, description="Python work", is_snippet=True), source="adzuna")
    _, b = put(raw(1), source="remotive")
    with system_session() as s:
        j = s.get(Job, a[0])
        assert a == b and not j.is_snippet and "Django" in {k.name for k in j.skills}


def test_different_city_or_level_is_a_different_job():
    c, _ = put(raw(1, title="Python Developer"), raw(2, title="Python Developer", location="Pune, India"), raw(3, title="Senior Python Developer"))
    assert c.new == 3


def test_unsafe_links_are_dropped():
    c, _ = put(raw(1, url="javascript:alert(1)"), raw(2, url="", title="No link"))
    assert c.new == 0


def test_filters(ravi):
    upload(ravi)
    put(raw(1, salary_min=1200000, salary_max=1800000, salary_currency="INR"), raw(2, title="Java Developer", company="Globex", location="Remote (USA)", work_mode="remote",
        description="8+ years of experience with Java and Spring Boot. " * 3, posted_at=datetime.now(UTC) - timedelta(days=20)))
    scoring.score_user(uuid.UUID(ravi.uid))

    def titles(**p):
        r = ravi.get("/api/jobs", params=p)
        assert r.status_code == 200, r.text
        return [j["title"] for j in r.json()["jobs"]]

    assert titles() == ["Python Developer 1", "Java Developer"]
    for p in [{"title": "python"}, {"company": "acme"}, {"location": "hyderabad"}, {"location": "India"}, {"experience": 5}, {"salary": 1500000}, {"skills": "Django"}, {"work_mode": "office"},
              {"min_match": 80}, {"posted_within": 7}, {"q": "payment django"}]:
        assert titles(**p) == ["Python Developer 1"], p
    assert titles(work_mode="remote") == ["Java Developer"] and titles(title="100%") == [] and titles(salary=2000000) == []


def test_job_detail_explains_the_score(ravi):
    upload(ravi)
    _, ids = put(raw())
    scoring.score_user(uuid.UUID(ravi.uid))
    j = ravi.get(f"/api/jobs/{ids[0]}").json()
    m = j["match"]
    assert len(m["components"]) == 6 and all(c["reason"] for c in m["components"].values())
    assert "Kafka" in m["missing_skills"] and "Django" in m["matching_skills"] and j["sources"][0]["url"] == "https://jobs.example.com/1"


def test_changing_weights_rescores(ravi):
    upload(ravi)
    _, ids = put(raw(location="Berlin, Germany"))
    scoring.score_user(uuid.UUID(ravi.uid))
    before = ravi.get(f"/api/jobs/{ids[0]}").json()["match"]["score"]
    p = ravi.get("/api/preferences").json()
    p["match_weights"] = {"skills": 0, "experience": 0, "role": 0, "education": 0, "location": 100, "industry": 0}
    assert ravi.put("/api/preferences", json=p).status_code == 200
    assert ravi.get(f"/api/jobs/{ids[0]}").json()["match"]["score"] < before


def test_no_score_without_a_profile(ravi):
    _, ids = put(raw())
    assert ravi.get(f"/api/jobs/{ids[0]}").json()["match"] is None


def test_dashboard_counts(ravi):
    upload(ravi)
    _, ids = put(raw(1), raw(2, title="Nurse", description="Patient care in a hospital ward. Nursing degree and 10 years of experience needed."))
    scoring.score_user(uuid.UUID(ravi.uid))
    ravi.put(f"/api/jobs/{ids[0]}/save")
    a = ravi.get("/api/applications").json()["applications"][0]
    ravi.post(f"/api/applications/{a['id']}/interviews", json={"round_name": "Technical", "scheduled_at": (datetime.now(UTC) + timedelta(days=2)).isoformat()})
    ravi.post("/api/applications", json={"title": "Old", "company": "Z", "status": "rejected"})
    s = ravi.get("/api/dashboard").json()
    assert s["stats"] | {"excellent": 0, "strong": 0} == {"jobs": 2, "new_today": 2, "excellent": 0, "strong": 0, "saved": 1, "applied": 2, "interviews": 1, "rejected": 1}
    assert s["stats"]["excellent"] + s["stats"]["strong"] == 1 and sum(d["jobs"] for d in s["per_day"]) == 2 and len(s["per_day"]) == 14


# --------------------------------------------------------------------------- sources
FEEDS = {
    "himalayas": ("himalayas.app", {"jobs": [{"title": "Python Dev", "companyName": "A", "guid": "g1", "applicationLink": "https://himalayas.app/x", "description": "<p>Django</p>",
                                             "locationRestrictions": ["India"], "pubDate": 1796749442, "minSalary": 10, "maxSalary": 20, "salaryPeriod": "hourly", "currency": "USD"}]}),
    "remotive": ("remotive.com", {"jobs": [{"id": 1, "title": "Python Dev", "company_name": "A", "url": "https://remotive.com/1", "description": "d", "candidate_required_location": "Worldwide", "salary": "$50k - $60k"}]}),
    "arbeitnow": ("arbeitnow.com", {"data": [{"slug": "s", "title": "Python Dev", "company_name": "A", "url": "https://www.arbeitnow.com/1", "description": "d", "remote": False, "location": "Berlin", "job_types": [], "created_at": 1798507833}], "links": {}}),
    "jobicy": ("jobicy.com", {"jobs": [{"id": 1, "jobTitle": "Python Dev", "companyName": "A", "url": "https://jobicy.com/1", "jobDescription": "d", "jobGeo": "USA", "jobType": ["Full-Time"], "salaryMin": 1000, "salaryPeriod": "monthly", "salaryCurrency": "USD"}]}),
    "adzuna": ("adzuna.com", {"results": [{"id": "1", "title": "Python Dev", "company": {"display_name": "A"}, "redirect_url": "https://www.adzuna.in/1", "description": "d", "location": {"display_name": "Hyderabad", "area": ["India"]}, "created": "2026-12-01T00:00:00Z"}]}),
    "jooble": ("jooble.org", {"jobs": [{"id": 1, "title": "Python Dev", "company": "A", "link": "https://in.jooble.org/1", "snippet": "d", "location": "Pune", "salary": "", "updated": "2026-12-01T00:00:00"}]}),
    "greenhouse": ("greenhouse.io", {"jobs": [{"id": 1, "title": "Python Dev", "absolute_url": "https://job-boards.greenhouse.io/a/1", "content": "&lt;p&gt;Django&lt;/p&gt;", "location": {"name": "Pune"}, "updated_at": "2026-12-01T00:00:00-04:00"}]}),
    "lever": ("lever.co", [{"id": "1", "text": "Python Dev", "hostedUrl": "https://jobs.lever.co/a/1", "descriptionPlain": "d", "categories": {"location": "Pune"}, "workplaceType": "hybrid", "createdAt": 1798507833000}]),
    "ashby": ("ashbyhq.com", {"jobs": [{"id": "1", "title": "Python Dev", "jobUrl": "https://jobs.ashbyhq.com/a/1", "descriptionPlain": "d", "location": "Pune", "secondaryLocations": [{"location": "Delhi"}], "workplaceType": "OnSite", "publishedAt": "2026-12-01T00:00:00Z"}]}),
}


@pytest.mark.parametrize("sid", list(CONNECTORS))
def test_every_connector(ravi, net, sid):
    host, body = FEEDS[sid]
    net[host] = httpx.Response(200, json=body)
    ravi.put(f"/api/admin/sources/{sid}", json={"credentials": {"app_id": "ID", "app_key": "SECRET", "api_key": "SECRET"}, "boards": ["https://jobs.lever.co/acme"] if CONNECTORS[sid].info.access == "boards" else None})
    r = ravi.post(f"/api/admin/sources/{sid}/test").json()
    assert (r["status"], r["new"]) == ("ok", 1), r
    j = ravi.get("/api/jobs").json()["jobs"][0]
    assert j["title"] == "Python Dev" and j["sources"][0]["id"] == sid and j["sources"][0]["url"].startswith("https://") and j["last_checked_at"]
    if sid == "himalayas":
        assert (j["salary_min"], j["salary_max"]) == (20800, 41600)


def test_unauthorised_sources_say_so_and_cannot_be_enabled(ravi):
    by = {s["id"]: s for s in ravi.get("/api/sources").json()}
    for sid in ("linkedin", "naukri", "indeed", "foundit", "instahyre", "wellfound"):
        assert by[sid]["state"] == "unavailable" and by[sid]["about"].startswith("Not connected.")
        assert ravi.put(f"/api/admin/sources/{sid}", json={}).status_code == 404
    assert by["adzuna"]["state"] == "needs_setup" and by["adzuna"]["setup"]


def test_saved_keys_are_never_returned(ravi, meena, net):
    net["adzuna"] = httpx.Response(401)
    r = ravi.put("/api/admin/sources/adzuna", json={"credentials": {"app_id": "MY-ID", "app_key": "TOP-SECRET"}})
    ravi.put("/api/admin/settings/ai", json={"provider": "anthropic", "api_key": "TOP-SECRET"})
    ravi.put("/api/admin/settings/email", json={"host": "smtp.example.com", "from_address": "a@example.com", "password": "TOP-SECRET"})
    seen = r.text + ravi.get("/api/sources").text + ravi.get("/api/admin/settings").text + ravi.post("/api/admin/sources/adzuna/test").text
    assert "TOP-SECRET" not in seen and '"credentials":' not in meena.get("/api/sources").text
    with system_session() as s:
        blob = bytes(s.get(JobSource, "adzuna").credentials_encrypted)
        assert b"TOP-SECRET" not in blob and decrypt_json(blob)["app_key"] == "TOP-SECRET"


def test_saved_ai_key_is_not_sent_to_a_new_address(ravi):
    ravi.put("/api/admin/settings/ai", json={"provider": "openai_compatible", "base_url": "https://a.example/v1", "model": "m", "api_key": "K"})
    ravi.put("/api/admin/settings/ai", json={"provider": "openai_compatible", "base_url": "https://evil.example/v1", "model": "m"})
    assert settings_store.ai()["api_key"] == ""


def test_limits_are_respected(net):
    net["remotive"] = httpx.Response(200, json=FEEDS["remotive"][1])
    got = [discovery.fetch_source("remotive", Query("x"))["status"] for _ in range(3)]
    assert got == ["ok", "cached", "cached"] and len(net["_calls"]) == 1
    forced = [discovery.fetch_source("remotive", Query("x"), force=True)["status"] for _ in range(4)]
    assert forced[-1] == "limited" and len(net["_calls"]) == 4


def test_a_failing_source_does_not_stop_the_others(ravi, net):
    upload(ravi)
    net["himalayas"] = httpx.Response(503)
    net["remotive"] = httpx.Response(200, json=FEEDS["remotive"][1])
    net["arbeitnow"] = httpx.Response(200, text="<html>not json")
    net["jobicy"] = httpx.Response(200, json={"jobs": [{"unexpected": True}]})
    with system_session() as s:
        prefs = s.get(SearchPreferences, uuid.UUID(ravi.uid))
        q = discovery.make_query("python", "", prefs)
    hid = discovery.start_search(uuid.UUID(ravi.uid), [q], wait=True)
    h = ravi.get(f"/api/search/{hid}").json()
    by = {r["source"]: r for r in h["results"]}
    assert h["status"] == "done" and by["remotive"]["status"] == "ok" and all(by[x]["status"] == "error" and by[x]["message"] for x in ("himalayas", "arbeitnow", "jobicy"))
    assert h["jobs_new"] == 1 and ravi.get("/api/jobs").json()["jobs"][0]["match"]


def test_board_jobs_close_when_they_disappear(net):
    with system_session() as s:
        r = s.get(JobSource, "greenhouse")
        r.enabled, r.config = True, {"boards": ["acme"]}
        s.commit()
    job = FEEDS["greenhouse"][1]["jobs"][0]
    net["greenhouse"] = httpx.Response(200, json={"jobs": [job, job | {"id": 2, "title": "Tester"}]})
    discovery.fetch_source("greenhouse", Query())
    with system_session() as s:
        s.execute(text("UPDATE job_source_links SET last_seen_at = now() - interval '1 day'"))
        s.commit()
    net["greenhouse"] = httpx.Response(200, json={"jobs": [job]})
    discovery.fetch_source("greenhouse", Query(), force=True)
    with system_session() as s:
        assert dict(s.execute(select(Job.title, Job.status)).all()) == {"Python Dev": "open", "Tester": "closed"}


def test_availability_check(ravi, net):
    _, ids = put(raw(1, url="https://himalayas.app/gone"), raw(2, url="https://himalayas.app/blocked"), raw(3, url="https://127.0.0.1/admin"))
    net["/gone"], net["/blocked"] = httpx.Response(404), httpx.Response(403)
    assert ravi.post(f"/api/jobs/{ids[0]}/verify").json()["status"] == "closed"
    assert ravi.post(f"/api/jobs/{ids[1]}/verify").json()["status"] == "open"
    n = len(net["_calls"])
    ravi.post(f"/api/jobs/{ids[2]}/verify")
    assert len(net["_calls"]) == n  # never opens a link outside the source's own site


def test_added_job_is_private_scored_and_not_duplicated(ravi, meena, net):
    upload(ravi)
    body = {"title": "Python Developer", "company": "Naukri find", "url": "https://www.naukri.com/job-1", "description": JD, "location": "Hyderabad"}
    a, b = ravi.post("/api/jobs", json=body).json(), ravi.post("/api/jobs", json=body).json()
    assert a["id"] == b["id"] and b["already_added"] and a["match"]["score"] >= 75 and a["mine"] and not net["_calls"]
    assert ravi.post("/api/jobs", json=body | {"url": "javascript:alert(1)"}).status_code == 422
    assert ravi.delete(f"/api/jobs/{a['id']}").status_code == 204


# --------------------------------------------------------------------------- tracker
def test_saving_a_job_adds_it_to_the_tracker(ravi):
    _, ids = put(raw())
    ravi.put(f"/api/jobs/{ids[0]}/save")
    ravi.put(f"/api/jobs/{ids[0]}/save")
    apps = ravi.get("/api/applications").json()["applications"]
    assert [a["status"] for a in apps] == ["saved"]
    ravi.delete(f"/api/jobs/{ids[0]}/save")
    assert ravi.get("/api/applications").json()["applications"] == []


def test_application_life_cycle(ravi):
    a = ravi.post("/api/applications", json={"title": "Dev", "company": "Acme"}).json()
    url = f"/api/applications/{a['id']}"
    a = ravi.patch(url, json={"status": "applied", "recruiter_name": "Asha", "recruiter_email": "asha@example.com", "notes": "Call Monday"}).json()
    assert a["applied_on"] and a["recruiter_name"] == "Asha"
    a = ravi.post(url + "/interviews", json={"round_name": "HR", "scheduled_at": "2030-01-01T10:00:00+05:30"}).json()
    assert a["status"] == "interview"
    i = a["interviews"][0]
    a = ravi.put(f"/api/interviews/{i['id']}", json=i | {"outcome": "passed", "feedback": "Went well"}).json()
    assert a["interviews"][0]["feedback"] == "Went well"
    a = ravi.post(url + "/documents", files={"file": ("offer.pdf", pdf(), PDF)}).json()
    assert ravi.get(f"/api/documents/{a['documents'][0]['id']}/file").content.startswith(b"%PDF")
    assert ravi.post(url + "/documents", files={"file": ("x.exe", b"MZ", PDF)}).status_code == 422
    texts = [e["text"] for e in ravi.get(url).json()["events"]]
    assert texts[-1] == "Added to the tracker" and "Moved from Interested to Applied" in texts and "Uploaded offer.pdf" in texts
    assert ravi.patch(url, json={"status": "hired"}).status_code == 422
    assert ravi.delete(url).status_code == 204 and ravi.get(url).status_code == 404


# --------------------------------------------------------------------------- AI
def test_ai_needs_both_a_provider_and_consent(ravi, monkeypatch):
    upload(ravi)
    _, ids = put(raw())
    scoring.score_user(uuid.UUID(ravi.uid))
    called = []
    monkeypatch.setattr(llm.LLM, "text", lambda self, system, turns, *a: called.append(system) or "Dear team, I know Python and Rust with 12 years of work.")
    ask = lambda: ravi.post("/api/assistant", json={"action": "cover_letter", "job_id": str(ids[0])})  # noqa: E731
    assert ask().json()["code"] == "ai_not_configured"
    ravi.put("/api/admin/settings/ai", json={"provider": "anthropic", "api_key": "k"})
    assert ask().json()["code"] == "ai_consent" and not called
    ravi.put("/api/account/ai-consent", json={"allow": True})
    r = ask().json()
    assert "RAVI KUMAR" in called[0] and any("Rust" in w for w in r["warnings"]) and any("12 years" in w for w in r["warnings"])


def test_assistant_works_without_ai_for_comparisons(ravi):
    upload(ravi)
    _, ids = put(raw())
    scoring.score_user(uuid.UUID(ravi.uid))
    for action in ("analyse_job", "explain_skills", "compare", "interview_questions"):
        r = ravi.post("/api/assistant", json={"action": action, "job_id": str(ids[0])})
        assert r.status_code == 200 and "without AI" in r.json()["content"]
    assert len(ravi.get("/api/assistant", params={"job_id": str(ids[0])}).json()["messages"]) == 8


def test_openai_compatible_provider(monkeypatch):
    seen = {}

    def post(url, json, headers, timeout):
        seen.update(url=url, auth=headers["Authorization"])
        return httpx.Response(200, json={"choices": [{"message": {"content": '```json\n{"full_name": "Ravi Kumar", "technical_skills": ["Python"]}\n```'}}]})

    monkeypatch.setattr(llm.httpx, "post", post)
    from app.services import resume
    r = resume.parse_with_ai(llm.LLM("openai_compatible", "m", "K", "https://ai.example/v1/"), RESUME)
    assert r.full_name == "Ravi Kumar" and seen == {"url": "https://ai.example/v1/chat/completions", "auth": "Bearer K"}


# --------------------------------------------------------------------------- worker and notifications
def test_daily_run_finds_scores_and_notifies_once(ravi, net):
    upload(ravi)
    p = ravi.get("/api/preferences").json()
    ravi.put("/api/preferences", json=p | {"job_titles": ["Python Developer"], "countries": ["IN"], "daily_search_hour": 0, "timezone": "UTC"})
    job = FEEDS["himalayas"][1]["jobs"][0] | {"title": "Python Developer", "description": JD.replace("Kafka, Kubernetes", "Docker, AWS"), "pubDate": None}
    net["himalayas"] = httpx.Response(200, json={"jobs": [job]})
    assert worker.daily_searches() == 1
    assert worker.daily_searches() == 0
    items = ravi.get("/api/notifications").json()
    assert sorted(n["type"] for n in items["items"]) == ["excellent_match", "new_jobs"] and items["unread"] == 2
    ravi.post("/api/notifications/read", json={})
    assert ravi.get("/api/auth/me").json()["unread"] == 0
    assert ravi.get("/api/search/history").json()[0]["trigger"] == "daily"


def test_reminders_fire_once_and_follow_the_settings(ravi):
    uid, now = uuid.UUID(ravi.uid), datetime.now(UTC)
    with system_session() as s:
        a = Application(user_id=uid, title="Dev", company="Acme", status="applied", applied_on=(now - timedelta(days=8)).date())
        b = Application(user_id=uid, title="QA", company="Globex", status="saved", deadline=(now + timedelta(days=2)).date())
        s.add_all([a, b])
        s.flush()
        s.add(Interview(user_id=uid, application_id=a.id, round_name="Tech", scheduled_at=now + timedelta(hours=20)))
        s.commit()
    notifier.reminders()
    notifier.reminders()
    with system_session() as s:
        assert sorted(s.scalars(select(Notification.type))) == ["deadline", "follow_up", "interview"]
    notifier.reminders(now + timedelta(hours=18, minutes=30))  # the closer reminder is a separate one
    with system_session() as s:
        assert s.scalars(select(Notification.type)).all().count("interview") == 2


def test_email_delivery_follows_the_chosen_frequency(ravi, monkeypatch):
    sent, uid = [], uuid.UUID(ravi.uid)
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda to, subject, items, **k: sent.append([i["title"] for i in items]))

    def setup(freq):
        with system_session() as s:
            p = s.get(SearchPreferences, uid)
            p.email_frequency, p.daily_search_hour, p.last_digest_at = freq, 0, datetime.now(UTC)  # today's digest already went out
            s.execute(text("DELETE FROM notifications"))
            notifier.notify(s, p, "new_jobs", "a", "Routine", "", "/")
            notifier.notify(s, p, "interview", "b", "Urgent", "", "/", urgent=True)
            s.commit()
        sent.clear()
        notifier.deliver()
        return list(sent)

    assert setup("daily") == [["Urgent"]]
    assert setup("instant") == [["Routine", "Urgent"]]
    assert setup("off") == []


def test_mail_server_failure_is_retried(ravi, monkeypatch):
    def fail(*a, **k):
        raise mailer.MailError("down")
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", fail)
    with system_session() as s:
        notifier.notify(s, s.get(SearchPreferences, uuid.UUID(ravi.uid)), "interview", "b", "Urgent", "", "/", urgent=True)
        s.commit()
    notifier.deliver()
    with system_session() as s:
        assert s.scalar(select(Notification.email_status)) == "pending"


def test_security_headers():
    h = new_client().get("/api/health").headers
    assert "default-src 'self'" in h["content-security-policy"] and h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"


def test_links_table_records_source_and_check_time():
    put(raw())
    with system_session() as s:
        x = s.scalar(select(JobSourceLink))
        assert x.source_id == "himalayas" and x.last_seen_at and x.url
