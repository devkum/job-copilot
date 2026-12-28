"""Saving, editing and approving, and that it all survives a restart."""

import io
import zipfile

import pytest

import config
from career import answers, store
from db import database
from db.models import APPROVED, DRAFT, REMOVED


def add(wording="Built SQL reports for 12 stores.", **changes):
    return store.add_fact_by_hand(**{**dict(wording=wording, experience_id=None, work_area="", category="achievement",
                                            skills=["SQL"]), **changes})


def test_everything_survives_a_restart():
    add()
    answers.add_starter_questions()
    first = answers.list_answers()[0]
    answers.save_answer(first.id, "None", False)
    database.connect(config.DATABASE_PATH)       # same as closing and reopening the app
    answers.add_starter_questions()
    fact = store.list_facts(APPROVED)[0]
    assert (fact.wording, fact.metrics, [s.name for s in fact.skills]) == ("Built SQL reports for 12 stores.", "12", ["SQL"])
    assert answers.list_answers()[0].answer == "None"
    assert len(answers.list_answers()) == len(answers.STARTER_QUESTIONS)


def test_editing_keeps_the_original_wording():
    add()
    store.update_fact(1, wording="Built SQL reports for 15 stores.", experience_id=None, work_area="Ops",
                      category="achievement", skills=["sql", "Python"], notes="")
    fact = store.list_facts()[0]
    assert fact.original_wording == "Built SQL reports for 12 stores." and fact.metrics == "15"
    assert [s.name for s in fact.skills] == ["Python", "SQL"]       # "sql" is the same skill as "SQL"


def test_removed_facts_are_hidden_and_their_ids_are_not_reused():
    add()
    store.set_fact_status([1], REMOVED)
    assert store.list_facts() == [] and len(store.list_facts(REMOVED)) == 1
    assert add("Ran the weekly stock meeting.") == "F-002"
    store.set_fact_status([1], DRAFT)
    assert store.list_facts(DRAFT)[0].approved_at is None


def test_a_job_with_facts_cannot_be_removed():
    job = store.add_experience(organisation="Acme", title="Analyst")
    add(experience_id=job)
    with pytest.raises(ValueError):
        store.remove_experience(job)
    store.set_fact_status([1], REMOVED)
    store.remove_experience(job)
    assert store.list_experiences() == []


def test_empty_entries_are_refused():
    for action in (lambda: add("  "), lambda: store.add_experience(organisation=" "), lambda: store.add_skill(" ", ""),
                   lambda: answers.add_question("Pay", " ", "", False)):
        with pytest.raises(ValueError):
            action()


def test_the_same_question_cannot_be_added_twice():
    answers.add_question("Pay", "Expected salary?", "", True)
    with pytest.raises(ValueError):
        answers.add_question("Pay", "expected  salary?", "", True)


def test_a_new_skill_is_linked_to_facts_that_name_it():
    add("Built Tableau reports.", skills=[])
    store.add_skill("Tableau", "Data")
    assert [s.name for s in store.list_facts()[0].skills] == ["Tableau"]


def test_repeated_skills_are_found_and_merged():
    for listed in ("A/B testing", "Google Apps Script", "simulation", "Claude", "Claude Code"):
        store.add_skill(listed, "Listed")
    add("Ran A/B tests and scenario simulations with Apps Script.",
        skills=["A/B tests", "scenario simulations", "Apps Script", "Excel"])
    pairs = store.possible_repeats()
    assert {(keep.name, extra.name) for keep, extra in pairs} == {
        ("A/B testing", "A/B tests"), ("simulation", "scenario simulations"), ("Google Apps Script", "Apps Script")}
    for keep, extra in pairs:
        store.merge_skills(keep.id, extra.id)
    fact = store.list_facts()[0]
    assert [s.name for s in fact.skills] == ["A/B testing", "Excel", "Google Apps Script", "simulation"]
    assert fact.wording == "Ran A/B tests and scenario simulations with Apps Script."
    assert store.possible_repeats() == []


def test_backup_opens_and_holds_the_data(tmp_path):
    add()
    config.UPLOADS_DIR.mkdir()
    (config.UPLOADS_DIR / "cv.txt").write_text("hello")
    with zipfile.ZipFile(io.BytesIO(database.backup_zip())) as archive:
        assert archive.namelist() == ["job_copilot.db", "uploads/cv.txt"]
        archive.extractall(tmp_path / "restored")
    database.connect(tmp_path / "restored" / "job_copilot.db")
    assert len(store.list_facts()) == 1
