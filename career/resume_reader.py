"""
career/resume_reader.py: turns a resume into draft facts.

  1. Code reads the file and numbers every line.
  2. Claude says which lines form which fact, and which job each belongs to.
  3. Code copies the wording from those lines, so Claude can't change a word of it.
  4. Code checks that every line was used, and reports any that weren't.
  5. Everything is saved as a draft for you to approve.

When you upload a newer version of your resume, bullets you already have are left alone, and anything that was
reworded or is no longer there is listed for you to decide on. See career/resume_changes.py.
"""

import re
from dataclasses import dataclass, field

from sqlalchemy import select

import config
from ai.client import EMAIL, PHONE, ask
from ai.shapes import FoundFact, ResumeReading
from career import resume_changes, store
from career.checks import mentions, only_if_written
from career.files import FileProblem, fingerprint, join_lines, read_file
from db.database import session_scope
from db.models import DRAFT, REMOVED, Evidence, Experience, Skill, SourceDocument


@dataclass
class ReadingReport:
    """What happened, for the screen to show."""
    new_facts: int = 0
    already_saved: int = 0
    new_skills: int = 0
    changes: int = 0                                    # differences from your earlier resume, for you to decide on
    unplaced: list[str] = field(default_factory=list)   # lines Claude skipped or couldn't place


def add_resume(name: str, content: bytes, client=None) -> ReadingReport:
    lines = read_file(name, content)
    mark = fingerprint("\n".join(lines))
    with session_scope() as session:
        if session.scalar(select(SourceDocument).where(SourceDocument.fingerprint == mark)):
            raise FileProblem("This resume has already been read. Its facts are on the Career facts page.")

    numbered = "\n".join(f"{number}: {line}" for number, line in enumerate(lines, start=1))
    reading = ask("read_resume", numbered, ResumeReading, client=client)
    report = _save_reading(name, content, lines, mark, reading)
    _fill_empty_contact_details(lines, reading)
    report.changes = len(resume_changes.open_changes())
    return report


def _text_of(numbers: list[int], lines: list[str]) -> str:
    """Copy the text of these line numbers, ignoring numbers that don't exist."""
    return join_lines([lines[n - 1] for n in numbers if 1 <= n <= len(lines)])


def _skills_in(found: FoundFact, wording: str, listed: dict[str, str]) -> list[str]:
    """The skills a fact really names, using the skills section's spelling where Claude matched one."""
    return [listed.get(s.skill.strip().lower(), s.written) for s in found.skills if mentions(s.written, wording)]


def _save_reading(name: str, content: bytes, lines: list[str], mark: str, reading: ResumeReading) -> ReadingReport:
    report = ReadingReport()
    full_text = "\n".join(lines)
    used: set[int] = set(reading.headline_lines) | set(reading.summary_lines)

    profile = store.get_profile()
    with session_scope() as session:
        saved_as = f"{mark[:12]}{name[name.rfind('.'):].lower()}"
        source = SourceDocument(kind="resume", name=name, text=full_text, fingerprint=mark, saved_as=saved_as)
        session.add(source)
        session.flush()

        skills_before = {skill.name for skill in _all_skills(session)}

        # Jobs, projects and education. One you already have is reused, not added twice.
        existing = list(session.scalars(select(Experience).where(Experience.status != REMOVED)))
        entries_before = {e.id for e in existing}
        ended: dict[int, str] = {}         # entries whose end date is different in this resume
        experience_ids: dict[int, int] = {}
        for found in reading.experiences:
            used.update(found.lines)
            organisation = only_if_written(found.organisation, full_text) or _text_of(found.lines, lines)
            if not organisation:
                continue
            title = only_if_written(found.title, full_text)
            start = only_if_written(found.start_date, full_text)
            experience = next((e for e in existing if (e.organisation.lower(), e.title.lower(), e.start_date)
                               == (organisation.lower(), title.lower(), start)), None)
            if experience is None:
                experience = Experience(
                    kind=found.kind, organisation=organisation, title=title, start_date=start,
                    end_date=only_if_written(found.end_date, full_text),
                    location=only_if_written(found.location, full_text),
                    status=DRAFT, position=len(existing) + 1)
                session.add(experience)
                session.flush()
                existing.append(experience)
            elif (end := only_if_written(found.end_date, full_text)) and end != experience.end_date:
                ended[experience.id] = end
            experience_ids[found.ref] = experience.id

        # The skills section. These spellings come first, so facts can reuse them.
        listed: dict[str, str] = {}
        for found in reading.skills:
            used.add(found.line)
            if mentions(found.name, _text_of([found.line], lines)):
                listed[found.name.strip().lower()] = found.name
                store._find_or_make_skill(session, found.name, found.group.strip())

        # Facts.
        lines_in_facts: set[int] = set()
        new_facts = []
        earlier_facts = {fact.id for fact in session.scalars(select(Evidence).where(Evidence.status != REMOVED))}
        reworded: dict[int, str] = {}      # facts you already had, with their new wording
        still_there: set[int] = set()
        for found in reading.facts:
            wording = _text_of(found.lines, lines)
            if not wording:
                continue
            warnings = []
            if lines_in_facts & set(found.lines):
                warnings.append("Shares a line with another fact. Check that it wasn't split or repeated.")
            lines_in_facts.update(found.lines)
            used.update(found.lines)

            match, score = store.find_similar(session, wording)
            if score == 1.0:
                report.already_saved += 1
                still_there.add(match.id)
                continue
            if score >= config.SIMILAR_FACT and match.id in earlier_facts - still_there - reworded.keys():
                reworded[match.id] = wording
                continue
            if score >= config.SIMILAR_FACT:
                warnings.append(f"Very similar to {match.code}. Keep only one of them.")
            experience_id = experience_ids.get(found.experience_ref)
            if experience_id is None:
                warnings.append("Not linked to a job. Choose one with Edit.")
            new_facts.append(store.create_fact(
                session, wording=wording, skills=_skills_in(found, wording, listed),
                experience_id=experience_id, source_id=source.id,
                work_area=only_if_written(found.work_area, full_text),
                category=found.category, warning=" ".join(warnings)))
            report.new_facts += 1

        # Link facts to every listed skill they name, including any Claude overlooked.
        for skill in _all_skills(session):
            for fact in new_facts:
                if skill not in fact.skills and mentions(skill.name, fact.wording):
                    fact.skills.append(skill)
        report.new_skills = len({skill.name for skill in _all_skills(session)} - skills_before)

        resume_changes.note_changes(
            session, source, reworded, still_there, ended={k: v for k, v in ended.items() if k in entries_before},
            headline=_text_of(reading.headline_lines, lines) if profile.headline else "",
            summary=_text_of(reading.summary_lines, lines) if profile.summary else "", profile=profile)

        # Account for every line. Anything unused, or marked "other", is shown to you.
        used.update(o.line for o in reading.other_lines if o.reason != "other")
        report.unplaced = [line for number, line in enumerate(lines, start=1) if number not in used]

        # Keep the original file. Done last, so a failed save leaves no stray file behind.
        config.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        (config.UPLOADS_DIR / saved_as).write_bytes(content)
    return report


def _all_skills(session):
    return session.scalars(select(Skill)).all()


def _fill_empty_contact_details(lines: list[str], reading: ResumeReading) -> None:
    """Code, not Claude, finds your contact details. Anything you already filled in stays as it is."""
    text = "\n".join(lines)
    linkedin = re.search(r"(?:linkedin\.com/)?\bin/([\w-]+)", text)
    github = re.search(r"github\.com/([\w-]+)", text)
    first_line = lines[0] if len(lines[0].split()) <= 5 and not re.search(r"[\d@]", lines[0]) else ""
    found = {
        "full_name": first_line,
        "email": m.group() if (m := EMAIL.search(text)) else "",
        "phone": m.group().strip() if (m := PHONE.search(text)) else "",
        "linkedin": f"linkedin.com/in/{linkedin.group(1)}" if linkedin else "",
        "github": f"github.com/{github.group(1)}" if github else "",
        "headline": _text_of(reading.headline_lines, lines),
        "summary": _text_of(reading.summary_lines, lines),
    }
    profile = store.get_profile()
    store.save_profile(**{name: value for name, value in found.items() if value and not getattr(profile, name)})
