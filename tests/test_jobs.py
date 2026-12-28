"""Saving a job post: repeats, corrections, and details Claude made up."""

import sqlite3

import pytest

import config
from ai.client import AIError
from ai.shapes import FoundRequirement, JobReading
from career import store
from career.files import FileProblem
from db import database
from db.models import CHECKED, TO_CHECK
from jobs import job_store
from jobs.job_reader import AlreadySaved, add_job, same_link
from tests.conftest import PretendClaude

POST = """Data Analyst
Example Mart
Pune, India

Strong SQL is required.
2+ years of experience as an analyst.
Python is a plus.
""" + "We are a friendly made-up company that sells groceries online. " * 4


def need(wording, *lines, importance="must", skills=()):
    return FoundRequirement(wording=wording, lines=list(lines), importance=importance, kind="technical",
                            skills=list(skills))


def reading(*requirements, **details):
    return JobReading(**{**dict(company="Example Mart", title="Data Analyst", location="Pune, India",
                                employment_type="", seniority="", salary="", experience_needed="2+ years",
                                education=""), **details},
                      requirements=list(requirements) or [need("Strong SQL", 4, skills=["SQL"])])


def save(text=POST, link="", reply=None, **options):
    return add_job(text, link, client=PretendClaude(reply or reading()), **options)


def details(job, **changes):
    return {**{name: getattr(job, name) for name in job_store.DETAILS}, **changes}


def rows(job, **changes):
    return {r.id: {"wording": r.wording, "importance": r.importance, "kind": r.kind, "remove": False, **changes}
            for r in job.requirements}


def test_a_job_is_saved_with_its_full_text_and_waits_for_your_check():
    job = job_store.get_job(save())
    assert (job.title, job.company, job.experience_needed) == ("Data Analyst", "Example Mart", "2+ years")
    assert job.text == POST.strip() and job.status == TO_CHECK
    assert (job.requirements[0].job_text, job.requirements[0].skills) == ("Strong SQL is required.", "SQL")
    assert job.requirements[0].warning == ""


def test_details_and_tools_that_are_not_in_the_post_are_dropped_or_flagged():
    job = job_store.get_job(save(reply=reading(
        need("5+ years of Tableau", 5, skills=["Tableau"]), need("Leads a team", 99), salary="$90,000")))
    invented, no_line = job.requirements
    assert job.salary == "" and invented.skills == ""
    assert "5" in invented.warning and "Tableau" in invented.warning
    assert "which line" in no_line.warning


def test_the_same_post_twice_gives_a_warning_before_claude_is_called():
    first = save()
    claude = PretendClaude(reading())
    with pytest.raises(AlreadySaved) as repeat:
        add_job("\n" + POST.replace("Pune, India", "  pune,  India "), client=claude)
    assert repeat.value.job.id == first and claude.requests == []
    assert save(save_anyway=True) != first


def test_the_same_link_is_recognised_without_its_tracking_parts():
    save(link="https://www.example.com/jobs/view/?id=7&utm_source=mail")
    with pytest.raises(AlreadySaved, match="link"):
        save(POST + "New closing date.", link="https://example.com/jobs/view?id=7&trk=feed")
    assert same_link("https://example.com/jobs?id=7") != same_link("https://example.com/jobs?id=8")


def test_the_same_company_and_title_is_saved_with_a_warning():
    save()
    job = job_store.get_job(save(POST + "Posted on another site."))
    assert "already saved" in job.warning


def test_a_removed_job_does_not_block_saving_it_again():
    first = save()
    job_store.remove_job(first)
    assert job_store.get_job(save()).warning == ""
    job_store.bring_back(first)
    assert len(job_store.list_jobs()) == 2


@pytest.mark.parametrize("text, link", [("https://example.com/job/1", ""), (POST, "javascript:alert(1)")])
def test_unusable_input_is_refused_for_free(text, link):
    claude = PretendClaude(reading())
    with pytest.raises(FileProblem):
        add_job(text, link, client=claude)
    assert claude.requests == []


def test_a_page_that_is_not_a_job_is_not_saved():
    empty = reading()
    empty.requirements = []
    with pytest.raises(AIError):
        save(reply=empty)
    assert job_store.list_jobs() == []


def test_corrections_are_saved_and_the_post_is_not_changed():
    job = job_store.get_job(save(reply=reading(need("Strong SQL", 4), need("Python", 6, importance="nice"))))
    changes = rows(job)
    changes[job.requirements[1].id]["remove"] = True
    changes[job.requirements[0].id].update(wording="Good SQL", importance="nice")
    job_store.save_details(job.id, details(job, title="Analyst II"), changes)
    job = job_store.get_job(job.id)
    assert (job.title, job.status, job.text) == ("Analyst II", CHECKED, POST.strip())
    assert [(r.wording, r.importance) for r in job.requirements] == [("Good SQL", "nice")]


def test_mistakes_in_the_corrections_are_refused():
    job = job_store.get_job(save())
    for wrong, requirements in ((details(job, title=" "), rows(job)), (details(job, url="example"), rows(job)),
                                (details(job), rows(job, wording=None)), (details(job), rows(job, remove=True))):
        with pytest.raises(ValueError):
            job_store.save_details(job.id, wrong, requirements)
    assert job_store.get_job(job.id).status == TO_CHECK


def test_a_step_1_database_keeps_its_data_and_gains_the_new_tables(tmp_path):
    store.add_fact_by_hand(wording="Built SQL reports.", experience_id=None, work_area="", category="achievement",
                           skills=["SQL"])
    # Take the step 2 tables away, which leaves a database as step 1 made it.
    with sqlite3.connect(config.DATABASE_PATH) as old:
        for table in ("match_evidence", "match_experience", "match", "requirement", "job"):
            old.execute(f'DROP TABLE "{table}"')
    database.connect(config.DATABASE_PATH)
    assert store.list_facts()[0].wording == "Built SQL reports."
    assert job_store.get_job(save()).title == "Data Analyst"
