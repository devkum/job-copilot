"""
career/resume_changes.py: what is different in a newer version of your main resume.

New bullets become draft facts, as always. This file handles the rest:
  - reworded: a bullet you already have, in different words
  - gone: a fact that came from an earlier resume and isn't in the new one
  - a new end date, headline or summary
Nothing changes until you decide. A fact keeps its ID when you take its new wording, so every match and
resume that cites it stays connected.
"""

from sqlalchemy import select

from career import store
from career.checks import mentions
from db.database import session_scope
from db.models import REMOVED, Evidence, Profile, ResumeChange, SourceDocument


def _plain(text: str) -> str:
    """Letters and digits only, so line breaks and bullet marks don't hide a sentence that is still there."""
    return "".join(c for c in text.lower() if c.isalnum())


def note_changes(session, source: SourceDocument, reworded: dict[int, str], still_there: set[int],
                 ended: dict[int, str], headline: str, summary: str, profile: Profile) -> None:
    """Save the differences between this resume and what the app had. Undecided ones from last time are replaced."""
    for old in session.scalars(select(ResumeChange).where(ResumeChange.status == "open")):
        session.delete(old)
    session.flush()

    found = [ResumeChange(kind="changed", evidence_id=i, new_text=text) for i, text in reworded.items()]
    resume_text = _plain(source.text)
    for fact in session.scalars(select(Evidence).where(Evidence.status != REMOVED)):
        # Facts from quick add, documents or your own typing were never on a resume, so they can't be gone from it.
        from_earlier = fact.source is not None and fact.source.kind == "resume" and fact.source_id != source.id
        # Look for the words themselves too, in case Claude skipped the line.
        written = any(_plain(text) in resume_text for text in (fact.wording, fact.original_wording))
        if from_earlier and not written and fact.id not in still_there and fact.id not in reworded:
            found.append(ResumeChange(kind="gone", evidence_id=fact.id, new_text=""))
    found += [ResumeChange(kind="end date", experience_id=i, new_text=text) for i, text in ended.items()]
    for kind, old, new in (("headline", profile.headline, headline), ("summary", profile.summary, summary)):
        if new and _plain(new) != _plain(old):
            found.append(ResumeChange(kind=kind, new_text=new))

    # If you chose to keep something as it was, the same difference isn't raised again.
    decided = {(c.kind, c.evidence_id, c.experience_id, c.new_text)
               for c in session.scalars(select(ResumeChange).where(ResumeChange.status == "kept"))}
    for change in found:
        if (change.kind, change.evidence_id, change.experience_id, change.new_text) not in decided:
            change.source_id = source.id
            session.add(change)


def open_changes() -> list[ResumeChange]:
    """Differences you haven't decided on. Facts removed in the meantime are left out."""
    with session_scope() as session:
        changes = session.scalars(select(ResumeChange).where(ResumeChange.status == "open").order_by(ResumeChange.id))
        return [c for c in changes if c.fact is None or c.fact.status != REMOVED]


def current_text(change: ResumeChange) -> str:
    """What the app has now."""
    if change.fact:
        return change.fact.wording
    if change.experience:
        return change.experience.end_date or "no end date"
    return getattr(store.get_profile(), change.kind)


def accept(change_id: int) -> None:
    """Do what the new resume does: take the new wording, or remove what is gone."""
    with session_scope() as session:
        change = session.get(ResumeChange, change_id)
    if change.kind == "gone":
        store.set_fact_status([change.evidence_id], REMOVED)
    elif change.kind == "changed":
        fact, wording = change.fact, change.new_text
        # Keep skills the new wording still names, and ones you linked by hand. Add any it now names.
        skills = [s.name for s in fact.skills if mentions(s.name, wording) or not mentions(s.name, fact.wording)]
        skills += [s.name for s in store.list_skills() if mentions(s.name, wording)]
        store.update_fact(fact.id, wording=wording, experience_id=fact.experience_id, work_area=fact.work_area,
                          category=fact.category, skills=skills, notes=fact.notes)
    elif change.kind == "end date":
        store.update_experience(change.experience_id, end_date=change.new_text)
    else:
        store.save_profile(**{change.kind: change.new_text})
    _decide(change_id, "accepted")


def keep(change_id: int) -> None:
    """Leave the app's version as it is."""
    _decide(change_id, "kept")


def _decide(change_id: int, status: str) -> None:
    with session_scope() as session:
        session.get(ResumeChange, change_id).status = status
