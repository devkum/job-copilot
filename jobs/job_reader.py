"""
jobs/job_reader.py: turns a pasted job post into details and a list of requirements.

  1. Code checks whether you already saved this post, before anything is spent.
  2. Code numbers every line, and Claude lists the requirements with the lines each one comes from.
  3. Code drops any detail, tool or line number that isn't really in the post.
  4. Everything is saved for you to check. The post itself is kept word for word.

For several posts pasted together, Claude first says which lines belong to which post, and code cuts them apart.
Posts found by jobs/finder.py come through add_many as well, so every job is read and checked in the same way.
"""

import re
from dataclasses import dataclass

from urllib.parse import parse_qsl, urlencode, urlsplit

from sqlalchemy import func, select

import config
from ai.client import AIError, AIUnavailable, ask, give_to_job
from ai.shapes import JobReading, PastePart, PostSplit
from career.checks import check_wording, mentions, only_if_written
from career.files import FileProblem, check_length, fingerprint
from db.database import session_scope
from db.models import REMOVED, Job, Requirement
from jobs.job_store import get_job, is_web_link, note_event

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
    usage_ids: list[int] = []
    reading = ask("read_job", numbered, JobReading, client=client, cache=True, usage_ids=usage_ids)
    if not any(r.wording.strip() for r in reading.requirements):
        raise AIError("Claude found no requirements in that text, so nothing was saved. "
                      "Check that you copied the whole job post.")
    job_id = _save(text, lines, link, mark, reading)
    give_to_job(usage_ids, job_id)
    return job_id


def _stop_if_saved(mark: str, link: str) -> None:
    with session_scope() as session:
        saved = session.execute(select(Job.id, Job.fingerprint, Job.url).where(Job.status != REMOVED)).all()
    for job_id, saved_mark, saved_link in saved:
        if saved_mark == mark:
            raise AlreadySaved(get_job(job_id), "The text is the same.")
        if link.strip() and saved_link and same_link(saved_link) == same_link(link):
            raise AlreadySaved(get_job(job_id), "The link is the same.")


def _save(text: str, lines: list[str], link: str, mark: str, reading: JobReading) -> int:
    full_text = "\n".join(lines)
    details = {name: only_if_written(getattr(reading, name), full_text)
               for name in ("company", "title", "location", "employment_type", "seniority", "salary",
                            "experience_needed", "education")}
    with session_scope() as session:
        job = Job(text=text.strip(), url=link.strip(), fingerprint=mark, **details)

        # The same job is often posted on several sites with slightly different text.
        if job.company and job.title:
            earlier = session.scalar(select(Job.created_at).order_by(Job.id).limit(1).where(
                Job.status != REMOVED, func.lower(Job.company) == job.company.lower(),
                func.lower(Job.title) == job.title.lower()))
            if earlier:
                job.warning = (f"You already saved a job with this company and title, on {earlier:%d %b %Y}. "
                               "If it is the same one, remove one of them.")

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
        note_event(session, job.id, "Added to the tracker")
        return job.id


# --- Several posts at once -------------------------------------------------------------

@dataclass
class Post:
    """One post found in a longer paste."""
    title: str
    text: str
    link: str = ""
    problem: str = ""      # why it could not be saved, once that has been tried
    is_job: bool = True    # False for the rest of the paste, such as a website's menu
    to_paste: bool = False   # True when its link couldn't be read, so you have to paste the text


LINK_ONLY = re.compile(r"^https?://\S+$", re.IGNORECASE)


def split_posts(text: str, client=None) -> list[Post]:
    """
    Cut one long paste into separate job posts. Nothing is saved yet, so you can check the list first.
    Claude only says where each part starts. Every line ends up in some part, and parts that are not a job are
    returned too, so a post that Claude overlooks is still there for you to see.
    """
    lines = [line.strip() for line in text.splitlines()]
    lines = [line for line in lines if line]
    if lines and all(LINK_ONLY.match(line) for line in lines):
        raise FileProblem("These are only links. There is no job text here to cut into posts.")
    if len(" ".join(lines).split()) < config.MIN_JOB_WORDS:
        raise FileProblem("That is too short to hold full job posts. Copy all of the text of each job page.")
    if len(text) > config.MAX_PASTE_CHARS:
        raise FileProblem(f"This has {len(text):,} characters and the limit for one paste is "
                          f"{config.MAX_PASTE_CHARS:,}. Paste about half of the jobs now and the rest after.")

    def find_problem(reply: PostSplit) -> str:
        """The first lines have to exist and be in order."""
        starts = [part.first_line for part in reply.parts]
        if starts != sorted(set(starts)) or not all(1 <= n <= len(lines) for n in starts):
            return "Every first_line must be a line that exists, and each must be later than the one before."
        return "" if any(part.kind == "job" for part in reply.parts) else "No part was marked as a job."

    numbered = "\n".join(f"{number}: {line}" for number, line in enumerate(lines, start=1))
    split = ask("split_posts", numbered, PostSplit, client=client, find_problem=find_problem)
    parts = split.parts
    if parts[0].first_line > 1:
        parts = [PastePart(first_line=1, kind="other", title=""), *parts]
    posts = []
    for found, following in zip(parts, [*parts[1:], None]):
        own = lines[found.first_line - 1:following.first_line - 1 if following else None]
        if found.kind == "other":
            posts.append(Post(title=own[0][:80], text="\n".join(own), is_job=False))
            continue
        # A link on a line of its own, at the top or bottom of a post, is that post's address.
        link = next((line for line in (*own[:3], *own[-3:]) if LINK_ONLY.match(line)), "")
        posts.append(Post(title=" ".join(found.title.split()) or own[0][:80],
                          text="\n".join(line for line in own if line != link), link=link))
    return posts


def add_many(posts: list[Post], on_progress=None, client=None) -> tuple[list[int], list[Post]]:
    """
    Read and save posts one after another. Each one is saved as soon as it is read, so stopping halfway loses
    nothing. Returns the new job IDs, and the posts that were not saved with the reason for each.
    """
    saved, not_saved = [], []
    for number, post in enumerate(posts):
        if on_progress:
            on_progress(number, post)
        try:
            saved.append(add_job(post.text, post.link, client=client))
        except AIUnavailable as problem:
            # The limit is used up or the connection is gone, so the rest would fail in the same way.
            for left in posts[number:]:
                left.problem = str(problem)
            return saved, not_saved + posts[number:]
        except (AlreadySaved, AIError, FileProblem) as problem:
            post.problem = str(problem)
            not_saved.append(post)
    return saved, not_saved
