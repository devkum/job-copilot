"""Quick add and resume review, with planted false claims."""

import pytest

from ai.client import AIError
from ai.shapes import BetterWording, DraftFact, DraftFacts, FoundIssue, ResumeReview
from career import quick_add, review, store
from db.models import APPROVED, DRAFT
from tests.conftest import PretendClaude


def draft(wording, skills=()):
    return DraftFacts(facts=[DraftFact(wording=wording, work_area="", category="project", skills=list(skills))])


def add(wording, skills=()):
    store.add_fact_by_hand(wording=wording, experience_id=None, work_area="", category="achievement", skills=list(skills))


MATERIAL = quick_add.build_material("Made a stock tracker in Python")
ANSWERS = [("Did it save 90% of the time?", "Yes, some. 4 people use it")]


def test_quick_add_saves_drafts_under_a_new_project():
    claude = PretendClaude(draft("Built a stock tracker in Python used by 4 people.", ["Python"]))
    assert quick_add.save_facts("Quick note", MATERIAL, ANSWERS, None, new_project="Stock tracker", client=claude) == 1
    fact = store.list_facts()[0]
    assert fact.status == DRAFT and fact.warning == ""
    assert fact.experience.organisation == "Stock tracker"
    assert "4 people use it" in fact.source.text


def test_quick_add_flags_planted_claims():
    # 90% was only in Claude's own question, and Tableau was never mentioned.
    claude = PretendClaude(draft("Built a Tableau tracker that saved 90% of the time.", ["Tableau"]))
    quick_add.save_facts("Quick note", MATERIAL, ANSWERS, None, client=claude)
    fact = store.list_facts()[0]
    assert "90%" in fact.warning and "Tableau" in fact.warning
    assert fact.skills == []


def test_a_failed_quick_add_leaves_nothing_behind():
    with pytest.raises(AIError):
        quick_add.save_facts("Quick note", MATERIAL, ANSWERS, None, new_project="X", client=PretendClaude(DraftFacts(facts=[])))
    assert store.list_facts() == [] and store.list_experiences() == []


def issue(fact_id, kind="vague"):
    return FoundIssue(fact_id=fact_id, issue=kind, comment="Unclear.", question="What did you do?")


def test_review_finds_countable_problems_and_ignores_made_up_ids():
    add("word " * 60)
    add("Built weekly reports for the sales team.")
    add("Built weekly reports for the sales teams.")
    review.run_review(client=PretendClaude(ResumeReview(issues=[issue("F-002"), issue("F-999")])))
    assert sorted(n.issue for n in review.open_notes()) == ["near repeat", "too long", "vague"]


def test_accepting_new_wording_changes_the_fact_only_then():
    add("Did reports.")
    review.run_review(client=PretendClaude(ResumeReview(issues=[issue("F-001")])))
    note = review.open_notes()[0]
    review.suggest_wording(note.id, "SQL reports for 12 stores",
                           client=PretendClaude(BetterWording(wording="Built SQL reports for 12 stores, saving 30%.")))
    note = review.open_notes()[0]
    assert store.list_facts()[0].wording == "Did reports."
    assert "30%" in note.warning and "12" not in note.warning
    review.accept_wording(note.id, "Built SQL reports for 12 stores.")
    fact = store.list_facts(APPROVED)[0]
    assert (fact.wording, fact.original_wording) == ("Built SQL reports for 12 stores.", "Did reports.")
    assert "12 stores" in fact.notes and review.open_notes() == []


def test_a_dismissed_comment_does_not_come_back():
    add("Did reports.")
    for _ in range(2):
        review.run_review(client=PretendClaude(ResumeReview(issues=[issue("F-001")])))
        for note in review.open_notes():
            review.dismiss(note.id)
    review.run_review(client=PretendClaude(ResumeReview(issues=[issue("F-001")])))
    assert review.open_notes() == []


def test_skills_without_an_example_are_listed():
    add("Built SQL reports.", ["SQL"])
    store.add_skill("Tableau", "")
    assert review.skills_without_example() == ["Tableau"]
