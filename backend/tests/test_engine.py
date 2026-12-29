"""The scoring model and the text readers, without a database."""
from datetime import date

import pytest

from app.services import job_text, matching, resume, taxonomy, titles

from .samples import JD, RESUME


def facts(title="Python Developer", text=JD, location="Hyderabad, India", mode=None, **kw):
    r = job_text.requirements(title, text, location, mode_hint=mode)
    base = dict(exp_min=r.exp_min, exp_max=r.exp_max, exp_inferred=r.exp_inferred, education_level=r.education_level, industries=r.industries, cities=r.cities,
                countries=r.countries, work_mode=r.work_mode, location=location)
    return matching.JobFacts(title, text, [(s.key, s.name, q) for s, q in r.skills], **(base | kw))


def person(**kw):
    names = kw.pop("skills", ["Python", "Django", "PostgreSQL", "REST APIs", "Kafka", "Kubernetes"])
    base = dict(experience_years=5, education_level=3, titles=["Python Developer"], industries=["Banking & Finance"], cities=["Hyderabad"], countries=["IN"], work_modes=["office", "hybrid", "remote"])
    return matching.Candidate({taxonomy.canonical(n).key: n for n in names}, **(base | kw))


def test_weights_match_the_specification():
    assert matching.DEFAULT_WEIGHTS == {"skills": 35, "experience": 25, "role": 15, "education": 10, "location": 10, "industry": 5}
    assert sum(matching.DEFAULT_WEIGHTS.values()) == 100


@pytest.mark.parametrize("score,cat", [(100, "excellent"), (90, "excellent"), (89, "strong"), (75, "strong"), (74, "moderate"), (60, "moderate"), (59, "low"), (0, "low")])
def test_category_boundaries(score, cat):
    assert matching.category(score) == cat


def test_ideal_candidate_scores_excellent():
    r = matching.score(person(), facts())
    assert r.score >= 95 and r.category == "excellent" and r.confidence == "high" and not r.missing


def test_score_is_the_weighted_sum_of_its_parts():
    r = matching.score(person(skills=["Python"], experience_years=2, education_level=2), facts())
    assert abs(sum(c["points"] for c in r.components.values()) - r.score) <= 1
    assert r.experience_gap == 2
    assert {"Django", "PostgreSQL"} <= set(r.missing)


def test_optional_skills_cost_less_than_required_ones():
    no_optional = matching.score(person(skills=["Python", "Django", "PostgreSQL", "REST APIs"]), facts())
    no_required = matching.score(person(skills=["Python", "Django", "Kafka", "Kubernetes"]), facts())
    assert no_optional.score > no_required.score


def test_a_skill_in_the_title_counts_most():
    text = "Use Java, Docker, Git and Linux. 3+ years of experience."
    without_java = matching.score(person(skills=["Docker", "Git", "Linux"]), facts("Java Developer", text))
    without_git = matching.score(person(skills=["Java", "Docker", "Linux"]), facts("Java Developer", text))
    assert without_git.components["skills"]["score"] - without_java.components["skills"]["score"] > 20


def test_custom_weights_change_the_result():
    c, j = person(skills=["Python"]), facts()
    only_skills = dict.fromkeys(matching.DEFAULT_WEIGHTS, 0) | {"skills": 100}
    r = matching.score(c, j, only_skills)
    assert r.score == r.components["skills"]["score"] < matching.score(c, j).score


def test_remote_job_closed_to_my_country():
    r = matching.score(person(), facts(location="Remote (USA)", mode="remote"))
    assert r.components["location"]["score"] == 10 and "location" in r.recommendation.lower()
    assert matching.score(person(), facts(location="Remote (Worldwide)", mode="remote")).components["location"]["score"] == 100


def test_vague_listing_is_never_called_strong():
    r = matching.score(person(), facts(text="Great opportunity. Apply now.", exp_min=None, exp_max=None))
    assert r.confidence == "low" and r.score <= 74


def test_related_skills_count():
    assert "sql" in taxonomy.expand(["postgresql"]) and "postgresql" not in taxonomy.expand(["sql"])


def test_short_skill_names_do_not_match_ordinary_words():
    found = taxonomy.find_skills("We go the extra mile. Contact R&D. Grade C building. Swift response.")
    assert not {"go", "r", "c", "swift"} & set(found)
    assert {"c++", "c#", "node.js", "go"} <= set(taxonomy.find_skills("C++, C#, Node.js, and Go programming"))


@pytest.mark.parametrize("text,want", [
    ("3-5 years of experience", (3, 5)), ("Experience: 5+ yrs", (5, None)), ("minimum 2 years experience in sales", (2, None)),
    ("We have 20 years of experience in the market", (None, None)), ("Freshers can apply", (0, 1)), ("Founded 10 years ago.\n4 to 7 years' experience", (4, 7)),
    ("no numbers here", (None, None))])
def test_experience_reading(text, want):
    assert job_text.experience_required(text) == want


@pytest.mark.parametrize("text,want", [
    ("₹12-18 LPA", (1200000, 1800000, "INR")), ("$80k - $120k", (80000, 120000, "USD")), ("€3.000 per month", (36000, None, "EUR")),
    ("INR 5,00,000 - 9,00,000", (500000, 900000, "INR")), ("Competitive", (None, None, None)), ("$40 - $60 per hour", (83200, 124800, "USD"))])
def test_salary_reading(text, want):
    assert job_text.parse_salary(text) == want


def test_html_is_reduced_to_text():
    out = job_text.html_to_text("&lt;p&gt;Hello <b>you</b>&lt;/p&gt;<script>alert(1)</script><ul><li>One</li></ul>")
    assert "<" not in out and "alert" not in out and "- One" in out


def test_company_boilerplate_is_not_a_requirement():
    r = job_text.requirements("Python Developer", "Use Python daily.\nOur recruitment team follows strict compliance and accounting rules.", "Pune")
    assert [s.name for s, _ in r.skills] == ["Python"]
    r = job_text.requirements("Payroll Executive", "Run payroll processing each month. Payroll and GST filing. GST returns. Good communication.", "Pune")
    assert {s.name: q for s, q in r.skills} == {"Payroll": True, "Taxation": True, "Communication": False}


def test_title_similarity():
    assert titles.similarity("Python Developer", "Senior Python Engineer") >= 90
    assert titles.similarity("Data Analyst", "Sales Executive") < 30


def test_resume_reading():
    r = resume.parse_with_rules(RESUME, date(2026, 12, 29))
    assert (r.full_name, r.email, r.location) == ("Ravi Kumar", "ravi.k@example.com", "Hyderabad, India")
    assert r.experience_years == 5.0
    assert [w.company for w in r.work_history] == ["Acme Payments Pvt Ltd", "Globex Technologies"]
    assert {"Python", "Django", "PostgreSQL", "Docker", "Odoo"} <= set(r.technical_skills)
    assert r.education[0].year == "2019" and r.certifications == ["AWS Certified Developer Associate"]


def test_overlapping_jobs_are_not_counted_twice():
    assert resume.total_years([((2020, 1), (2021, 12)), ((2021, 1), (2022, 12))]) == 3.0


def test_ai_output_is_checked_against_the_resume():
    made_up = resume.Extracted(full_name="Ravi Kumar", technical_skills=["Python", "Rust", "Kubernetes"], certifications=["PhD in Physics", "AWS Certified Developer Associate"],
                               work_history=[resume.Work(title="CTO", company="Google")], email="other@example.com")
    r = resume.ground(made_up, RESUME)
    assert r.technical_skills == ["Python"] and r.certifications == ["AWS Certified Developer Associate"] and not r.work_history and not r.email
