"""
career/answers.py: the answer bank, for questions that application forms keep asking.

Claude is never involved here. The answers start empty, and only you fill them in.
"""

from sqlalchemy import select

from db.database import session_scope
from db.models import Answer

# (topic, question, hint, check with you each time)
STARTER_QUESTIONS = [
    ("Availability", "What is your notice period?", "For example: none, I can join immediately", False),
    ("Availability", "What is your earliest start date?", "", True),
    ("Pay", "What is your expected salary?", "Include the currency and whether it is per year", True),
    ("Pay", "What is your current or last salary?", "Some forms need this. Leave it blank if you prefer not to say", True),
    ("Location", "Where do you live now?", "City, state and country", False),
    ("Location", "Are you willing to relocate?", "Name the cities if it depends", False),
    ("Location", "Do you prefer remote, hybrid or office work?", "", False),
    ("Work permission", "Which countries can you work in without sponsorship?", "", False),
    ("Work permission", "Will you need visa sponsorship?", "It may differ by country", True),
    ("Experience", "How many years of relevant experience do you have?", "", True),
    ("Experience", "What is your highest qualification?", "", False),
    ("Experience", "Why did you leave your last job?", "One or two sentences you would also say in an interview", False),
    ("Application", "How did you hear about this job?", "This changes with each job", True),
    ("Application", "Have you worked for this company before?", "", True),
]


def add_starter_questions() -> None:
    """Runs when the app starts. Does nothing once the bank has any question in it."""
    with session_scope() as session:
        if session.scalar(select(Answer.id)) is None:
            session.add_all(Answer(topic=t, question=q, hint=h, ask_each_time=a) for t, q, h, a in STARTER_QUESTIONS)


def list_answers() -> list[Answer]:
    with session_scope() as session:
        return list(session.scalars(select(Answer).order_by(Answer.id)))


def save_answer(answer_id: int, answer: str, ask_each_time: bool) -> None:
    with session_scope() as session:
        row = session.get(Answer, answer_id)
        row.answer = answer.strip()
        row.ask_each_time = ask_each_time


def add_question(topic: str, question: str, answer: str, ask_each_time: bool) -> None:
    question = " ".join(question.split())
    if not question:
        raise ValueError("Write the question first.")
    with session_scope() as session:
        if any(q.lower() == question.lower() for q in session.scalars(select(Answer.question))):
            raise ValueError("That question is already in the bank.")
        session.add(Answer(topic=topic.strip() or "Other", question=question, answer=answer.strip(),
                           ask_each_time=ask_each_time))


def delete_question(answer_id: int) -> None:
    with session_scope() as session:
        session.delete(session.get(Answer, answer_id))
