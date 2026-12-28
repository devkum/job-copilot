"""A newer resume: what was reworded or is gone waits for your decision, and nothing changes by itself."""

from ai.shapes import FoundExperience, FoundFact, ResumeReading
from career import resume_changes, store
from career.resume_reader import add_resume
from db.models import APPROVED, REMOVED
from tests.conftest import PretendClaude

HEADING = "Data Analyst (Acme Foods) 03/2022 - Present"
OLD = [HEADING, "Built a sales dashboard in SQL for the store teams.", "Supported pricing with weekly reports.",
       "Trained three new analysts."]


def upload(lines, name="cv.txt", end="Present", skip=()):
    """Claude reads line 1 as the job and every other line as a fact, except the ones it skips."""
    reading = ResumeReading(
        headline_lines=[], summary_lines=[], skills=[], other_lines=[],
        experiences=[FoundExperience(ref=1, kind="job", organisation="Acme Foods", title="Data Analyst", location="",
                                     start_date="03/2022", end_date=end, lines=[1])],
        facts=[FoundFact(lines=[n], experience_ref=1, work_area="", category="achievement", skills=[])
               for n in range(2, len(lines) + 1) if n not in skip])
    return add_resume(name, "\n".join(lines).encode(), client=PretendClaude(reading))


def first_resume():
    upload(OLD)
    store.set_fact_status([1, 2, 3], APPROVED)


def changes():
    return {c.kind: c for c in resume_changes.open_changes()}


def test_reworded_gone_and_new_are_told_apart_and_nothing_changes_yet():
    first_resume()
    report = upload([HEADING.replace("Present", "05/2024"), OLD[1], "Supported pricing with weekly reports in Python.",
                     "Ran the monthly stock review."], end="05/2024")
    found = changes()
    assert (report.already_saved, report.new_facts, report.changes) == (1, 1, 3)
    assert (found["changed"].fact.code, found["gone"].fact.code, found["end date"].new_text) == ("F-002", "F-003", "05/2024")
    assert [f.wording for f in store.list_facts(APPROVED)] == OLD[1:]
    assert store.list_experiences()[0].end_date == "Present"


def test_accepting_keeps_the_facts_id_and_updates_it():
    first_resume()
    store.add_skill("Python", "Data")
    upload([HEADING, OLD[1], "Supported pricing with weekly reports in Python."])
    for change in resume_changes.open_changes():
        resume_changes.accept(change.id)
    reworded = store.list_facts(APPROVED)[1]
    assert (reworded.code, reworded.wording) == ("F-002", "Supported pricing with weekly reports in Python.")
    assert reworded.original_wording == OLD[2] and [s.name for s in reworded.skills] == ["Python"]
    assert [f.code for f in store.list_facts(REMOVED)] == ["F-003"]
    assert resume_changes.open_changes() == []


def test_something_you_kept_is_not_raised_again():
    first_resume()
    upload(OLD[:3], name="v2.txt")
    resume_changes.keep(changes()["gone"].id)
    upload([*OLD[:3], "Ran the monthly stock review."], name="v3.txt")
    assert changes() == {} and len(store.list_facts(APPROVED)) == 3


def test_a_bullet_claude_skipped_is_not_called_gone():
    first_resume()
    upload([*OLD, "Ran the monthly stock review."], skip=[4])
    assert changes() == {}


def test_facts_that_never_were_on_a_resume_are_not_called_gone():
    first_resume()
    store.add_fact_by_hand(wording="Spoke at a data meetup.", experience_id=None, work_area="",
                           category="achievement", skills=[])
    upload([*OLD, "Ran the monthly stock review."])
    assert changes() == {}


def test_a_new_summary_waits_for_you():
    store.save_profile(summary="Analyst who likes pricing.")
    first_resume()
    reading = ResumeReading(headline_lines=[], summary_lines=[1], skills=[], other_lines=[], experiences=[], facts=[])
    add_resume("v2.txt", ("Analyst who likes operations.\n" + "\n".join(OLD)).encode(), client=PretendClaude(reading))
    assert store.get_profile().summary == "Analyst who likes pricing."
    resume_changes.accept(changes()["summary"].id)
    assert store.get_profile().summary == "Analyst who likes operations."
