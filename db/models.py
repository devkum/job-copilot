"""
db/models.py: the database tables.

Each class is one table (think: one sheet), and each line inside it is a column.
A "ForeignKey" column holds the ID of a row in another table, like a lookup key.
"""

from datetime import date, datetime

from sqlalchemy import Column, ForeignKey, String, Table, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# The three states a fact, job or skill can be in. Only APPROVED ones may ever reach a resume.
DRAFT = "draft"
APPROVED = "approved"
REMOVED = "removed"      # hidden, not deleted, so it can be brought back and its ID is never reused

CATEGORIES = ["achievement", "responsibility", "project", "education", "certification"]
EXPERIENCE_KINDS = ["job", "project", "education"]


def fact_code(number: int) -> str:
    """The ID people see and resume bullets cite, e.g. F-007."""
    return f"F-{number:03d}"


def entry_code(number: int) -> str:
    """The ID a match cites for a degree or for years worked, e.g. E-02."""
    return f"E-{number:02d}"


class Base(DeclarativeBase):
    pass


class Timestamps:
    """Adds 'created' and 'last changed' columns to a table."""
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.now, onupdate=datetime.now)


# Which skills each fact shows. One fact can show many skills, and the other way round.
evidence_skill = Table(
    "evidence_skill",
    Base.metadata,
    Column("evidence_id", ForeignKey("evidence.id"), primary_key=True),
    Column("skill_id", ForeignKey("skill.id"), primary_key=True),
)


class Profile(Timestamps, Base):
    """Your contact details. One row."""
    __tablename__ = "profile"
    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String, default="")
    email: Mapped[str] = mapped_column(String, default="")
    phone: Mapped[str] = mapped_column(String, default="")
    location: Mapped[str] = mapped_column(String, default="")
    linkedin: Mapped[str] = mapped_column(String, default="")
    github: Mapped[str] = mapped_column(String, default="")
    headline: Mapped[str] = mapped_column(String, default="")
    summary: Mapped[str] = mapped_column(Text, default="")


class SourceDocument(Timestamps, Base):
    """A file, note or web page that facts came from, with its full text as it was that day."""
    __tablename__ = "source_document"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String)            # resume, note, document or repo
    name: Mapped[str] = mapped_column(String)
    text: Mapped[str] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(String, index=True)   # same content = same fingerprint
    saved_as: Mapped[str] = mapped_column(String, default="")      # file name inside data/uploads


class Experience(Timestamps, Base):
    """A job, project or degree."""
    __tablename__ = "experience"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String, default="job")
    organisation: Mapped[str] = mapped_column(String)
    title: Mapped[str] = mapped_column(String, default="")
    location: Mapped[str] = mapped_column(String, default="")
    start_date: Mapped[str] = mapped_column(String, default="")    # kept as written, e.g. 07/2025
    end_date: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default=DRAFT)
    position: Mapped[int] = mapped_column(default=0)               # order on the page

    facts: Mapped[list["Evidence"]] = relationship(
        back_populates="experience", order_by="Evidence.id", lazy="selectin")

    @property
    def label(self) -> str:
        return f"{self.title}, {self.organisation}" if self.title else self.organisation

    @property
    def code(self) -> str:
        return entry_code(self.id)


class Evidence(Timestamps, Base):
    """One fact about your work. Every resume bullet will have to cite one or more of these."""
    __tablename__ = "evidence"
    id: Mapped[int] = mapped_column(primary_key=True)
    experience_id: Mapped[int | None] = mapped_column(ForeignKey("experience.id"))
    source_id: Mapped[int | None] = mapped_column(ForeignKey("source_document.id"))
    work_area: Mapped[str] = mapped_column(String, default="")     # e.g. Pricing or Reporting
    category: Mapped[str] = mapped_column(String, default="responsibility")
    original_wording: Mapped[str] = mapped_column(Text)            # never changes once saved
    wording: Mapped[str] = mapped_column(Text)                     # your current version
    metrics: Mapped[str] = mapped_column(Text, default="")         # numbers found in the wording
    notes: Mapped[str] = mapped_column(Text, default="")
    warning: Mapped[str] = mapped_column(Text, default="")         # what the code checks found
    status: Mapped[str] = mapped_column(String, default=DRAFT)
    approved_at: Mapped[datetime | None] = mapped_column()

    experience: Mapped[Experience | None] = relationship(back_populates="facts", lazy="joined")
    source: Mapped[SourceDocument | None] = relationship(lazy="joined")
    skills: Mapped[list["Skill"]] = relationship(
        secondary=evidence_skill, back_populates="facts", lazy="selectin", order_by="Skill.name")

    @property
    def code(self) -> str:
        return fact_code(self.id)


class Skill(Timestamps, Base):
    __tablename__ = "skill"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String, unique=True)
    group: Mapped[str] = mapped_column("skill_group", String, default="")
    status: Mapped[str] = mapped_column(String, default=DRAFT)

    facts: Mapped[list[Evidence]] = relationship(
        secondary=evidence_skill, back_populates="skills", lazy="selectin")


class Answer(Timestamps, Base):
    """The answer bank: a standard application question and your answer."""
    __tablename__ = "answer"
    id: Mapped[int] = mapped_column(primary_key=True)
    topic: Mapped[str] = mapped_column(String, default="Other")
    question: Mapped[str] = mapped_column(Text, unique=True)
    hint: Mapped[str] = mapped_column(Text, default="")
    answer: Mapped[str] = mapped_column(Text, default="")
    ask_each_time: Mapped[bool] = mapped_column(default=False)     # check with you before using it


class Setting(Base):
    """A choice you made in the app, such as which Claude model to use."""
    __tablename__ = "setting"
    name: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[str] = mapped_column(String, default="")


class ResumeChange(Timestamps, Base):
    """One difference between a new version of your resume and what the app had. You decide what happens to it."""
    __tablename__ = "resume_change"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("source_document.id"))       # the new resume
    kind: Mapped[str] = mapped_column(String)            # changed, gone, end date, headline or summary
    evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence.id"))
    experience_id: Mapped[int | None] = mapped_column(ForeignKey("experience.id"))
    new_text: Mapped[str] = mapped_column(Text, default="")                        # empty when it is gone
    status: Mapped[str] = mapped_column(String, default="open")                    # open, accepted or kept

    fact: Mapped[Evidence | None] = relationship(lazy="joined")
    experience: Mapped[Experience | None] = relationship(lazy="joined")


class ReviewNote(Timestamps, Base):
    """One comment from the resume review, plus what you decided."""
    __tablename__ = "review_note"
    id: Mapped[int] = mapped_column(primary_key=True)
    evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence.id"))
    issue: Mapped[str] = mapped_column(String)
    comment: Mapped[str] = mapped_column(Text)
    question: Mapped[str] = mapped_column(Text, default="")
    answer: Mapped[str] = mapped_column(Text, default="")
    suggestion: Mapped[str] = mapped_column(Text, default="")
    warning: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String, default="open")    # open, done or dismissed

    fact: Mapped[Evidence | None] = relationship(lazy="joined")


# --- Jobs you may apply to (step 2) ----------------------------------------------------

TO_CHECK = "to check"    # Claude has read the job, and you haven't confirmed the details yet
CHECKED = "checked"      # you have, so it can be matched

IMPORTANCE = ["must", "nice"]
REQUIREMENT_KINDS = ["technical", "analytical", "strategic", "operational", "communication", "leadership"]
LEVELS = ["strong", "partial", "gap"]

# Where a job stands. "closed" means you decided not to go on with it.
STAGES = ["saved", "applied", "interview", "offer", "rejected", "closed"]
AFTER_APPLYING = ["applied", "interview", "offer", "rejected", "closed"]

# Which facts, and which jobs or degrees, back up each match.
match_evidence = Table(
    "match_evidence",
    Base.metadata,
    Column("match_id", ForeignKey("match.id"), primary_key=True),
    Column("evidence_id", ForeignKey("evidence.id"), primary_key=True),
)
match_experience = Table(
    "match_experience",
    Base.metadata,
    Column("match_id", ForeignKey("match.id"), primary_key=True),
    Column("experience_id", ForeignKey("experience.id"), primary_key=True),
)


class Job(Timestamps, Base):
    """A job post you saved, with its full text as it was that day."""
    __tablename__ = "job"
    id: Mapped[int] = mapped_column(primary_key=True)
    company: Mapped[str] = mapped_column(String, default="")
    title: Mapped[str] = mapped_column(String, default="")
    location: Mapped[str] = mapped_column(String, default="")
    employment_type: Mapped[str] = mapped_column(String, default="")
    seniority: Mapped[str] = mapped_column(String, default="")
    salary: Mapped[str] = mapped_column(String, default="")
    experience_needed: Mapped[str] = mapped_column(String, default="")
    education: Mapped[str] = mapped_column(String, default="")
    url: Mapped[str] = mapped_column(String, default="")
    text: Mapped[str] = mapped_column(Text)                        # never changes, even if the post does
    fingerprint: Mapped[str] = mapped_column(String, index=True)   # same text = same fingerprint
    warning: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String, default=TO_CHECK)  # to check, checked or removed
    matched_at: Mapped[datetime | None] = mapped_column()
    matched_mark: Mapped[str] = mapped_column(String, default="")  # step 2's version of the next line, kept for old matches
    matched_facts: Mapped[str] = mapped_column(Text, default="")   # each fact's fingerprint at the time of the match
    matched_model: Mapped[str] = mapped_column(String, default="")

    # Tracking (step 3)
    stage: Mapped[str] = mapped_column(String, default="saved")
    notes: Mapped[str] = mapped_column(Text, default="")
    next_step: Mapped[str] = mapped_column(String, default="")     # such as Follow up, or Interview with Priya
    next_step_on: Mapped[date | None] = mapped_column()
    applied_on: Mapped[date | None] = mapped_column()
    applied_fit: Mapped[int | None] = mapped_column()
    applied_record: Mapped[str] = mapped_column(Text, default="")  # the match and resume as they were when you applied

    requirements: Mapped[list["Requirement"]] = relationship(
        back_populates="job", order_by="Requirement.id", lazy="selectin", cascade="all, delete-orphan")

    @property
    def label(self) -> str:
        return ", ".join(part for part in (self.title, self.company) if part) or f"Job {self.id}"


class JobEvent(Base):
    """One line in a job's history, such as Applied or Interview."""
    __tablename__ = "job_event"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("job.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
    what: Mapped[str] = mapped_column(String)


class RemovedListing(Base):
    """A search result you didn't want, kept so that later searches leave it out."""
    __tablename__ = "removed_listing"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
    title: Mapped[str] = mapped_column(String)
    company: Mapped[str] = mapped_column(String, default="")
    location: Mapped[str] = mapped_column(String, default="")
    link: Mapped[str] = mapped_column(String)
    links: Mapped[str] = mapped_column(Text)                       # every copy of the job, one per line
    reason: Mapped[str] = mapped_column(String, default="")


class Requirement(Timestamps, Base):
    """One thing a job asks for."""
    __tablename__ = "requirement"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("job.id"), index=True)
    wording: Mapped[str] = mapped_column(Text)                     # short version, which you can edit
    job_text: Mapped[str] = mapped_column(Text, default="")        # the lines of the post it came from
    importance: Mapped[str] = mapped_column(String, default="must")
    kind: Mapped[str] = mapped_column(String, default="technical")
    skills: Mapped[str] = mapped_column(Text, default="")          # tools it names, one per line
    warning: Mapped[str] = mapped_column(Text, default="")

    job: Mapped[Job] = relationship(back_populates="requirements")
    match: Mapped["Match | None"] = relationship(
        back_populates="requirement", lazy="selectin", cascade="all, delete-orphan")


class Match(Timestamps, Base):
    """How well your facts support one requirement."""
    __tablename__ = "match"
    id: Mapped[int] = mapped_column(primary_key=True)
    requirement_id: Mapped[int] = mapped_column(ForeignKey("requirement.id"), unique=True)
    level: Mapped[str] = mapped_column(String)                     # strong, partial or gap
    explanation: Mapped[str] = mapped_column(Text, default="")
    missing: Mapped[str] = mapped_column(Text, default="")
    code_note: Mapped[str] = mapped_column(Text, default="")       # where the code checks disagree with Claude

    requirement: Mapped[Requirement] = relationship(back_populates="match")
    facts: Mapped[list[Evidence]] = relationship(secondary=match_evidence, lazy="selectin", order_by="Evidence.id")
    experiences: Mapped[list[Experience]] = relationship(
        secondary=match_experience, lazy="selectin", order_by="Experience.id")


class AIUsage(Base):
    """One row per call to Claude: what it was for and what it cost. Never the text itself."""
    __tablename__ = "ai_usage"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.now, index=True)
    step: Mapped[str] = mapped_column(String)
    model: Mapped[str] = mapped_column(String)
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    cache_read_tokens: Mapped[int] = mapped_column(default=0)      # part of input_tokens, at the reduced price
    cache_write_tokens: Mapped[int] = mapped_column(default=0)     # part of input_tokens, at 1.25 times the price
    job_id: Mapped[int | None] = mapped_column(index=True)         # the job it was for, if any
    cost_usd: Mapped[float] = mapped_column(default=0.0)
    outcome: Mapped[str] = mapped_column(String, default="ok")
