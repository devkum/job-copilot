"""
jobs/matching.py: compares a job's requirements with your approved facts, and works out the fit score.

  1. Claude labels each requirement strong, partial or gap, and cites the facts behind it.
  2. Code throws out any fact ID that doesn't exist or isn't approved. A match with no fact left becomes a gap.
  3. Code looks for named skills and years of experience itself, and notes where it disagrees with Claude.
  4. Code does the score arithmetic.

When your facts change, only the requirements that could be affected are matched again. See needs_matching().
"""

import json
import re
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select

import config
from ai.client import AIError, AIUnavailable, ask, estimate_cost
from ai.shapes import JobMatch, RequirementMatch
from career import store
from career.checks import NUMBER_WORDS, mentions
from career.files import fingerprint
from career.timeline import in_words, months_in, total_months
from db.database import session_scope
from db.models import APPROVED, IMPORTANCE, LEVELS, Evidence, Experience, Job, Match, Requirement
from db.settings import current_model


# --- What Claude gets to see -----------------------------------------------------------

@dataclass
class Career:
    """Only what you have approved: facts, and the jobs and degrees whose details you confirmed."""
    facts: list[Evidence]
    experiences: list[Experience]

    @property
    def jobs(self) -> list[Experience]:
        return [e for e in self.experiences if e.kind == "job"]

    @property
    def unclear_dates(self) -> list[Experience]:
        return [job for job in self.jobs if not months_in(job)]


def approved_career() -> Career:
    return Career(facts=store.list_facts(APPROVED),
                  experiences=[e for e in store.list_experiences() if e.status == APPROVED])


def _describe_fact(fact: Evidence) -> str:
    row = f"  {fact.code} [{fact.work_area or 'general'}] {fact.wording}"
    if fact.skills:
        row += f" (skills: {', '.join(skill.name for skill in fact.skills)})"
    if fact.notes:
        row += "\n    Notes: " + " ".join(fact.notes.split())
    return row


def _describe_entry(entry: Experience) -> str:
    dates = " to ".join(d for d in (entry.start_date, entry.end_date) if d) or "no dates"
    return f"{entry.code} {entry.kind}: {entry.label} ({dates})"


def _describe_career(career: Career) -> str:
    """Your facts grouped by job, as plain text."""
    confirmed = {e.id: e for e in career.experiences}
    groups: dict[int | None, list[Evidence]] = {e.id: [] for e in career.experiences}
    for fact in career.facts:
        groups.setdefault(fact.experience_id, []).append(fact)

    parts = []
    for experience_id, facts in groups.items():
        if entry := confirmed.get(experience_id):
            heading = _describe_entry(entry)
        elif facts[0].experience:
            heading = f"{facts[0].experience.label} (dates not confirmed)"
        else:
            heading = "NOT LINKED TO A JOB"
        parts.append("\n".join([heading, *(_describe_fact(fact) for fact in facts)]))
    return "\n\n".join(parts)


def _describe_requirements(requirements: list[Requirement]) -> str:
    return "\n".join(f"R{n}: {r.wording}\n    The post says: {' / '.join(r.job_text.splitlines())}"
                     for n, r in enumerate(requirements, start=1))


def _describe_years(career: Career) -> str:
    rows = [f"{job.code}: {in_words(len(months_in(job)))}" for job in career.jobs if months_in(job)]
    if not rows:
        return "Not known, because no job has clear dates."
    text = f"{in_words(total_months(career.jobs))} in total\n" + "\n".join(rows)
    if career.unclear_dates:
        text += "\nNot counted, because the dates are unclear: " + ", ".join(j.code for j in career.unclear_dates)
    return text


# --- What has changed since a match ----------------------------------------------------

def career_marks(career: Career) -> dict[str, str]:
    """A fingerprint for each fact and entry, such as {"F-007": "a1b2..."}. Any edit gives a new one."""
    rows = {fact.code: _describe_fact(fact) for fact in career.facts}
    rows |= {entry.code: _describe_entry(entry) for entry in career.experiences}
    return {code: fingerprint(row)[:16] for code, row in rows.items()}


@dataclass
class Changes:
    touched: set[str]      # facts that were edited, removed or are no longer approved
    gained: bool           # something new or newly worded could support more than before


def changes_since(matched_facts: str, now: dict[str, str]) -> Changes | None:
    """Compare your facts now with the ones a match was based on. None means there is no match to compare with."""
    if not matched_facts:
        return None
    before = json.loads(matched_facts)
    return Changes(touched={code for code, mark in before.items() if now.get(code) != mark},
                   gained=any(before.get(code) != mark for code, mark in now.items()))


def needs_matching(level: str | None, cited: set[str], changes: Changes | None) -> bool:
    """
    Could the change alter this requirement's result?
      - no result yet: yes
      - it cites a fact that was edited or removed: yes
      - it is a gap or partial match, and there is something new: yes, the new fact may fill it
      - otherwise the old result still stands, and matching it again would be money for nothing
    """
    return (level is None or changes is None or bool(cited & changes.touched)
            or (changes.gained and level != "strong"))


def _cited(match: Match) -> set[str]:
    return {row.code for row in (*match.facts, *match.experiences)}


def to_match(job: Job, career: Career | None = None) -> list[Requirement]:
    """The requirements that need matching, or matching again. Always empty for a job you have applied to."""
    if job.applied_on:
        return []
    changes = changes_since(job.matched_facts, career_marks(career or approved_career()))
    return [r for r in job.requirements
            if needs_matching(r.match and r.match.level, _cited(r.match) if r.match else set(), changes)]


def keep_old_matches() -> None:
    """
    Matches made before version 3 didn't record each fact separately, only one fingerprint for everything.
    If that fingerprint still fits, the match is up to date, so record its facts now. This runs at startup.
    """
    with session_scope() as session:
        old = list(session.scalars(select(Job).where(Job.matched_mark != "", Job.matched_facts == "")))
    if not old:
        return
    career = approved_career()
    everything = _describe_career(career)
    with session_scope() as session:
        for job in old:
            if job.matched_mark == fingerprint(everything + _describe_requirements(job.requirements)):
                session.get(Job, job.id).matched_facts = json.dumps(career_marks(career))


# --- Matching --------------------------------------------------------------------------

def _shared_material(career: Career) -> str:
    """The part of the request that is the same for every job, so it can be cached."""
    return (f"YEARS OF WORK EXPERIENCE (worked out by code)\n{_describe_years(career)}\n\n"
            f"THE PERSON'S APPROVED FACTS\n{_describe_career(career)}")


def estimate(requirement_counts: list[int]) -> float:
    """Roughly what matching will cost, given how many requirements each job needs matched."""
    career_length = len(_shared_material(approved_career()))
    # About 200 characters to describe a requirement, and about 200 tokens to think about and answer it.
    return sum(estimate_cost(career_length + 200 * count + 3000, 200 * count) for count in requirement_counts if count)


def match_job(job_id: int, client=None, everything: bool = False) -> None:
    """Match the requirements that need it. everything=True matches all of them again, say with another model."""
    career = approved_career()
    if not career.facts:
        raise AIError("Approve some facts on the Career facts page first. Only approved facts are used.")
    with session_scope() as session:
        job = session.get(Job, job_id)
    if job.applied_on:
        raise AIError("You have applied to this job, so its match is kept as it was.")
    requirements = job.requirements if everything else to_match(job, career)
    if not requirements:
        return
    names = {f"R{n}": r.id for n, r in enumerate(requirements, start=1)}
    material = f"JOB\n{job.label}\n\nREQUIREMENTS\n{_describe_requirements(requirements)}"

    def find_problem(reply: JobMatch) -> str:
        """Every requirement needs exactly one answer. Otherwise Claude is asked once more."""
        answered = [m.requirement for m in reply.matches]
        skipped = [name for name in names if name not in answered]
        repeated = [name for name in names if answered.count(name) > 1]
        return " ".join(f"{word}: {', '.join(found)}." for word, found in
                        (("No entry for", skipped), ("More than one entry for", repeated)) if found)

    reply = ask("match_job", material, JobMatch, client=client, find_problem=find_problem,
                shared=_shared_material(career), cache=True, job_id=job_id)

    facts = {fact.code: fact.id for fact in career.facts}
    entries = {entry.code: entry.id for entry in career.experiences}
    with session_scope() as session:
        job = session.get(Job, job_id)
        for requirement in job.requirements:
            if requirement.id in names.values():
                requirement.match = None
        session.flush()
        for found in reply.matches:
            if found.requirement not in names:
                continue
            requirement = session.get(Requirement, names[found.requirement])
            cited = [] if found.level == "gap" else list(dict.fromkeys(found.evidence))
            match = Match(
                explanation=found.explanation.strip(), missing=found.missing.strip(),
                facts=[session.get(Evidence, facts[code]) for code in cited if code in facts],
                experiences=[session.get(Experience, entries[code]) for code in cited if code in entries])
            supported = bool(match.facts or match.experiences)
            match.level = found.level if supported else "gap"
            match.code_note = _check_match(requirement, found, supported, career)
            requirement.match = match
        job.matched_at = datetime.now()
        job.matched_facts = json.dumps(career_marks(career))
        job.matched_model = current_model()


def match_many(job_ids: list[int], on_progress=None, client=None) -> str:
    """Match jobs one after another, saving each as it finishes. Returns what went wrong, or '' if nothing did."""
    problems = []
    for number, job_id in enumerate(job_ids):
        if on_progress:
            on_progress(number)
        try:
            match_job(job_id, client=client)
        except AIUnavailable as problem:
            return f"Stopped after {number} of {len(job_ids)} jobs. {problem}"
        except AIError:
            problems.append(job_id)
    return f"Not matched: {len(problems)}. Claude's replies for them could not be used. Try again." if problems else ""


# --- The code's own checks -------------------------------------------------------------

YEARS = re.compile(rf"\b(\d+|{'|'.join(NUMBER_WORDS)})\s*\+?\s*(?:(?:-|–|to)\s*\w+\s*\+?\s*)?(?:years?|yrs?)\b",
                   re.IGNORECASE)


ONE_OF = re.compile(r"\bor\b|\bsuch as\b|\blike\b|\be\.g\.", re.IGNORECASE)


def years_asked(text: str) -> int:
    """The lowest number of years a requirement asks for: '3-5 years' gives 3. 0 if it names none."""
    match = YEARS.search(text)
    return int(NUMBER_WORDS.get(match[1].lower(), match[1])) if match else 0


def facts_naming(skill: str, facts: list[Evidence]) -> list[Evidence]:
    """Facts that mention a skill by name or are linked to it, allowing for 'A/B test' and 'A/B testing'."""
    words = store._root_words(skill)
    return [fact for fact in facts if mentions(skill, fact.wording)
            or any(store._root_words(s.name) == words for s in fact.skills)]


def _check_match(requirement: Requirement, found: RequirementMatch, supported: bool, career: Career) -> str:
    """Where the code's own look at your facts disagrees with Claude's label. You decide who is right."""
    if found.level != "gap" and not supported:
        return f"Claude called this {found.level} without citing an approved fact, so it counts as a gap."
    notes = []
    skills = requirement.skills.splitlines()
    named = [skill for skill in skills if facts_naming(skill, career.facts)]
    # For "Tableau or Power BI", one of them is enough, so the other isn't missing.
    one_is_enough = bool(named) and ONE_OF.search(requirement.wording) is not None
    listed = {skill.name.lower() for skill in store.list_skills() if skill.status == APPROVED}
    for skill in skills:
        if found.level == "gap" and skill in named:
            notes.append(f"Claude sees a gap, but {facts_naming(skill, career.facts)[0].code} names {skill}.")
        elif found.level == "gap" and skill.lower() in listed:
            notes.append(f"{skill} is on your approved skills list, but no approved fact shows it.")
        elif found.level == "strong" and skill not in named and not one_is_enough:
            notes.append(f"Claude calls this strong, but no approved fact names {skill}.")
    years = years_asked(requirement.wording)
    worked = total_months(career.jobs)
    if found.level == "strong" and worked < years * 12 and not career.unclear_dates:
        notes.append(f"This asks for {years} years, and your confirmed job dates add up to {in_words(worked)}.")
    return " ".join(notes)


# --- The fit score ---------------------------------------------------------------------

@dataclass
class FitScore:
    percent: int
    earned: float
    possible: float
    rows: list[dict]       # one per importance, for the "how it is worked out" table


def fit_score(job: Job) -> FitScore | None:
    """
    Points earned out of points possible. None until every requirement has a match.
    It is worked out fresh each time, so changing must to nice changes the score at once.
    """
    return score_of([(r.importance, r.match.level if r.match else None) for r in job.requirements])


def score_of(results: list[tuple[str, str | None]]) -> FitScore | None:
    """The same, from (importance, level) pairs."""
    if not results or any(level is None for _, level in results):
        return None
    rows, earned, possible = [], 0.0, 0.0
    for importance in IMPORTANCE:
        weight = config.IMPORTANCE_WEIGHTS[importance]
        levels = [level for each, level in results if each == importance]
        points = weight * sum(config.LEVEL_POINTS[level] for level in levels)
        rows.append({"importance": importance, **{level: levels.count(level) for level in LEVELS},
                     "earned": points, "possible": float(weight * len(levels))})
        earned += points
        possible += weight * len(levels)
    # int(x + 0.5) rounds halves up, as a spreadsheet does. Python's round() would turn 62.5 into 62.
    return FitScore(percent=int(100 * earned / possible + 0.5), earned=earned, possible=possible, rows=rows)
