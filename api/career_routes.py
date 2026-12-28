"""api/career_routes.py: career facts, skills, quick add, your resume and its review."""

from typing import Literal

from fastapi import APIRouter, Form, UploadFile
from pydantic import BaseModel

import config
from api import tasks
from career import quick_add, resume_changes, review, store
from career.files import read_file, read_github_readme
from career.resume_reader import add_resume
from db.models import APPROVED, CATEGORIES, DRAFT, EXPERIENCE_KINDS, REMOVED, Evidence, Experience
from jobs import tracker

router = APIRouter()

Status = Literal["draft", "approved", "removed"]


# --- What the screens get to see ---------------------------------------------------------------

def show_fact(fact: Evidence) -> dict:
    return {
        "id": fact.id, "code": fact.code, "wording": fact.wording, "original_wording": fact.original_wording,
        "experience_id": fact.experience_id, "work_area": fact.work_area, "category": fact.category,
        "notes": fact.notes, "warning": fact.warning, "status": fact.status, "skills": [s.name for s in fact.skills]}


def show_entry(entry: Experience) -> dict:
    return {name: getattr(entry, name) for name in (
        "id", "label", "kind", "organisation", "title", "location", "start_date", "end_date", "status")}


def show_change(change) -> dict:
    about = change.fact.experience if change.fact else change.experience
    return {"id": change.id, "kind": change.kind, "code": change.fact.code if change.fact else "",
            "about": about.label if about else "", "now": resume_changes.current_text(change), "new": change.new_text}


@router.get("/career")
def career():
    """Everything the Career facts screen needs, in one answer."""
    return {
        "entries": [show_entry(entry) for entry in store.list_experiences()],
        "facts": [show_fact(fact) for fact in store.list_facts() + store.list_facts(REMOVED)],
        "changes": [show_change(change) for change in resume_changes.open_changes()],
        "skills": [{"id": s.id, "name": s.name, "group": s.group, "approved": s.status == APPROVED,
                    "facts": len(store.active_facts(s))} for s in store.list_skills()],
        "repeats": [{"keep_id": keep.id, "keep": keep.name, "extra_id": extra.id, "extra": extra.name}
                    for keep, extra in store.possible_repeats()],
        "categories": CATEGORIES, "kinds": EXPERIENCE_KINDS}


# --- Facts -------------------------------------------------------------------------------------

class FactFields(BaseModel):
    wording: str
    experience_id: int | None = None
    work_area: str = ""
    category: Literal["achievement", "responsibility", "project", "education", "certification"] = "responsibility"
    skills: list[str] = []
    notes: str = ""


class NewStatus(BaseModel):
    ids: list[int]
    status: Status


@router.post("/facts")
def add_fact(fact: FactFields):
    return {"code": store.add_fact_by_hand(**fact.model_dump())}


@router.post("/facts/status")
def set_fact_status(change: NewStatus):
    store.set_fact_status(change.ids, change.status)


@router.post("/facts/{fact_id}")
def update_fact(fact_id: int, fact: FactFields):
    store.update_fact(fact_id, **fact.model_dump())


# --- Jobs, projects and degrees ----------------------------------------------------------------

class EntryFields(BaseModel):
    organisation: str
    title: str = ""
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    kind: Literal["job", "project", "education"] = "job"


@router.post("/entries")
def add_entry(entry: EntryFields):
    store.add_experience(status=APPROVED, **entry.model_dump())


@router.post("/entries/{entry_id}")
def update_entry(entry_id: int, entry: EntryFields):
    store.update_experience(entry_id, **entry.model_dump())


@router.post("/entries/{entry_id}/confirm")
def confirm_entry(entry_id: int):
    store.update_experience(entry_id, status=APPROVED)


@router.post("/entries/{entry_id}/remove")
def remove_entry(entry_id: int):
    store.remove_experience(entry_id)


# --- Skills ------------------------------------------------------------------------------------

class NewSkill(BaseModel):
    name: str
    group: str = ""


class SkillPair(BaseModel):
    keep_id: int
    extra_id: int


@router.post("/skills")
def add_skill(skill: NewSkill):
    store.add_skill(skill.name, skill.group)


@router.post("/skills/status")
def set_skill_status(change: NewStatus):
    store.set_skill_status({skill_id: change.status for skill_id in change.ids})


@router.post("/skills/merge")
def merge_skills(pair: SkillPair):
    store.merge_skills(pair.keep_id, pair.extra_id)


# --- Differences in a newer resume -------------------------------------------------------------

@router.post("/changes/{change_id}/accept")
def accept_change(change_id: int):
    resume_changes.accept(change_id)


@router.post("/changes/{change_id}/keep")
def keep_current(change_id: int):
    resume_changes.keep(change_id)


# --- Quick add: a note, then questions, then draft facts ---------------------------------------

class QuickAnswers(BaseModel):
    name: str
    kind: str
    material: str
    answers: list[tuple[str, str]]       # (question, your answer)
    experience_id: int | None = None
    new_project: str = ""


@router.post("/quick-add/questions")
def quick_questions(note: str = Form(), link: str = Form(""), file: UploadFile | None = None):
    if not note.strip():
        raise ValueError("Write a short note first.")
    link, name = link.strip(), file.filename if file else ""
    content = file.file.read() if file else b""      # read now, because the upload is gone once we have answered

    def work(_task):
        documents = []
        if link:
            documents.append(read_github_readme(link))
        if content:
            documents.append("\n".join(read_file(name, content)))
        material = quick_add.build_material(note, "\n\n".join(documents))
        reply = quick_add.ask_questions(material)
        return {"material": material, "understood": reply.understood, "questions": reply.questions,
                "name": link or name or "Quick note", "kind": "repo" if link else "document" if name else "note"}
    return tasks.start("quick-questions", "Reading your note and preparing questions", work)


@router.post("/quick-add/facts")
def quick_facts(given: QuickAnswers):
    if given.experience_id is None and not given.new_project.strip():
        raise ValueError("Pick a job or project, or give the new project a name.")

    def work(_task):
        saved = quick_add.save_facts(given.name, given.material, given.answers, given.experience_id, given.kind,
                                     new_project=given.new_project.strip())
        tasks.forget("quick-questions")
        return {"saved": saved}
    return tasks.start("quick-facts", "Drafting facts", work)


# --- Your resume, contact details and the review -----------------------------------------------

class ProfileFields(BaseModel):
    full_name: str = ""
    headline: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin: str = ""
    github: str = ""
    summary: str = ""


class Suggestion(BaseModel):
    text: str


@router.get("/resume")
def resume():
    profile = store.get_profile()
    facts = store.list_facts()
    return {
        "resumes": [{"id": r.id, "name": r.name, "added": r.created_at.date()} for r in tracker.main_resumes()],
        "approved": sum(fact.status == APPROVED for fact in facts), "facts": len(facts),
        "drafts": sum(fact.status == DRAFT for fact in facts),
        "profile": {name: getattr(profile, name) for name in ProfileFields.model_fields},
        "notes": [{"id": n.id, "code": n.fact.code, "about": n.fact.experience.label if n.fact.experience else "",
                   "issue": n.issue, "wording": n.fact.wording, "comment": n.comment, "question": n.question,
                   "answer": n.answer, "suggestion": n.suggestion, "warning": n.warning}
                  for n in review.open_notes()],
        "skills_without_example": review.skills_without_example(),
        "file_types": config.ALLOWED_FILE_TYPES}


@router.post("/resume")
def read_resume(file: UploadFile):
    name, content = file.filename or "", file.file.read()
    return tasks.start("read-resume", "Reading your resume. This can take a minute or two",
                       lambda _task: add_resume(name, content))


@router.post("/profile")
def save_profile(profile: ProfileFields):
    store.save_profile(**profile.model_dump())


@router.post("/review")
def run_review():
    return tasks.start("review", "Reviewing your resume. This can take a minute or two",
                       lambda _task: {"open": review.run_review()})


@router.post("/review/{note_id}/suggest")
def suggest_wording(note_id: int, answer: Suggestion):
    return tasks.start("suggest", "Rewriting the bullet", lambda _task: review.suggest_wording(note_id, answer.text))


@router.post("/review/{note_id}/accept")
def accept_wording(note_id: int, wording: Suggestion):
    review.accept_wording(note_id, wording.text)


@router.post("/review/{note_id}/dismiss")
def dismiss_note(note_id: int):
    review.dismiss(note_id)
