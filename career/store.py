"""
career/store.py: saves and loads jobs, facts, skills and contact details.

The screens call these functions instead of touching the database themselves.
"""

from datetime import datetime
from difflib import SequenceMatcher

from sqlalchemy import select

import config
from career.checks import mentions, numbers_in
from db.database import session_scope
from db.models import APPROVED, DRAFT, REMOVED, Evidence, Experience, Profile, Skill, SourceDocument


# --- Contact details -----------------------------------------------------------------

def get_profile() -> Profile:
    with session_scope() as session:
        profile = session.scalar(select(Profile))
        if profile is None:
            profile = Profile(full_name="", email="", phone="", location="", linkedin="", github="",
                              headline="", summary="")
            session.add(profile)
            session.flush()
        return profile


def save_profile(**fields) -> None:
    get_profile()   # makes sure the row exists
    with session_scope() as session:
        profile = session.scalar(select(Profile))
        for name, value in fields.items():
            setattr(profile, name, value.strip())


# --- Jobs, projects and education ----------------------------------------------------

def list_experiences(include_removed: bool = False) -> list[Experience]:
    with session_scope() as session:
        query = select(Experience).order_by(Experience.position, Experience.id)
        if not include_removed:
            query = query.where(Experience.status != REMOVED)
        return list(session.scalars(query))


def add_experience(**fields) -> int:
    if not fields.get("organisation", "").strip():
        raise ValueError("Enter a company, project or college name.")
    with session_scope() as session:
        last = session.scalar(select(Experience.position).order_by(Experience.position.desc())) or 0
        experience = Experience(position=last + 1, **fields)
        session.add(experience)
        session.flush()
        return experience.id


def update_experience(experience_id: int, **fields) -> None:
    if "organisation" in fields and not fields["organisation"].strip():
        raise ValueError("Enter a company, project or college name.")
    with session_scope() as session:
        experience = session.get(Experience, experience_id)
        for name, value in fields.items():
            setattr(experience, name, value.strip() if isinstance(value, str) else value)


def remove_experience(experience_id: int) -> None:
    """Only an entry with no facts left can be removed, so facts never lose their employer by accident."""
    with session_scope() as session:
        experience = session.get(Experience, experience_id)
        if any(fact.status != REMOVED for fact in experience.facts):
            raise ValueError("Remove or move its facts first.")
        experience.status = REMOVED


# --- Facts ---------------------------------------------------------------------------

def list_facts(status: str | None = None) -> list[Evidence]:
    """Facts with one status, or every fact that hasn't been removed."""
    with session_scope() as session:
        query = select(Evidence).order_by(Evidence.id)
        query = query.where(Evidence.status == status) if status else query.where(Evidence.status != REMOVED)
        return list(session.scalars(query))


def find_similar(session, wording: str, ignore_id: int | None = None) -> tuple[Evidence | None, float]:
    """The saved fact most like this wording, and how alike they are from 0 to 1."""
    best, best_score = None, 0.0
    for fact in session.scalars(select(Evidence).where(Evidence.status != REMOVED)):
        if fact.id == ignore_id:
            continue
        for text in {fact.wording, fact.original_wording}:
            score = SequenceMatcher(None, text.lower(), wording.lower(), autojunk=False).ratio()
            if score > best_score:
                best, best_score = fact, score
    return best, best_score


def _find_or_make_skill(session, name: str, group: str = "") -> Skill:
    name = " ".join(name.split())
    # Skills are matched without looking at capitals, so "Power BI" and "power bi" are one skill.
    for skill in session.scalars(select(Skill)):
        if skill.name.lower() == name.lower():
            skill.group = skill.group or group
            return skill
    skill = Skill(name=name, group=group, status=DRAFT)
    session.add(skill)
    session.flush()
    return skill


def create_fact(session, *, wording: str, skills: list[str], status: str = DRAFT, **fields) -> Evidence:
    """Add one fact inside an open session. The wording it starts with is kept forever as the original."""
    wording = " ".join(wording.split())
    if not wording:
        raise ValueError("Write the fact first.")
    fact = Evidence(original_wording=wording, wording=wording, status=status,
                    metrics=", ".join(numbers_in(wording)),
                    approved_at=datetime.now() if status == APPROVED else None, **fields)
    session.add(fact)
    unique = {" ".join(s.split()).lower(): s for s in skills if s.strip()}
    fact.skills = [_find_or_make_skill(session, s) for s in unique.values()]
    session.flush()
    return fact


def add_fact_by_hand(*, wording: str, experience_id: int | None, work_area: str, category: str,
                     skills: list[str], notes: str = "") -> str:
    """You typed it yourself, so it is approved straight away. Returns its ID, e.g. F-012."""
    with session_scope() as session:
        fact = create_fact(session, wording=wording, skills=skills, status=APPROVED, work_area=work_area.strip(),
                           experience_id=experience_id, category=category, notes=notes.strip())
        return fact.code


def update_fact(fact_id: int, *, wording: str, experience_id: int | None, work_area: str, category: str,
                skills: list[str], notes: str) -> None:
    """Save your edits. The original wording is left alone."""
    wording = " ".join(wording.split())
    if not wording:
        raise ValueError("The fact can't be empty. Use Remove instead.")
    with session_scope() as session:
        fact = session.get(Evidence, fact_id)
        if wording != fact.wording:
            fact.warning = ""        # it described the old wording, and you have now rewritten it
        fact.wording = wording
        fact.metrics = ", ".join(numbers_in(wording))
        fact.experience_id = experience_id
        fact.work_area = work_area.strip()
        fact.category = category
        fact.notes = notes.strip()
        unique = {" ".join(s.split()).lower(): s for s in skills if s.strip()}
        fact.skills = [_find_or_make_skill(session, s) for s in unique.values()]


def set_fact_status(fact_ids: list[int], status: str) -> None:
    with session_scope() as session:
        for fact_id in fact_ids:
            fact = session.get(Evidence, fact_id)
            fact.status = status
            fact.approved_at = datetime.now() if status == APPROVED else None


# --- Skills --------------------------------------------------------------------------

def list_skills(include_removed: bool = False) -> list[Skill]:
    with session_scope() as session:
        query = select(Skill).order_by(Skill.group, Skill.name)
        if not include_removed:
            query = query.where(Skill.status != REMOVED)
        return list(session.scalars(query))


def set_skill_status(changes: dict[int, str]) -> None:
    with session_scope() as session:
        for skill_id, status in changes.items():
            session.get(Skill, skill_id).status = status


def add_skill(name: str, group: str) -> None:
    if not name.strip():
        raise ValueError("Enter a skill name.")
    with session_scope() as session:
        skill = _find_or_make_skill(session, name, group.strip())
        skill.status = APPROVED
        # Link it to facts that already mention it by name.
        for fact in session.scalars(select(Evidence).where(Evidence.status != REMOVED)):
            if mentions(skill.name, fact.wording) and skill not in fact.skills:
                fact.skills.append(skill)


def _root_words(name: str) -> set[str]:
    """'Scenario simulations' gives {'scenario', 'simulation'}, so small spelling differences don't matter."""
    return {word.removesuffix("s").removesuffix("ing") for word in name.lower().split()}


def possible_repeats() -> list[tuple[Skill, Skill]]:
    """
    Pairs that may be one skill under two names: (the one from your skills list, the one found only in a fact).
    Two skills you listed yourself are never paired, so Claude and Claude Code are left alone.
    """
    skills = list_skills()
    pairs = []
    for extra in (s for s in skills if not s.group):
        words = _root_words(extra.name)
        for listed in (s for s in skills if s.group):
            if words <= _root_words(listed.name) or _root_words(listed.name) <= words:
                pairs.append((listed, extra))
                break
    return pairs


def merge_skills(keep_id: int, repeat_id: int) -> None:
    """Move the repeat's facts to the skill you keep, then delete the repeat. No fact's wording changes."""
    with session_scope() as session:
        keep, repeat = session.get(Skill, keep_id), session.get(Skill, repeat_id)
        for fact in list(repeat.facts):
            if keep not in fact.skills:
                fact.skills.append(keep)
            fact.skills.remove(repeat)
        session.flush()
        session.delete(repeat)


def active_facts(skill: Skill) -> list[Evidence]:
    return [fact for fact in skill.facts if fact.status != REMOVED]


# --- Sources -------------------------------------------------------------------------

def list_sources() -> list[SourceDocument]:
    with session_scope() as session:
        return list(session.scalars(select(SourceDocument).order_by(SourceDocument.id.desc())))


def similar_warning(session, wording: str) -> str:
    match, score = find_similar(session, wording)
    return f"Very similar to {match.code}. Keep only one of them." if score >= config.SIMILAR_FACT else ""
