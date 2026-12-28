"""
career/review.py: looks for weak spots in your main resume and asks questions to fix them.

Code finds what can be counted (long bullets, near repeats, skills with no example), for free.
Claude finds what needs judgement (vague wording, missing results, unclear role, conflicts).
Nothing here changes a fact until you accept the new wording.
"""

from difflib import SequenceMatcher

from sqlalchemy import select

import config
from ai.client import AIError, ask
from ai.shapes import BetterWording, ResumeReview
from career import store
from career.checks import check_wording, mentions
from db.database import session_scope
from db.models import REMOVED, Evidence, ReviewNote


def skills_without_example() -> list[str]:
    """Skills on your list that no fact mentions."""
    return [skill.name for skill in store.list_skills() if not store.active_facts(skill)]


def _countable_issues(facts: list[Evidence]) -> list[ReviewNote]:
    notes = []
    for number, fact in enumerate(facts):
        words = len(fact.wording.split())
        if words > config.LONG_BULLET_WORDS:
            notes.append(ReviewNote(
                evidence_id=fact.id, issue="too long", comment=f"This has {words} words, which is hard to skim.",
                question="Which part matters most, and what could go?"))
        for other in facts[number + 1:]:
            alike = SequenceMatcher(None, fact.wording.lower(), other.wording.lower(), autojunk=False).ratio()
            if alike >= config.SIMILAR_FACT:
                notes.append(ReviewNote(
                    evidence_id=fact.id, issue="near repeat", comment=f"This is very similar to {other.code}.",
                    question="Are these two different pieces of work? If so, what sets this one apart?"))
    return notes


def _describe_for_claude(facts: list[Evidence]) -> str:
    profile = store.get_profile()
    parts = [f"SUMMARY\n{profile.summary or '(none)'}",
             "SKILLS\n" + ", ".join(skill.name for skill in store.list_skills())]
    by_experience: dict[int | None, list[Evidence]] = {}
    for fact in facts:
        by_experience.setdefault(fact.experience_id, []).append(fact)
    for group in by_experience.values():
        job = group[0].experience
        heading = f"{job.label} ({job.start_date} to {job.end_date})" if job else "NOT LINKED TO A JOB"
        rows = [f"{f.code} [{f.work_area or 'general'}] {f.wording}" + (f"\n  Notes: {f.notes}" if f.notes else "")
                for f in group]
        parts.append(heading + "\n" + "\n".join(rows))
    return "\n\n".join(parts)


def run_review(client=None) -> int:
    """Review every fact you haven't removed. Returns the number of open comments."""
    facts = store.list_facts()
    if not facts:
        raise AIError("There are no facts to review yet. Add your resume first.")
    review = ask("review_resume", _describe_for_claude(facts), ResumeReview, client=client)

    by_code = {fact.code: fact for fact in facts}
    notes = _countable_issues(facts) + [
        ReviewNote(evidence_id=by_code[i.fact_id].id, issue=i.issue, comment=i.comment, question=i.question)
        for i in review.issues if i.fact_id in by_code]    # a made-up ID is ignored

    with session_scope() as session:
        # Untouched comments from last time are replaced. Ones you handled are never raised again.
        for old in session.scalars(select(ReviewNote).where(ReviewNote.status == "open", ReviewNote.answer == "")):
            session.delete(old)
        session.flush()
        seen = {(note.evidence_id, note.issue) for note in session.scalars(select(ReviewNote))}
        for note in notes:
            if (note.evidence_id, note.issue) not in seen:
                seen.add((note.evidence_id, note.issue))
                session.add(note)
    return len(open_notes())


def open_notes() -> list[ReviewNote]:
    with session_scope() as session:
        notes = session.scalars(select(ReviewNote).where(ReviewNote.status == "open").order_by(ReviewNote.id))
        return [note for note in notes if note.fact and note.fact.status != REMOVED]


def suggest_wording(note_id: int, answer: str, client=None) -> None:
    """Save your answer and ask Claude for a better version. The fact itself doesn't change yet."""
    if not answer.strip():
        raise AIError("Write an answer first. If you don't know, choose Leave as it is.")
    with session_scope() as session:
        note = session.get(ReviewNote, note_id)
        note.answer = answer.strip()
        fact = note.fact
        question = note.question
    material = (f"CURRENT BULLET\n{fact.wording}\n\nORIGINAL VERSION\n{fact.original_wording}\n\n"
                f"QUESTION\n{question}\n\nTHE PERSON'S ANSWER\n{answer.strip()}")
    better = ask("improve_wording", material, BetterWording, client=client)

    evidence = f"{fact.wording}\n{fact.original_wording}\n{fact.notes}\n{answer}"
    known_skills = [skill.name for skill in store.list_skills(include_removed=True)]
    with session_scope() as session:
        note = session.get(ReviewNote, note_id)
        note.suggestion = " ".join(better.wording.split())
        note.warning = check_wording(note.suggestion, evidence, known_skills)


def accept_wording(note_id: int, wording: str) -> None:
    """Use this wording. Your answer is kept in the fact's notes, because it is what backs up the change."""
    with session_scope() as session:
        note = session.get(ReviewNote, note_id)
        fact, answer = note.fact, note.answer
    notes = f"{fact.notes}\n{answer}".strip() if answer and answer not in fact.notes else fact.notes
    # Link any known skill that the new wording now names.
    skills = [s.name for s in fact.skills] + [s.name for s in store.list_skills() if mentions(s.name, wording)]
    store.update_fact(fact.id, wording=wording, experience_id=fact.experience_id, work_area=fact.work_area,
                      category=fact.category, skills=skills, notes=notes)
    _close(note_id, "done")


def dismiss(note_id: int) -> None:
    _close(note_id, "dismissed")


def _close(note_id: int, status: str) -> None:
    with session_scope() as session:
        session.get(ReviewNote, note_id).status = status
