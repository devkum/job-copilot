"""
career/quick_add.py: adds new work the app knows nothing about.

You write a rough note, Claude asks a few questions, and your answers become draft facts.
"""

from sqlalchemy import func, select

from ai.client import AIError, ask
from ai.shapes import DraftFacts, FollowUpQuestions
from career import store
from career.checks import check_wording, mentions
from career.files import check_length, fingerprint
from db.database import session_scope
from db.models import APPROVED, Experience, SourceDocument


def build_material(note: str, document: str = "") -> str:
    material = f"THE PERSON'S NOTE\n{note.strip()}"
    if document.strip():
        material += f"\n\nATTACHED DOCUMENT (shows what exists, not who did it)\n{document.strip()}"
    check_length(material)
    return material


def ask_questions(material: str, client=None) -> FollowUpQuestions:
    return ask("quick_add_questions", material, FollowUpQuestions, client=client)


def save_facts(name: str, material: str, answers: list[tuple[str, str]], experience_id: int | None,
               kind: str = "note", new_project: str = "", client=None) -> int:
    """
    Turn the note and answers into draft facts. Returns how many were saved.
    Give new_project a name to file them under a new project instead of an existing entry.
    """
    answered = "\n\n".join(f"Q: {question}\nA: {answer.strip() or '(left blank)'}" for question, answer in answers)
    full_text = f"{material}\n\nTHE PERSON'S ANSWERS\n{answered}"
    draft = ask("quick_add_facts", full_text, DraftFacts, client=client)

    if not any(fact.wording.strip() for fact in draft.facts):
        raise AIError("Claude found no clear facts in that. Add a little more detail and try again.")

    # The checks compare against your words, not against the questions, which Claude wrote.
    evidence = material + "\n" + "\n".join(answer for _, answer in answers)
    known_skills = [skill.name for skill in store.list_skills(include_removed=True)]
    saved = 0
    with session_scope() as session:
        if new_project:
            last = session.scalar(select(func.max(Experience.position))) or 0
            project = Experience(kind="project", organisation=new_project, status=APPROVED, position=last + 1)
            session.add(project)
            session.flush()
            experience_id = project.id
        source = SourceDocument(kind=kind, name=name, text=full_text, fingerprint=fingerprint(full_text))
        session.add(source)
        session.flush()
        for fact in draft.facts:
            if not fact.wording.strip():
                continue
            unknown = [s for s in fact.skills if mentions(s, fact.wording) and not mentions(s, evidence)]
            warnings = [check_wording(fact.wording, evidence, known_skills + unknown),
                        store.similar_warning(session, fact.wording)]
            store.create_fact(
                session, wording=fact.wording, skills=[s for s in fact.skills if mentions(s, evidence)],
                experience_id=experience_id, source_id=source.id, work_area=fact.work_area.strip(),
                category=fact.category, warning=" ".join(w for w in warnings if w))
            saved += 1
    return saved
