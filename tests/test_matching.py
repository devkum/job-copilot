"""Matching: Claude's labels are checked by code, and the score arithmetic is right."""

from datetime import date

import pytest

from ai.client import AIError
from ai.shapes import JobMatch, RequirementMatch
from career import store
from career.timeline import in_words, month_number, months_in, total_months
from db.database import session_scope
from db.models import APPROVED, DRAFT, Experience, Job, Match, Requirement
from db.settings import set_daily_limit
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
    assert "2 years in total" in claude.sent()


def test_a_job_you_have_not_confirmed_is_not_used_for_years():
    job = store.add_experience(organisation="Acme", start_date="01/2020", end_date="12/2021", kind="job", status=DRAFT)
    add_fact("Built reports.", experience_id=job)
    [result], claude = match(make_job(("2 years", "must", [])), label("R1", "strong", "E-01"))
    assert result.level == "gap"
    assert "01/2020" not in claude.sent()


def test_a_skipped_requirement_is_asked_for_again_then_refused():
    add_fact("Built SQL reports.")
    job = make_job(("SQL", "must", []), ("Python", "nice", []))
    half = JobMatch(matches=[label("R1", "strong", "F-001")])
    full = JobMatch(matches=[label("R1", "strong", "F-001"), label("R2", "gap")])
    claude = PretendClaude(half, full)
    matching.match_job(job, client=claude)
    assert "R2" in claude.sent(1).split("could not be used")[1]
    with pytest.raises(AIError):
        matching.match_job(job, client=PretendClaude(half, half), everything=True)
    assert matching.fit_score(job_store.get_job(job)).percent == 75      # the earlier result is still there


def test_matching_needs_an_approved_fact():
    with pytest.raises(AIError, match="Approve"):
        matching.match_job(make_job(("SQL", "must", [])), client=PretendClaude())


def waiting(job_id):
    return [r.wording for r in matching.to_match(job_store.get_job(job_id))]


def edit_fact(number, wording):
    store.update_fact(number, wording=wording, experience_id=None, work_area="", category="achievement", skills=[],
                      notes="")


def test_only_requirements_a_change_could_affect_are_matched_again():
    add_fact("Built SQL reports.")
    add_fact("Trained two analysts.")
    job_id = make_job(("SQL", "must", []), ("Mentoring", "must", []), ("Python", "nice", []))
    assert waiting(job_id) == ["SQL", "Mentoring", "Python"]
    match(job_id, label("R1", "strong", "F-001"), label("R2", "strong", "F-002"), label("R3", "gap"))
    assert waiting(job_id) == []

    # A new fact can't weaken a strong match, but it might fill the gap.
    add_fact("Wrote Python scripts.")
    assert waiting(job_id) == ["Python"]
    results, claude = match(job_id, label("R1", "strong", "F-003"))
    assert "Mentoring" not in claude.sent() and [r.level for r in results] == ["strong"] * 3
    assert results[0].facts[0].code == "F-001" and waiting(job_id) == []

    # An edited fact affects what cites it. A removed one does too, and nothing else.
    edit_fact(2, "Trained one analyst.")
    assert waiting(job_id) == ["Mentoring"]
    match(job_id, label("R1", "partial", "F-002"))
    store.set_fact_status([1], DRAFT)
    assert waiting(job_id) == ["SQL"]


def test_a_removed_fact_nobody_cited_changes_nothing():
    add_fact("Built SQL reports.")
    add_fact("Ran the stock meeting.")
    job_id = make_job(("SQL", "must", []), ("Python", "nice", []))
    match(job_id, label("R1", "strong", "F-001"), label("R2", "gap"))
    store.set_fact_status([2], DRAFT)
    assert waiting(job_id) == []
    claude = PretendClaude()
    matching.match_job(job_id, client=claude)
    assert claude.requests == []


def test_a_new_requirement_is_matched_on_its_own():
    add_fact("Built SQL reports.")
    job_id = make_job(("SQL", "must", []))
    match(job_id, label("R1", "strong", "F-001"))
    job_store.add_requirement(job_id, "Python", "nice", "technical")
    assert waiting(job_id) == ["Python"] and matching.fit_score(job_store.get_job(job_id)) is None


def test_your_facts_come_first_and_are_the_same_for_every_job():
    add_fact("Built SQL reports.")
    sent = []
    for wording in ("SQL", "Python"):
        _, claude = match(make_job((wording, "must", [])), label("R1", "gap"))
        sent.append(claude.requests[0]["messages"][0]["content"])
    assert sent[0][0] == sent[1][0] and "cache_control" in sent[0][0] and sent[0][1] != sent[1][1]


def test_many_jobs_keep_going_after_one_bad_reply_and_stop_at_the_limit():
    add_fact("Built SQL reports.")
    jobs = [make_job(("SQL", "must", [])) for _ in range(3)]
    good = JobMatch(matches=[label("R1", "strong", "F-001")])
    assert "Not matched: 1" in matching.match_many(jobs, client=PretendClaude(good, "bad", "bad", good))
    assert [waiting(j) for j in jobs] == [[], ["SQL"], []]
    set_daily_limit(0.0001)
    assert "Stopped after 0 of 1" in matching.match_many([jobs[1]], client=PretendClaude())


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
