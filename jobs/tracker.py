"""
jobs/tracker.py: where each job stands, and what you sent.

Two rules matter here:
  - When you say you applied, the match, the requirements and the resume you sent are copied into the job's
    record. Later changes to your facts or your main resume can't alter that copy.
  - Jobs you haven't applied to follow your facts. If a change could affect one, the tracker says so.
"""

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import func, select

import config
from career.files import FileProblem, fingerprint
from db.database import session_scope
from db.models import (
    AFTER_APPLYING, CHECKED, REMOVED, AIUsage, Job, JobEvent, Match, Requirement, SourceDocument,
    entry_code, fact_code, match_evidence, match_experience)
from jobs import matching
from jobs.job_store import note_event

STAGE_NAMES = {"saved": "Not applied yet", "applied": "Applied", "interview": "Interview", "offer": "Offer",
               "rejected": "Rejected", "closed": "Not pursuing"}


# --- The list --------------------------------------------------------------------------

@dataclass
class TrackedJob:
    """One row of the tracker."""
    id: int
    title: str
    company: str
    location: str
    stage: str
    checked: bool
    warning: str
    saved_on: date
    applied_on: date | None
    next_step: str
    next_step_on: date | None
    search_text: str
    fit: int | None = None          # percent. For an applied job, the score on the day you applied
    to_match: int = 0               # requirements that need matching, or matching again
    skills_asked: int = 0
    skills_shown: int = 0           # how many of those your approved facts name. Code works this out for free
    matched: bool = False
    cost: float = 0.0
    levels: list[tuple[str, str | None]] = field(default_factory=list)   # (importance, level) of each requirement

    @property
    def label(self) -> str:
        return ", ".join(part for part in (self.title, self.company) if part) or f"Job {self.id}"

    @property
    def is_open(self) -> bool:
        return self.stage == "saved"

    @property
    def is_due(self) -> bool:
        return self.next_step_on is not None and self.next_step_on <= date.today() and self.stage not in (
            "rejected", "closed")


def list_tracked() -> list[TrackedJob]:
    """
    Every job that hasn't been removed, newest first. The Tracker needs this after every click, so it reads
    a few whole tables once instead of asking the database about each job. That stays quick with thousands of jobs.
    """
    with session_scope() as session:
        jobs = session.execute(select(
            Job.id, Job.title, Job.company, Job.location, Job.stage, Job.status, Job.warning, Job.created_at,
            Job.applied_on, Job.applied_fit, Job.next_step, Job.next_step_on, Job.notes, Job.matched_facts,
            Job.applied_record)
            .where(Job.status != REMOVED).order_by(Job.id.desc())).all()
        requirements = session.execute(
            select(Requirement.job_id, Requirement.importance, Requirement.skills, Match.id, Match.level)
            .outerjoin(Match, Match.requirement_id == Requirement.id)
            .join(Job, Job.id == Requirement.job_id).where(Job.stage == "saved")).all()
        cited: dict[int, set[str]] = {}
        for match_id, number in session.execute(select(match_evidence)):
            cited.setdefault(match_id, set()).add(fact_code(number))
        for match_id, number in session.execute(select(match_experience)):
            cited.setdefault(match_id, set()).add(entry_code(number))
        costs = dict(session.execute(
            select(AIUsage.job_id, func.sum(AIUsage.cost_usd)).group_by(AIUsage.job_id)).all())

    career = matching.approved_career()
    marks = matching.career_marks(career)
    by_job: dict[int, list] = {}
    for row in requirements:
        by_job.setdefault(row.job_id, []).append(row)

    shown: dict[str, bool] = {}      # many jobs ask for SQL, so each skill is looked up only once

    def is_shown(skill: str) -> bool:
        if skill.lower() not in shown:
            shown[skill.lower()] = bool(matching.facts_naming(skill, career.facts))
        return shown[skill.lower()]

    tracked = []
    for job in jobs:
        row = TrackedJob(
            id=job.id, title=job.title, company=job.company, location=job.location, stage=job.stage,
            checked=job.status == CHECKED, warning=job.warning, saved_on=job.created_at.date(),
            applied_on=job.applied_on, next_step=job.next_step, next_step_on=job.next_step_on, fit=job.applied_fit,
            search_text=" ".join((job.title, job.company, job.location, job.notes)).lower(),
            cost=costs.get(job.id, 0.0),
            levels=[(r["importance"], r["level"]) for r in applied_record(job).get("requirements", [])])
        if row.is_open:
            wanted = by_job.get(job.id, [])
            score = matching.score_of([(r.importance, r.level) for r in wanted])
            changes = matching.changes_since(job.matched_facts, marks)
            skills = {s.lower(): s for r in wanted for s in r.skills.splitlines()}.values()
            row.levels = [(r.importance, r.level) for r in wanted]
            row.fit = score.percent if score else None
            row.matched = any(r.level for r in wanted)
            row.to_match = sum(matching.needs_matching(r.level, cited.get(r.id, set()), changes) for r in wanted)
            row.skills_asked = len(skills)
            row.skills_shown = sum(is_shown(skill) for skill in skills)
        tracked.append(row)
    return tracked


# --- Stages, notes and next steps ------------------------------------------------------

def set_stage(job_id: int, stage: str) -> None:
    """Move a job along. A job you haven't applied to can only be put aside or picked up again."""
    with session_scope() as session:
        job = session.get(Job, job_id)
        allowed = AFTER_APPLYING if job.applied_on else ["saved", "closed"]
        if stage not in allowed:
            raise ValueError("Record that you applied first.")
        if stage == job.stage:
            return
        job.stage = stage
        if stage in ("rejected", "closed"):
            job.next_step, job.next_step_on = "", None
        note_event(session, job_id, STAGE_NAMES[stage])


def save_plan(job_id: int, next_step: str, next_step_on: date | None, notes: str) -> None:
    if next_step.strip() and next_step_on is None:
        raise ValueError("Pick a date for the next step, so the app can remind you.")
    with session_scope() as session:
        job = session.get(Job, job_id)
        job.next_step = " ".join(next_step.split()) or ("Follow up" if next_step_on else "")
        job.next_step_on = next_step_on
        job.notes = notes.strip()


def history(job_id: int) -> list[JobEvent]:
    with session_scope() as session:
        return list(session.scalars(select(JobEvent).where(JobEvent.job_id == job_id).order_by(JobEvent.id)))


# --- Applying --------------------------------------------------------------------------

def requirement_rows(job: Job) -> list[dict]:
    """A job's requirements and matches as plain data. The screen draws these, and applying saves a copy of them."""
    rows = []
    for r in job.requirements:
        row = {"wording": r.wording, "job_text": r.job_text, "importance": r.importance, "kind": r.kind,
               "level": None, "explanation": "", "missing": "", "code_note": "", "evidence": []}
        if r.match:
            row |= {"level": r.match.level, "explanation": r.match.explanation, "missing": r.match.missing,
                    "code_note": r.match.code_note}
            row["evidence"] = [f"{fact.code}  {fact.wording}" for fact in r.match.facts]
            for entry in r.match.experiences:
                dates = " to ".join(d for d in (entry.start_date, entry.end_date) if d)
                row["evidence"].append(f"{entry.code}  {entry.label}" + (f" ({dates})" if dates else ""))
        rows.append(row)
    return rows


def applied_record(job: Job) -> dict:
    """What was saved on the day you applied: {"requirements": [...], "resume_name": ..., "resume_file": ...}"""
    return json.loads(job.applied_record) if job.applied_record else {}


def main_resumes() -> list[SourceDocument]:
    """Resumes you have uploaded, newest first."""
    with session_scope() as session:
        return list(session.scalars(
            select(SourceDocument).where(SourceDocument.kind == "resume").order_by(SourceDocument.id.desc())))


def record_application(job_id: int, applied_on: date, resume: SourceDocument | None = None,
                       file: tuple[str, bytes] | None = None) -> None:
    """
    You have applied. Freeze this job, and suggest a day to follow up.

    resume   one of your uploaded main resumes, if that is what you sent
    file     another file you sent, as (name, content)
    """
    if applied_on > date.today():
        raise ValueError("The date you applied can't be in the future.")
    name, saved_as = (resume.name, resume.saved_as) if resume else ("", "")
    if file:
        name, content = file
        if len(content) > config.MAX_FILE_MB * 1024 * 1024:
            raise FileProblem(f"The file is larger than {config.MAX_FILE_MB} MB.")
        # Named after its content, so the same file is stored once and a different one never replaces it.
        saved_as = f"sent-{fingerprint(content.hex())[:12]}{Path(name).suffix.lower()}"
        config.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        (config.UPLOADS_DIR / saved_as).write_bytes(content)

    with session_scope() as session:
        job = session.get(Job, job_id)
        if job.applied_on:
            raise ValueError("This application is already recorded.")
        fit = matching.fit_score(job)
        job.applied_record = json.dumps({
            "requirements": requirement_rows(job), "resume_name": name, "resume_file": saved_as,
            "matched_model": job.matched_model})
        job.applied_fit = fit.percent if fit else None
        job.applied_on = applied_on
        job.stage = "applied"
        job.status = CHECKED
        job.next_step = "Follow up"
        # An application from weeks ago gets a reminder from today, not one that is already late.
        job.next_step_on = max(applied_on, date.today()) + timedelta(days=config.FOLLOW_UP_DAYS)
        note_event(session, job_id, f"Applied on {applied_on:%d %b %Y}" + (f" with {name}" if name else ""))


def undo_application(job_id: int) -> None:
    """For a click by mistake. The job goes back to the ones that follow your facts."""
    with session_scope() as session:
        job = session.get(Job, job_id)
        job.stage, job.applied_on, job.applied_fit, job.applied_record = "saved", None, None, ""
        job.next_step, job.next_step_on = "", None
        note_event(session, job_id, "Application record removed")


def sent_resume(job: Job) -> tuple[str, bytes] | None:
    """The file you sent, as (name, content), if you recorded it and it is still in data/uploads."""
    record = applied_record(job)
    path = config.UPLOADS_DIR / record.get("resume_file", "")
    return (record["resume_name"], path.read_bytes()) if record.get("resume_file") and path.is_file() else None
