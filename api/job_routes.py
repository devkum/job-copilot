"""api/job_routes.py: finding jobs, the tracker, and everything about one job."""

from dataclasses import asdict
from datetime import date
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Form, Response, UploadFile
from pydantic import BaseModel

import config
from api import tasks
from api.general_routes import job_row
from career import store
from career.answers import list_answers
from db.models import APPROVED, CHECKED, DRAFT, IMPORTANCE, REMOVED, REQUIREMENT_KINDS, Job
from jobs import companies, finder, job_store, matching, tracker
from jobs.job_reader import AlreadySaved, Post, add_job, add_many, same_link, split_posts
from jobs.sources import SITE_NAMES, Listing
from jobs.visa import visa_note

router = APIRouter()


# --- Find jobs -----------------------------------------------------------------------------------

class SearchFields(BaseModel):
    titles: list[str]
    cities: list[str]
    days: int
    max_years: int


class Link(BaseModel):
    link: str


class CompanyLines(BaseModel):
    text: str


class NewCompanies(BaseModel):
    companies: list[companies.Way]


class Boards(BaseModel):
    boards: list[str]


class Picked(BaseModel):
    listings: list[Listing]


class NotWanted(Picked):
    reason: str


class RemovedIds(BaseModel):
    ids: list[int]


@router.get("/find")
def find_screen():
    last = finder.last_search()
    return {
        "search": asdict(last), "titles": config.SEARCH_TITLES + config.MORE_TITLES,
        "places": [*config.CITIES, *config.MORE_PLACES], "max_searches": config.MAX_SEARCHES,
        "companies": companies.followed_with_links(), "saved_links": sorted(finder.saved_links()),
        "reasons": finder.REASONS, "removed": [{
            "id": job.id, "title": job.title, "company": job.company, "location": job.location, "link": job.link,
            "reason": job.reason, "same_link": same_link(job.link)} for job in finder.removed_listings()],
        "other_sites": finder.links_to_other_sites(last), "cost_each": finder.estimate_saving(1)}


@router.post("/find/search")
def search(wanted: SearchFields):
    if not 1 <= wanted.days <= 90 or not 0 <= wanted.max_years <= 30:
        raise ValueError("Use 1 to 90 days, and 0 to 30 years of experience.")

    def show(listing: Listing) -> dict:
        # The full text stays behind: the list doesn't show it, and it is read again when you save the job.
        return {**asdict(listing), "text": "", "site_name": SITE_NAMES[listing.site],
                "same_link": same_link(listing.link), "visa": visa_note(listing.text or listing.summary)}

    def work(task):
        found = finder.search_jobs(finder.Search(**wanted.model_dump()),
                                   lambda n, total: task.progress(n / total, f"Searching: {n} of {total}"))
        return {"listings": [show(job) for job in found.listings], "similar": [show(job) for job in found.similar],
                "problems": found.problems}
    return tasks.start("search", "Searching", work)


@router.post("/find/look-up")
def look_up_companies(typed: CompanyLines):
    return tasks.start("companies", "Looking up the companies", lambda task: companies.look_up(
        typed.text, lambda n, total: task.progress(n / total, f"Looking up companies: {n} of {total}")))


@router.post("/find/follow")
def follow(new: NewCompanies):
    companies.follow(new.companies)


@router.post("/find/unfollow")
def unfollow(gone: Boards):
    companies.unfollow(gone.boards)


@router.post("/find/remove")
def remove_found(gone: NotWanted):
    return {"ids": finder.remove_listings(gone.listings, gone.reason)}


@router.post("/find/bring-back")
def bring_back_found(back: RemovedIds):
    finder.bring_back(back.ids)


@router.post("/find/save")
def save_found(picked: Picked):
    """Get the full post of each ticked job, then let Claude read them one by one."""
    def work(task):
        posts = finder.get_posts(picked.listings, lambda n, total: task.progress(
            0.2 * n / total, f"Getting the full posts: {n} of {total}"))
        ready = [post for post in posts if post.text]
        saved, left = read_posts(ready, task, start=0.2)
        return {"saved": len(saved), "left": [post for post in posts if not post.text] + left}
    return tasks.start("save-found", "Getting the full posts", work)


def read_posts(posts: list[Post], task, start: float = 0) -> tuple[list[int], list[Post]]:
    return add_many(posts, on_progress=lambda n, post: task.progress(
        start + (1 - start) * n / len(posts), f"Reading {n + 1} of {len(posts)}: {post.title}"))


# --- The tracker ---------------------------------------------------------------------------------

class PastedJob(BaseModel):
    text: str = ""
    link: str = ""
    save_anyway: bool = False


class Pasted(BaseModel):
    text: str


class Posts(BaseModel):
    posts: list[Post]


class JobIds(BaseModel):
    ids: list[int]


@router.get("/jobs")
def list_jobs():
    jobs = tracker.list_tracked()
    ready = [job for job in jobs if job.is_open and job.checked]
    new = [job for job in ready if not job.matched]
    changed = [job for job in ready if job.matched and job.to_match]
    return {
        "jobs": [job_row(job) for job in jobs],
        "removed": [{"id": job.id, "label": job.label} for job in job_store.list_jobs(removed=True)],
        "stages": tracker.STAGE_NAMES,
        # What can be done for many jobs at once, with the cost shown before anything is spent.
        "to_match": {"ids": [job.id for job in new], "cost": matching.estimate([job.to_match for job in new])},
        "to_update": {"ids": [job.id for job in changed],
                      "cost": matching.estimate([job.to_match for job in changed])},
        "to_accept": [job.id for job in jobs if job.is_open and not job.checked and not job.warning]}


@router.post("/jobs/read")
def read_one_job(pasted: PastedJob):
    def work(_task):
        text = pasted.text
        if pasted.link.strip() and not text.strip():
            post = finder.get_posts([pasted.link])[0]
            if post.problem:
                raise ValueError(post.problem)
            text = post.text
        try:
            return {"job_id": add_job(text, pasted.link, save_anyway=pasted.save_anyway)}
        except AlreadySaved as repeat:
            return {"repeat": {"job_id": repeat.job.id, "message": str(repeat)}}
    return tasks.start("read-job", "Reading the job post", work)


@router.post("/jobs/split")
def split_paste(pasted: Pasted):
    def work(_task):
        links = finder.only_links(pasted.text)
        posts = finder.get_posts(links) if links else split_posts(pasted.text)
        # Long leftovers are listed too, because one of them could be a job that Claude overlooked.
        shown = [post for post in posts if post.is_job or len(post.text.split()) >= config.MIN_JOB_WORDS]
        return {"posts": shown, "other": [post.text for post in posts if post not in shown]}
    return tasks.start("split-paste", "Looking for where each job starts", work)


@router.post("/jobs/save-posts")
def save_posts(chosen: Posts):
    def work(task):
        saved, left = read_posts(chosen.posts, task)
        tasks.forget("split-paste")
        return {"saved": len(saved), "left": left}
    return tasks.start("save-jobs", "Reading the jobs", work)


@router.post("/jobs/accept")
def accept_details(jobs: JobIds):
    job_store.confirm_details(jobs.ids)


@router.post("/jobs/match")
def match_many(jobs: JobIds):
    names = {job.id: job.label for job in tracker.list_tracked()}

    def work(task):
        problem = matching.match_many(jobs.ids, on_progress=lambda n: task.progress(
            n / len(jobs.ids), f"Matching {n + 1} of {len(jobs.ids)}: {names.get(jobs.ids[n], '')}"))
        if problem:
            raise ValueError(problem)
    return tasks.start("match", "Matching", work)


# --- One job -------------------------------------------------------------------------------------

def find(job_id: int) -> Job:
    job = job_store.get_job(job_id)
    if job is None or job.status == REMOVED:
        raise ValueError("That job is no longer in the tracker.")
    return job


def show_fit(fit: matching.FitScore | None) -> dict | None:
    return fit and {**asdict(fit), "level_points": config.LEVEL_POINTS, "weights": config.IMPORTANCE_WEIGHTS}


@router.get("/jobs/{job_id}")
def one_job(job_id: int):
    job = find(job_id)
    shown = {name: getattr(job, name) for name in (*job_store.DETAILS, "id", "label", "text", "warning", "stage",
                                                   "notes", "next_step", "next_step_on", "applied_on", "applied_fit")}
    shown |= {
        "stage_name": tracker.STAGE_NAMES[job.stage], "checked": job.status == CHECKED,
        "matched_at": job.matched_at, "matched_model": config.MODEL_NAMES.get(job.matched_model, "").split(" (")[0],
        "visa": visa_note(job.text), "importances": IMPORTANCE, "kinds": REQUIREMENT_KINDS,
        "history": [{"on": event.created_at.date(), "what": event.what} for event in tracker.history(job.id)]}

    if job.applied_on:
        # The match as it was on the day you applied.
        record = tracker.applied_record(job)
        rows = record.get("requirements", [])
        return shown | {
            "requirements": rows, "resume_name": record.get("resume_name", ""),
            "has_file": tracker.sent_resume(job) is not None,
            "fit": show_fit(matching.score_of([(row["importance"], row["level"]) for row in rows]))}

    career = matching.approved_career()
    waiting = matching.to_match(job, career)
    return shown | {
        "requirements": [{"id": r.id, "warning": r.warning, **row}
                         for r, row in zip(job.requirements, tracker.requirement_rows(job))],
        "fit": show_fit(matching.fit_score(job)),
        "to_match": len(waiting), "match_cost": matching.estimate([len(waiting) or len(job.requirements)]),
        "approved_facts": len(career.facts), "draft_facts": len(store.list_facts(DRAFT)),
        "unconfirmed": [e.label for e in store.list_experiences() if e.status != APPROVED and e.kind != "project"],
        "unclear_dates": [e.label for e in career.unclear_dates]}


@router.get("/apply-kit")
def apply_kit():
    """What you copy into application forms, and the resumes you could have sent."""
    profile = store.get_profile()
    details = [("Name", profile.full_name), ("Email", profile.email), ("Phone", profile.phone),
               ("Location", profile.location), ("LinkedIn", profile.linkedin), ("GitHub", profile.github)]
    return {
        "details": [{"label": label, "value": value} for label, value in details if value],
        "answers": [{"label": row.question, "value": row.answer, "ask": row.ask_each_time}
                    for row in list_answers() if row.answer],
        "resumes": [{"id": r.id, "name": r.name, "added": r.created_at.date()} for r in tracker.main_resumes()],
        "today": date.today(), "file_types": config.ALLOWED_FILE_TYPES}


class RequirementFields(BaseModel):
    wording: str
    importance: Literal["must", "nice"]
    kind: Literal["technical", "analytical", "strategic", "operational", "communication", "leadership"]
    remove: bool = False


class DetailFields(BaseModel):
    details: dict[str, str]
    requirements: dict[int, RequirementFields]


class Stage(BaseModel):
    stage: str


class Plan(BaseModel):
    next_step: str = ""
    next_step_on: date | None = None
    notes: str = ""


class MatchChoice(BaseModel):
    everything: bool = False


@router.post("/jobs/{job_id}/details")
def save_details(job_id: int, given: DetailFields):
    if missing := set(job_store.DETAILS) - set(given.details):
        raise ValueError(f"Missing details: {', '.join(sorted(missing))}.")
    job_store.save_details(job_id, given.details, {i: row.model_dump() for i, row in given.requirements.items()})


@router.post("/jobs/{job_id}/requirements")
def add_requirement(job_id: int, new: RequirementFields):
    job_store.add_requirement(job_id, new.wording, new.importance, new.kind)


@router.post("/jobs/{job_id}/match")
def match_one(job_id: int, choice: MatchChoice):
    label = find(job_id).label
    return tasks.start("match", f"Matching {label}",
                       lambda _task: matching.match_job(job_id, everything=choice.everything))


@router.post("/jobs/{job_id}/link")
def save_link(job_id: int, given: Link):
    job_store.save_link(job_id, given.link)


@router.post("/jobs/{job_id}/stage")
def set_stage(job_id: int, given: Stage):
    tracker.set_stage(job_id, given.stage)


@router.post("/jobs/{job_id}/plan")
def save_plan(job_id: int, plan: Plan):
    tracker.save_plan(job_id, plan.next_step, plan.next_step_on, plan.notes)


@router.post("/jobs/{job_id}/remove")
def remove_job(job_id: int):
    job_store.remove_job(job_id)


@router.post("/jobs/{job_id}/bring-back")
def bring_back(job_id: int):
    job_store.bring_back(job_id)


@router.post("/jobs/{job_id}/applied")
def record_application(job_id: int, applied_on: date = Form(), resume_id: int | None = Form(None),
                       file: UploadFile | None = None):
    resume = next((r for r in tracker.main_resumes() if r.id == resume_id), None)
    sent = (file.filename or "resume", file.file.read()) if file else None
    tracker.record_application(job_id, applied_on, resume=resume, file=sent)


@router.post("/jobs/{job_id}/not-applied")
def undo_application(job_id: int):
    tracker.undo_application(job_id)


@router.get("/jobs/{job_id}/sent-resume")
def sent_resume(job_id: int):
    sent = tracker.sent_resume(find(job_id))
    if sent is None:
        raise ValueError("The file you sent is no longer in the data folder.")
    name, content = sent
    return Response(content, media_type="application/octet-stream",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})
