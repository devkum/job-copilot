"""
ai/shapes.py: the exact shape each of Claude's replies must have.

Think of these as forms: Claude has to fill in every field, and nothing else fits.
"""

from typing import Literal

from pydantic import BaseModel, Field

Category = Literal["achievement", "responsibility", "project", "education", "certification"]


# --- Reading a resume. Claude points at line numbers; our code copies the text. ---------

class FoundExperience(BaseModel):
    ref: int = Field(description="1, 2, 3... in the order they appear. Facts point to this number.")
    kind: Literal["job", "project", "education"]
    organisation: str = Field(description="Copied exactly. For a project, the project's name.")
    title: str = Field(description="Job title or degree, copied exactly. Empty if there is none.")
    location: str = Field(description="Copied exactly, or empty.")
    start_date: str = Field(description="Copied exactly as written, or empty.")
    end_date: str = Field(description="Copied exactly as written, or empty.")
    lines: list[int] = Field(description="The heading lines for this entry.")


class SkillInFact(BaseModel):
    written: str = Field(description="The skill or tool exactly as these lines write it.")
    skill: str = Field(description="If the skills section lists the same skill under another spelling, "
                                   "that spelling. Otherwise the same as written.")


class FoundFact(BaseModel):
    lines: list[int] = Field(description="All the lines that make up this one bullet, in order.")
    experience_ref: int | None = Field(description="The ref of the entry it belongs to, or null if unclear.")
    work_area: str = Field(description="The sub-heading it sits under, without any tagline, or empty.")
    category: Category
    skills: list[SkillInFact] = Field(description="Skills and tools named in these lines.")


class FoundSkill(BaseModel):
    name: str = Field(description="Spelled as written.")
    group: str = Field(description="The label of the list it is in, or empty.")
    line: int


class OtherLine(BaseModel):
    line: int
    reason: Literal["contact details", "heading", "other"]


class ResumeReading(BaseModel):
    headline_lines: list[int]
    summary_lines: list[int]
    experiences: list[FoundExperience]
    facts: list[FoundFact]
    skills: list[FoundSkill]
    other_lines: list[OtherLine]


# --- Quick add -------------------------------------------------------------------------

class FollowUpQuestions(BaseModel):
    understood: str = Field(description="One or two sentences on what you understood, for the person to check.")
    questions: list[str] = Field(description="Two to five short questions.")


class DraftFact(BaseModel):
    wording: str
    work_area: str = Field(description="A short label if the person named one, or empty.")
    category: Category
    skills: list[str] = Field(description="Skills and tools the person said they used here, spelled as written.")


class DraftFacts(BaseModel):
    facts: list[DraftFact]


# --- Resume review ----------------------------------------------------------------------

class FoundIssue(BaseModel):
    fact_id: str = Field(description="For example F-007.")
    issue: Literal["vague", "missing result", "unclear role", "conflict"]
    comment: str = Field(description="One sentence on what is weak and why it matters.")
    question: str = Field(description="One question whose answer would fix it.")


class ResumeReview(BaseModel):
    issues: list[FoundIssue]


class BetterWording(BaseModel):
    wording: str = Field(description="The improved bullet, or the current one if the answer adds nothing.")
