"""
jobs/job_store.py: loads saved jobs and saves your corrections to them.
"""

from sqlalchemy import select

from db.database import session_scope
from db.models import CHECKED, REMOVED, TO_CHECK, Job, JobEvent, Requirement

DETAILS = ["title", "company", "location", "employment_type", "seniority", "salary", "experience_needed",
           "education", "url"]


def list_jobs(removed: bool = False) -> list[Job]:
    """Saved jobs, newest first."""
    with session_scope() as session:
        wanted = Job.status == REMOVED if removed else Job.status != REMOVED
        return list(session.scalars(select(Job).where(wanted).order_by(Job.id.desc())))


def get_job(job_id: int) -> Job | None:
    with session_scope() as session:
        return session.get(Job, job_id)


def note_event(session, job_id: int, what: str) -> None:
    """Add a line to the job's history."""
    session.add(JobEvent(job_id=job_id, what=what))


def _stop_if_applied(job: Job) -> None:
    if job.applied_on:
        raise ValueError("You have applied to this job, so its details are kept as they were.")


def save_details(job_id: int, details: dict[str, str], requirements: dict[int, dict]) -> None:
    """
    Save your corrections and mark the job as checked. The original post is left alone.

    requirements   {requirement ID: {"wording": ..., "importance": ..., "kind": ..., "remove": True or False}}
    """
    if not details["title"].strip():
        raise ValueError("Enter a job title.")
    if details["url"].strip() and not is_web_link(details["url"]):
        raise ValueError("The link should start with https://")
    if any(not str(r["wording"] or "").strip() for r in requirements.values() if not r["remove"]):
        raise ValueError("A requirement can't be empty. Tick Remove instead.")
    with session_scope() as session:
        job = session.get(Job, job_id)
        _stop_if_applied(job)
        if all(requirements.get(r.id, {}).get("remove") for r in job.requirements):
            raise ValueError("Keep at least one requirement.")
        for name in DETAILS:
            setattr(job, name, " ".join(details[name].split()))
        for requirement in list(job.requirements):
            change = requirements.get(requirement.id)
            if change is None:
                continue
            if change["remove"]:
                job.requirements.remove(requirement)
                continue
            wording = " ".join(change["wording"].split())
            if wording != requirement.wording:
                requirement.wording = wording
                requirement.warning = ""       # it described the old wording, and you have now rewritten it
                requirement.match = None       # so did the match
            requirement.importance = change["importance"]
            requirement.kind = change["kind"]
        job.status = CHECKED
        job.warning = ""


def add_requirement(job_id: int, wording: str, importance: str, kind: str) -> None:
    wording = " ".join(wording.split())
    if not wording:
        raise ValueError("Write the requirement first.")
    with session_scope() as session:
        job = session.get(Job, job_id)
        _stop_if_applied(job)
        job.requirements.append(
            Requirement(wording=wording, importance=importance, kind=kind, job_text="Added by you", skills=""))


def confirm_details(job_ids: list[int]) -> None:
    """Accept what Claude read for these jobs, without changes."""
    with session_scope() as session:
        for job_id in job_ids:
            session.get(Job, job_id).status = CHECKED


def save_link(job_id: int, link: str) -> None:
    if link.strip() and not is_web_link(link):
        raise ValueError("The link should start with https://")
    with session_scope() as session:
        session.get(Job, job_id).url = link.strip()


def remove_job(job_id: int) -> None:
    with session_scope() as session:
        session.get(Job, job_id).status = REMOVED


def bring_back(job_id: int) -> None:
    with session_scope() as session:
        job = session.get(Job, job_id)
        # Applied jobs can't be edited, so there is nothing to check again.
        job.status = CHECKED if job.applied_on else TO_CHECK


def is_web_link(text: str) -> bool:
    return text.strip().lower().startswith(("https://", "http://")) and " " not in text.strip()
