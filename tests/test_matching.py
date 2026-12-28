"""Matching: Claude's labels are checked by code, and the score arithmetic is right."""

from datetime import date

import pytest

from ai.client import AIError
from ai.shapes import JobMatch, RequirementMatch
from career import store
from career.timeline import in_words, month_number, months_in, total_months
from db.database import session_scope
from db.models import APPROVED, DRAFT, Experience, Job, Match, Requirement
from jobs import job_store, matching
from tests.conftest import PretendClaude


def add_fact(wording, skills=(), **changes):
    return store.add_fact_by_hand(**{**dict(wording=wording, experience_id=None, work_area="",
                                            category="achievement", skills=list(skills)), **changes})


def make_job(*requirements) -> int:
    """Each requirement is (wording, importance, skills)."""
    with session_scope() as session:
        job = Job(title="Data Analyst", company="Example Mart", text="x", fingerprint="x", status="checked")
        job.requirements = [Requirement(wording=w, importance=i, kind="technical", skills="\n".join(s), job_text=w)
                            for w, i, s in requirements]
        session.add(job)
        session.flush()
        return job.id


def label(name, level, *evidence):
    return RequirementMatch(requirement=name, level=level, evidence=list(evidence), explanation="Because.", missing="")


def match(job_id, *labels):
    claude = PretendClaude(JobMatch(matches=list(labels)))
    matching.match_job(job_id, client=claude)
    return [r.match for r in job_store.get_job(job_id).requirements], claude


def test_a_match_shows_the_facts_behind_it():
    add_fact("Built SQL reports.", ["SQL"])
    [result], _ = match(make_job(("Strong SQL", "must", ["SQL"])), label("R1", "strong", "F-001"))
    assert (result.level, [f.code for f in result.facts], result.code_note) == ("strong", ["F-001"], "")


def test_only_approved_facts_are_sent_and_accepted():
    add_fact("Built SQL reports.")
    add_fact("Secretly built rockets.")
    store.set_fact_status([2], DRAFT)
    [result], claude = match(make_job(("Rockets", "must", [])), label("R1", "strong", "F-002", "F-999"))
    assert "rockets." not in str(claude.requests[0]["messages"])
    assert result.level == "gap" and result.facts == [] and "without citing" in result.code_note


def test_code_points_out_where_it_disagrees_with_claude():
    add_fact("Ran A/B tests in SQL.", ["A/B tests"])
    store.add_skill("Excel", "")
    results, _ = match(
        make_job(("SQL", "must", ["SQL"]), ("A/B testing", "must", ["A/B testing"]), ("Tableau", "must", ["Tableau"]),
                 ("Excel", "must", ["Excel"]), ("Java", "must", ["Java"])),
        label("R1", "gap"), label("R2", "gap"), label("R3", "strong", "F-001"), label("R4", "gap"), label("R5", "gap"))
    notes = [r.code_note for r in results]
    assert "F-001 names SQL" in notes[0] and "F-001 names A/B testing" in notes[1]
    assert "no approved fact names Tableau" in notes[2]
    assert "Excel is on your approved skills list" in notes[3]
    assert notes[4] == ""


def test_one_of_several_accepted_tools_is_enough():
    add_fact("Built Tableau reports.", ["Tableau"])
    results, _ = match(make_job(("Tableau or Power BI", "must", ["Tableau", "Power BI"]),
                                ("Tableau and Power BI", "must", ["Tableau", "Power BI"]),
                                ("Looker or Power BI", "must", ["Looker", "Power BI"])),
                       label("R1", "strong", "F-001"), label("R2", "strong", "F-001"), label("R3", "strong", "F-001"))
    assert results[0].code_note == "" and "Power BI" in results[1].code_note and "Looker" in results[2].code_note


def test_too_few_years_are_pointed_out():
    job = store.add_experience(organisation="Acme", start_date="01/2020", end_date="12/2021", kind="job", status=APPROVED)
    add_fact("Built reports.", experience_id=job)
    results, claude = match(make_job(("3-5 years of analytics", "must", []), ("2+ years of analytics", "must", [])),
                            label("R1", "strong", "E-01"), label("R2", "strong", "E-01"))
    assert "asks for 3 years" in results[0].code_note and "2 years." in results[0].code_note
    assert results[1].code_note == "" and results[1].experiences[0].organisation == "Acme"
    assert "2 years in total" in claude.requests[0]["messages"][0]["content"]


def test_a_job_you_have_not_confirmed_is_not_used_for_years():
    job = store.add_experience(organisation="Acme", start_date="01/2020", end_date="12/2021", kind="job", status=DRAFT)
    add_fact("Built reports.", experience_id=job)
    [result], claude = match(make_job(("2 years", "must", [])), label("R1", "strong", "E-01"))
    assert result.level == "gap"
    assert "01/2020" not in claude.requests[0]["messages"][0]["content"]


def test_a_skipped_requirement_is_asked_for_again_then_refused():
    add_fact("Built SQL reports.")
    job = make_job(("SQL", "must", []), ("Python", "nice", []))
    half = JobMatch(matches=[label("R1", "strong", "F-001")])
    full = JobMatch(matches=[label("R1", "strong", "F-001"), label("R2", "gap")])
    claude = PretendClaude(half, full)
    matching.match_job(job, client=claude)
    assert "R2" in claude.requests[1]["messages"][0]["content"].split("could not be used")[1]
    with pytest.raises(AIError):
        matching.match_job(job, client=PretendClaude(half, half))
    assert matching.fit_score(job_store.get_job(job)).percent == 75      # the earlier result is still there


def test_matching_needs_an_approved_fact():
    with pytest.raises(AIError, match="Approve"):
        matching.match_job(make_job(("SQL", "must", [])), client=PretendClaude())


def test_a_match_goes_out_of_date_when_facts_or_requirements_change():
    add_fact("Built SQL reports.")
    job_id = make_job(("SQL", "must", []))
    match(job_id, label("R1", "strong", "F-001"))
    assert not matching.is_out_of_date(job_store.get_job(job_id))
    add_fact("Ran the weekly stock meeting.")
    assert matching.is_out_of_date(job_store.get_job(job_id))
    match(job_id, label("R1", "strong", "F-001"))
    assert not matching.is_out_of_date(job_store.get_job(job_id))
    job_store.add_requirement(job_id, "Python", "nice", "technical")
    job = job_store.get_job(job_id)
    assert matching.is_out_of_date(job) and matching.fit_score(job) is None


def test_the_score_matches_the_worked_example_in_the_plan():
    # Six must-haves (4 strong, 1 partial, 1 gap) and four nice-to-haves (1 strong, 2 partial, 1 gap).
    levels = [("must", x) for x in ("strong",) * 4 + ("partial", "gap")]
    levels += [("nice", x) for x in ("strong", "partial", "partial", "gap")]
    job = Job(requirements=[Requirement(importance=i, match=Match(level=x)) for i, x in levels])
    fit = matching.fit_score(job)
    assert (fit.earned, fit.possible, fit.percent) == (15.5, 22, 70)
    job.requirements[5].importance = "nice"
    assert matching.fit_score(job).percent == 78        # 15.5 of 20, rounded half up


@pytest.mark.parametrize("text, years", [
    ("3-5 years of SQL", 3), ("2+ years", 2), ("at least five years", 5), ("4 to 6 yrs", 4), ("20 stores", 0)])
def test_years_asked_for_are_read(text, years):
    assert matching.years_asked(text) == years


TODAY = date(2024, 6, 15)


@pytest.mark.parametrize("text, expected", [
    ("03/2022", (2022, 3)), ("2022-03", (2022, 3)), ("Mar 2022", (2022, 3)), ("September 2021", (2021, 9)),
    ("Present", (2024, 6)), ("2022", None), ("13/2022", None), ("", None)])
def test_dates_are_read(text, expected):
    assert month_number(text, TODAY) == (expected and expected[0] * 12 + expected[1])


def test_months_in_two_jobs_at_once_count_once():
    first = Experience(start_date="01/2022", end_date="12/2022")
    second = Experience(start_date="07/2022", end_date="Present")
    unclear = Experience(start_date="2019", end_date="2020")
    assert total_months([first, second, unclear], TODAY) == 30 and months_in(unclear, TODAY) == set()
    assert (in_words(30), in_words(12), in_words(1)) == ("2 years 6 months", "1 year", "1 month")
