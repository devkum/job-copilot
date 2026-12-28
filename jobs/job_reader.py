"""
jobs/job_reader.py: turns a pasted job post into details and a list of requirements.

  1. Code checks whether you already saved this post, before anything is spent.
  2. Code numbers every line, and Claude lists the requirements with the lines each one comes from.
  3. Code drops any detail, tool or line number that isn't really in the post.
  4. Everything is saved for you to check. The post itself is kept word for word.
"""

from urllib.parse import parse_qsl, urlencode, urlsplit

import config
from ai.client import AIError, ask
from ai.shapes import JobReading
from career.checks import check_wording, mentions, only_if_written
from career.files import FileProblem, check_length, fingerprint
from db.database import session_scope
from db.models import Job, Requirement
from jobs.job_store import is_web_link, list_jobs

# Parts of a link that say where you clicked it, not which job it is.
TRACKING = {"trk", "trackingid", "refid", "ref", "lipi", "gclid", "fbclid"}


class AlreadySaved(Exception):
    """This job looks like one you have. The page offers to open it or to save this one anyway."""

    def __init__(self, job: Job, reason: str):
        super().__init__(f"You already saved this job: {job.label}. {reason}")
        self.job = job


def same_link(link: str) -> str:
    """The link without tracking parts, so two copies of it can be compared."""
    parts = urlsplit(link.strip())
    kept = sorted((k, v) for k, v in parse_qsl(parts.query)
                  if k.lower() not in TRACKING and not k.lower().startswith("utm_"))
    return f"{parts.netloc.lower().removeprefix('www.')}{parts.path.rstrip('/')}?{urlencode(kept)}"


def add_job(text: str, link: str = "", save_anyway: bool = False, client=None) -> int:
    """Read a pasted job post and save it. Returns the new job's ID."""
    lines = [" ".join(line.split()) for line in text.splitlines()]
    lines = [line for line in lines if line]
    if len(" ".join(lines).split()) < config.MIN_JOB_WORDS:
        raise FileProblem("That is too short to be a full job post. Open the job page, copy all of its text "
                          "and paste it here.")
    if link.strip() and not is_web_link(link):
        raise FileProblem("The link should start with https://")
    check_length(text)
    mark = fingerprint("\n".join(lines).lower())
    if not save_anyway:
        _stop_if_saved(mark, link)

    numbered = "\n".join(f"{number}: {line}" for number, line in enumerate(lines, start=1))
    reading = ask("read_job", numbered, JobReading, client=client)
    if not any(r.wording.strip() for r in reading.requirements):
        raise AIError("Claude found no requirements in that text, so nothing was saved. "
                      "Check that you copied the whole job post.")
    return _save(text, lines, link, mark, reading)


def _stop_if_saved(mark: str, link: str) -> None:
    for job in list_jobs():
        if job.fingerprint == mark:
            raise AlreadySaved(job, "The text is the same.")
        if link.strip() and job.url and same_link(job.url) == same_link(link):
            raise AlreadySaved(job, "The link is the same.")


def _save(text: str, lines: list[str], link: str, mark: str, reading: JobReading) -> int:
    full_text = "\n".join(lines)
    details = {name: only_if_written(getattr(reading, name), full_text)
               for name in ("company", "title", "location", "employment_type", "seniority", "salary",
                            "experience_needed", "education")}
    with session_scope() as session:
        job = Job(text=text.strip(), url=link.strip(), fingerprint=mark, **details)

        # The same job is often posted on several sites with slightly different text.
        if job.company and job.title:
            for other in reversed(list_jobs()):
                if (other.company.lower(), other.title.lower()) == (job.company.lower(), job.title.lower()):
                    job.warning = (f"You already saved a job with this company and title, on "
                                   f"{other.created_at:%d %b %Y}. If it is the same one, remove one of them.")
                    break

        for found in reading.requirements:
            wording = " ".join(found.wording.split())
            if not wording:
                continue
            job_text = "\n".join(lines[n - 1] for n in dict.fromkeys(found.lines) if 1 <= n <= len(lines))
            skills = [s.strip() for s in found.skills if mentions(s, job_text)]
            # The same check that guards your facts: nothing in the short version may be new.
            warning = (check_wording(wording, job_text, found.skills) if job_text
                       else "Claude didn't say which line this comes from. Check it against the post.")
            job.requirements.append(Requirement(
                wording=wording, job_text=job_text, importance=found.importance, kind=found.kind,
                skills="\n".join(dict.fromkeys(skills)), warning=warning.replace("your source", "the post")))
        session.add(job)
        session.flush()
        return job.id
