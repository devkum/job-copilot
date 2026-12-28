"""Resume to draft facts, including replies where Claude gets things wrong."""

import pytest

import config
from ai.shapes import FoundExperience, FoundFact, FoundSkill, OtherLine, ResumeReading, SkillInFact
from career import store
from career.files import FileProblem
from career.resume_reader import add_resume
from db.models import APPROVED, DRAFT
from tests.conftest import PretendClaude


def named(written, skill=None) -> SkillInFact:
    return SkillInFact(written=written, skill=skill or written)


def reading(**changes) -> ResumeReading:
    """A correct reading of the sample resume. Tests change one part to plant a mistake."""
    parts = dict(
        headline_lines=[], summary_lines=[],
        experiences=[FoundExperience(ref=1, kind="job", organisation="Acme Foods", title="Data Analyst",
                                     location="Pune, India", start_date="03/2022", end_date="04/2024", lines=[6])],
        facts=[
            FoundFact(lines=[8], experience_ref=1, work_area="Reporting", category="achievement", skills=[named("SQL")]),
            FoundFact(lines=[10], experience_ref=1, work_area="Pricing", category="responsibility", skills=[named("Python")]),
            FoundFact(lines=[11], experience_ref=1, work_area="Pricing", category="responsibility", skills=[]),
        ],
        skills=[FoundSkill(name=n, group="Data", line=4) for n in ("SQL", "Python", "Tableau")],
        other_lines=[OtherLine(line=n, reason="contact details") for n in (1, 2)]
                    + [OtherLine(line=n, reason="heading") for n in (3, 5, 7, 9)],
    )
    return ResumeReading(**{**parts, **changes})


def test_facts_are_exact_copies_and_start_as_drafts(sample_docx):
    report = add_resume("cv.docx", sample_docx, client=PretendClaude(reading()))
    facts = store.list_facts()
    assert (report.new_facts, report.new_skills, report.unplaced) == (3, 3, [])
    assert facts[0].wording == "Built a sales dashboard in SQL that cut weekly reporting from 5 hours to 1."
    assert {f.status for f in facts} == {DRAFT}
    assert [f.work_area for f in facts] == ["Reporting", "Pricing", "Pricing"]
    assert facts[0].experience.label == "Data Analyst, Acme Foods"
    assert facts[0].code == "F-001" and facts[0].source.name == "cv.docx"
    assert len(list(config.UPLOADS_DIR.iterdir())) == 1


def test_a_skipped_bullet_is_reported(sample_docx):
    report = add_resume("cv.docx", sample_docx, client=PretendClaude(reading(facts=reading().facts[:2])))
    assert report.unplaced == ["Trained three new analysts."]


def test_details_the_resume_does_not_contain_are_dropped(sample_docx):
    wrong = reading().experiences[0].model_copy(update={"end_date": "12/2025", "title": "Head of Data"})
    facts = [reading().facts[0].model_copy(update={"skills": [named("SQL"), named("Tableau")], "work_area": "Leadership"})]
    skills = [FoundSkill(name="Snowflake", group="Data", line=4)]
    add_resume("cv.docx", sample_docx, client=PretendClaude(reading(experiences=[wrong], facts=facts, skills=skills)))
    job, fact = store.list_experiences()[0], store.list_facts()[0]
    assert (job.end_date, job.title, job.start_date) == ("", "", "03/2022")
    assert [s.name for s in fact.skills] == ["SQL"] and fact.work_area == ""
    assert "Snowflake" not in [s.name for s in store.list_skills()]


def test_a_fact_uses_the_skills_sections_spelling(sample_docx):
    facts = [reading().facts[0].model_copy(update={"skills": [named("sales dashboard", "Tableau"),
                                                              named("weekly reporting", "Reporting tools")]})]
    add_resume("cv.docx", sample_docx, client=PretendClaude(reading(facts=facts)))
    # "Tableau" is in the skills section, so that name is used. "Reporting tools" isn't, so the resume's own words are.
    assert {s.name for s in store.list_facts()[0].skills} == {"SQL", "Tableau", "weekly reporting"}


def test_bad_line_numbers_and_unknown_jobs_do_not_break_it(sample_docx):
    facts = [FoundFact(lines=[99, -1, 0], experience_ref=1, work_area="", category="project", skills=[]),
             FoundFact(lines=[11], experience_ref=7, work_area="", category="project", skills=[])]
    report = add_resume("cv.docx", sample_docx, client=PretendClaude(reading(facts=facts)))
    assert report.new_facts == 1 and len(report.unplaced) == 2
    assert "Not linked" in store.list_facts()[0].warning


def test_same_file_twice_is_refused_without_calling_claude(sample_docx):
    add_resume("cv.docx", sample_docx, client=PretendClaude(reading()))
    claude = PretendClaude()
    with pytest.raises(FileProblem, match="already"):
        add_resume("copy.docx", sample_docx, client=claude)
    assert claude.requests == []


def test_a_newer_resume_only_adds_what_changed(sample_docx):
    add_resume("cv.docx", sample_docx, client=PretendClaude(reading()))
    store.set_fact_status([1, 2, 3], APPROVED)
    newer = "\n".join(["x"] * 5 + ["Data Analyst (Acme Foods) Pune, India 03/2022 - 04/2024", "Reporting",
                      "Built a sales dashboard in SQL that cut weekly reporting from 5 hours to 1.", "Pricing",
                      "Supported the pricing team with Python scripts and SQL.", "Ran the weekly stock meeting."])
    report = add_resume("cv2.txt", newer.encode(), client=PretendClaude(reading(skills=[])))
    facts = store.list_facts()
    assert (report.already_saved, report.new_facts) == (1, 2)
    assert "Very similar to F-002" in facts[3].warning
    assert len(store.list_experiences()) == 1
    assert [f.status for f in facts] == [APPROVED] * 3 + [DRAFT] * 2


def test_contact_details_are_found_by_code_and_never_overwritten(sample_docx):
    store.save_profile(full_name="Asha E.")
    add_resume("cv.docx", sample_docx, client=PretendClaude(reading()))
    profile = store.get_profile()
    assert profile.full_name == "Asha E."
    assert (profile.email, profile.phone) == ("asha@example.com", "+91 98765 43210")
    assert profile.linkedin == "linkedin.com/in/asha-example"
