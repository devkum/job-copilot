"""api/general_routes.py: the menu, the Today screen, tasks, answers, costs and backups."""

from datetime import date, datetime

from fastapi import APIRouter, Response
from pydantic import BaseModel

import config
from ai.client import costs_since, has_api_key, spent_today
from api import tasks
from career import answers, resume_changes, store
from db.database import backup_zip
from db.models import DRAFT
from db.settings import choose_model, current_model, daily_limit, set_daily_limit
from jobs import tracker

router = APIRouter()

STEP_NAMES = {
    "read_resume": "Reading resumes", "quick_add_questions": "Quick add", "quick_add_facts": "Quick add",
    "review_resume": "Resume review", "improve_wording": "Resume review", "read_job": "Reading job posts",
    "split_posts": "Finding jobs in a paste", "match_job": "Matching jobs"}


# --- The menu and the Today screen ---------------------------------------------------------

@router.get("/menu")
def menu():
    """What the menu shows on every screen."""
    return {
        "has_key": has_api_key(), "model": current_model(), "spent": spent_today(), "limit": daily_limit(),
        "models": [{"id": model, "name": config.MODEL_NAMES.get(model, model)} for model in config.PRICES],
        "due": sum(job.is_due for job in tracker.list_tracked()), "changes": len(resume_changes.open_changes())}


@router.get("/today")
def today():
    jobs = tracker.list_tracked()
    open_jobs = [job for job in jobs if job.is_open]
    planned = [job for job in jobs if job.next_step_on and job.stage not in ("rejected", "closed")]
    facts = store.list_facts()
    return {
        "numbers": {"Tracked": len(jobs), "Applied": sum(job.applied_on is not None for job in jobs),
                    "Interviews": sum(job.stage == "interview" for job in jobs),
                    "Offers": sum(job.stage == "offer" for job in jobs)},
        "planned": [job_row(job) for job in sorted(planned, key=lambda job: job.next_step_on)],
        "best": [job_row(job) for job in sorted(open_jobs, key=lambda job: -(job.fit or 0)) if job.fit is not None][:3],
        "to_check": sum(not job.checked for job in open_jobs),
        "outdated": sum(job.checked and job.matched and job.to_match > 0 for job in open_jobs),
        "changes": len(resume_changes.open_changes()),
        "draft_facts": sum(fact.status == DRAFT for fact in facts),
        "facts": len(facts),
        "unanswered": sum(not row.answer for row in answers.list_answers())}


def job_row(job: tracker.TrackedJob) -> dict:
    """One job as the lists show it."""
    return {name: getattr(job, name) for name in (
        "id", "title", "company", "location", "label", "stage", "checked", "warning", "saved_on", "applied_on",
        "next_step", "next_step_on", "is_due", "is_open", "search_text", "fit", "to_match", "skills_asked",
        "skills_shown", "matched", "cost", "levels")}


# --- Tasks: slow work that runs in the background --------------------------------------------

@router.get("/tasks")
def all_tasks():
    return tasks.look_at_all()


@router.get("/tasks/{kind}")
def one_task(kind: str):
    return tasks.look(kind)


@router.post("/tasks/{kind}/forget")
def forget_task(kind: str):
    tasks.forget(kind)


# --- Answers ---------------------------------------------------------------------------------

class SavedAnswer(BaseModel):
    answer: str
    ask_each_time: bool = False


class NewQuestion(SavedAnswer):
    topic: str = "Other"
    question: str


@router.get("/answers")
def list_answers():
    return [{"id": row.id, "topic": row.topic, "question": row.question, "hint": row.hint, "answer": row.answer,
             "ask_each_time": row.ask_each_time} for row in answers.list_answers()]


@router.post("/answers")
def add_question(new: NewQuestion):
    answers.add_question(new.topic, new.question, new.answer, new.ask_each_time)


@router.post("/answers/{answer_id}")
def save_answer(answer_id: int, new: SavedAnswer):
    answers.save_answer(answer_id, new.answer, new.ask_each_time)


@router.post("/answers/{answer_id}/delete")
def delete_question(answer_id: int):
    answers.delete_question(answer_id)


# --- Costs, the model and the daily limit ----------------------------------------------------

class ChosenModel(BaseModel):
    model: str


class Limit(BaseModel):
    dollars: float


@router.get("/costs")
def costs():
    month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    rows = costs_since(month_start)
    by_task: dict[tuple, dict] = {}
    for row in rows:
        task, model = STEP_NAMES.get(row.step, row.step), config.MODEL_NAMES.get(row.model, row.model).split(" (")[0]
        line = by_task.setdefault((task, model), {"task": task, "model": model, "calls": 0, "cost": 0.0, "saved": 0.0})
        line["calls"] += row.calls
        line["cost"] += row.cost
        line["saved"] += row.saved
    read = sum(row.read_tokens for row in rows)
    return {
        "today": spent_today(), "month": sum(row.cost for row in rows), "limit": daily_limit(),
        "saved": sum(row.saved for row in rows),
        "cached_percent": round(100 * sum(row.cached_tokens for row in rows) / read) if read else 0,
        "tasks": sorted(by_task.values(), key=lambda line: -line["cost"]),
        "prices": [{"model": config.MODEL_NAMES.get(model, model), **price} for model, price in config.PRICES.items()]}


@router.post("/model")
def pick_model(choice: ChosenModel):
    choose_model(choice.model)


@router.post("/limit")
def save_limit(limit: Limit):
    set_daily_limit(limit.dollars)


# --- Backup ----------------------------------------------------------------------------------

@router.get("/backup")
def backup():
    name = f"job-copilot-backup-{date.today()}.zip"
    return Response(backup_zip(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
