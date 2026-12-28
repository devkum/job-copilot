"""The tracker: applied jobs are frozen, open ones follow your facts, and older databases keep their data."""

import sqlite3
from datetime import date, timedelta

import pytest

import config
from ai.client import AIError
from ai.shapes import PastePart, PostSplit
from career import store
from career.files import FileProblem
from db import database
from db.models import DRAFT
from db.settings import set_daily_limit
from jobs import job_store, matching, tracker
from jobs.job_reader import Post, add_many, split_posts
from tests.conftest import PretendClaude
from tests.test_jobs import POST, details, reading, rows, save
from tests.test_matching import add_fact, label, make_job, match

TODAY = date.today()


def tracked(job_id):
    return next(job for job in tracker.list_tracked() if job.id == job_id)


def matched_job():
    add_fact("Built SQL reports.", ["SQL"])
    job_id = make_job(("SQL", "must", ["SQL"]), ("Python", "nice", ["Python"]))
    match(job_id, label("R1", "strong", "F-001"), label("R2", "gap"))
    return job_id


def test_an_applied_job_stays_as_it_was_while_an_open_one_is_marked():
    applied = matched_job()
    still_open = make_job(("SQL", "must", ["SQL"]))
    match(still_open, label("R1", "strong", "F-001"))
    tracker.record_application(applied, TODAY, file=("cv.docx", b"the resume I sent"))
    before = job_store.get_job(applied).applied_record

    store.update_fact(1, wording="Something else.", experience_id=None, work_area="", category="project", skills=[],
                      notes="")
    store.set_fact_status([1], DRAFT)
    job = job_store.get_job(applied)
    assert job.applied_record == before
    assert tracker.applied_record(job)["requirements"][0]["evidence"] == ["F-001  Built SQL reports."]
    assert (tracked(applied).fit, tracked(applied).to_match) == (75, 0)
    assert tracked(still_open).to_match == 1
    assert tracker.sent_resume(job) == ("cv.docx", b"the resume I sent")


def test_an_applied_job_refuses_edits_and_matching():
    job_id = matched_job()
    tracker.record_application(job_id, TODAY)
    job, claude = job_store.get_job(job_id), PretendClaude()
    with pytest.raises(ValueError, match="kept"):
        job_store.save_details(job_id, details(job), rows(job))
    with pytest.raises(ValueError, match="kept"):
        job_store.add_requirement(job_id, "Java", "must", "technical")
    with pytest.raises(AIError, match="kept"):
        matching.match_job(job_id, client=claude, everything=True)
    with pytest.raises(ValueError, match="already"):
        tracker.record_application(job_id, TODAY)
    assert claude.requests == []


def test_stages_follow_applying_and_a_mistake_can_be_undone():
    job_id = make_job(("SQL", "must", []))
    with pytest.raises(ValueError, match="applied first"):
        tracker.set_stage(job_id, "interview")
    with pytest.raises(ValueError, match="future"):
        tracker.record_application(job_id, TODAY + timedelta(days=1))
    tracker.record_application(job_id, TODAY - timedelta(days=30))
    job = tracked(job_id)
    assert job.stage == "applied" and job.next_step_on == TODAY + timedelta(days=config.FOLLOW_UP_DAYS)
    tracker.set_stage(job_id, "interview")
    tracker.set_stage(job_id, "rejected")
    assert tracked(job_id).next_step_on is None
    assert [e.what for e in tracker.history(job_id)][1:] == ["Interview", "Rejected"]
    tracker.undo_application(job_id)
    assert tracked(job_id).is_open and job_store.get_job(job_id).applied_record == ""


def test_a_next_step_is_due_on_its_day():
    job_id = make_job(("SQL", "must", []))
    with pytest.raises(ValueError, match="date"):
        tracker.save_plan(job_id, "Call Priya", None, "")
    tracker.save_plan(job_id, "Call Priya", TODAY + timedelta(days=1), "Met at a meetup")
    assert not tracked(job_id).is_due and "meetup" in tracked(job_id).search_text
    tracker.save_plan(job_id, "Call Priya", TODAY, "")
    assert tracked(job_id).is_due


def test_the_free_first_look_counts_skills_your_facts_name():
    add_fact("Built SQL reports.", ["SQL"])
    job = tracked(make_job(("SQL and Python", "must", ["SQL", "Python"]), ("sql", "nice", ["sql"])))
    assert (job.skills_shown, job.skills_asked, job.fit, job.to_match) == (1, 2, None, 2)


def test_the_list_agrees_with_the_job_page_about_what_is_out_of_date():
    job_id = matched_job()
    add_fact("Wrote Python scripts.")
    assert tracked(job_id).to_match == len(matching.to_match(job_store.get_job(job_id))) == 1
    assert tracked(job_id).fit == 75


def test_a_job_shows_what_it_cost():
    assert tracked(save()).cost == pytest.approx(0.00035)      # 1000 x $0.10 + 500 x $0.50, per million


# --- Several posts in one paste --------------------------------------------------------

LINK = "https://example.com/jobs/1"
SECOND = POST.replace("Data Analyst", "Pricing Analyst")
PASTE = f"Home  Jobs  Sign in\n{LINK}\n{POST}\n\n{SECOND}"
FIRST_LINES = len([line for line in f"{LINK}\n{POST}".splitlines() if line.strip()])


def split(*parts):
    """Each part is its title and first line. A part without a title is not a job."""
    return PostSplit(parts=[PastePart(title=t, first_line=n, kind="job" if t else "other") for t, n in parts])


def test_a_paste_is_cut_at_the_lines_claude_points_to():
    reply = split(("", 1), ("Data Analyst", 2), ("Pricing Analyst", FIRST_LINES + 2))
    menu, first, second = split_posts(PASTE, client=PretendClaude(reply))
    assert menu.text == "Home  Jobs  Sign in" and not menu.is_job
    assert first.text.startswith("Data Analyst\nExample Mart") and first.link == LINK and LINK not in first.text
    assert second.text.startswith("Pricing Analyst") and second.link == "" and "Sign in" not in first.text


def test_impossible_line_numbers_are_asked_for_again():
    claude = PretendClaude(split(("A", 5), ("B", 5)), split(("A", 1), ("B", 999)))
    with pytest.raises(AIError):
        split_posts(PASTE, client=claude)
    assert "later than the one before" in claude.sent(1)


def test_no_line_is_ever_lost():
    """Even if Claude skips the start and overlooks the second job, its text is still there to see."""
    for reply in (split(("Data Analyst", 2)), split(("Data Analyst", 1), ("", FIRST_LINES + 2))):
        parts = split_posts(PASTE, client=PretendClaude(reply))
        kept = "\n".join(line for part in parts for line in (part.link, part.text) if line)
        assert sorted(kept.splitlines()) == sorted(line.strip() for line in PASTE.splitlines() if line.strip())


def test_a_list_of_links_is_refused_for_free():
    claude = PretendClaude()
    with pytest.raises(FileProblem, match="only links"):
        split_posts("https://example.com/1\nhttps://example.com/2", client=claude)
    assert claude.requests == []


def test_one_bad_post_does_not_stop_the_others():
    posts = [Post("A", POST), Post("Again", POST), Post("Short", "Too short"), Post("B", SECOND)]
    saved, left = add_many(posts, client=PretendClaude(reading(), reading(title="Pricing Analyst")))
    assert len(saved) == 2 and [p.title for p in left] == ["Again", "Short"]
    assert "already saved" in left[0].problem and "too short" in left[1].problem


def test_the_daily_limit_keeps_the_rest_for_later():
    set_daily_limit(0.0003)
    claude = PretendClaude(reading(), reading())
    saved, left = add_many([Post("A", POST), Post("B", SECOND), Post("C", POST + "C")], client=claude)
    assert (len(saved), [p.title for p in left], len(claude.requests)) == (1, ["B", "C"], 1)
    assert all("limit" in p.problem for p in left)


# --- Databases from earlier versions ---------------------------------------------------

NEW_JOB_COLUMNS = ("matched_facts", "matched_model", "stage", "notes", "next_step", "next_step_on", "applied_on",
                   "applied_fit", "applied_record")


def make_it_step_2(mark: str) -> None:
    """Take away what step 3 added, and set the one fingerprint that step 2 used."""
    with sqlite3.connect(config.DATABASE_PATH) as old:
        for table in ("setting", "resume_change", "job_event"):
            old.execute(f"DROP TABLE {table}")
        old.execute("DROP INDEX ix_ai_usage_job_id")
        for column in ("cache_read_tokens", "cache_write_tokens", "job_id"):
            old.execute(f"ALTER TABLE ai_usage DROP COLUMN {column}")
        for column in NEW_JOB_COLUMNS:
            old.execute(f"ALTER TABLE job DROP COLUMN {column}")
        old.execute("UPDATE job SET matched_mark = ?", (mark,))
    old.close()


@pytest.mark.parametrize("still_fits, waiting", [(True, 0), (False, 2)])
def test_a_step_2_database_keeps_its_jobs_and_matches(still_fits, waiting):
    job_id = matched_job()
    job = job_store.get_job(job_id)
    mark = matching.fingerprint(matching._describe_career(matching.approved_career())
                                + matching._describe_requirements(job.requirements))
    make_it_step_2(mark if still_fits else "an older mark")
    database.connect(config.DATABASE_PATH)
    matching.keep_old_matches()
    job = tracked(job_id)
    assert (job.stage, job.fit, job.to_match) == ("saved", 75, waiting)
    [backup] = (config.DATABASE_PATH.parent / "backups").iterdir()
    with sqlite3.connect(backup) as copy:
        assert copy.execute("SELECT count(*) FROM job").fetchone() == (1,)
    copy.close()
    database.connect(config.DATABASE_PATH)      # a second start has nothing left to do
    assert len(list((config.DATABASE_PATH.parent / "backups").iterdir())) == 1
