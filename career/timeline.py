"""
career/timeline.py: works out how long you have worked, from the dates on your jobs.

This is arithmetic, so code does it and Claude is only told the answer.
"""

import re
from datetime import date

from db.models import Experience

MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
STILL_THERE = {"present", "current", "now", "today", "ongoing", "till date"}


def month_number(text: str, today: date) -> int | None:
    """
    Turn '03/2022', '2022-03' or 'Mar 2022' into one running count of months, so dates can be subtracted.
    Returns None if the month isn't clear, for example for '2022' alone.
    """
    text = text.strip().lower()
    if text in STILL_THERE:
        return today.year * 12 + today.month
    if match := re.fullmatch(r"(\d{1,2})\s*[/.\-]\s*(\d{4})", text):
        month, year = int(match[1]), int(match[2])
    elif match := re.fullmatch(r"(\d{4})\s*[/.\-]\s*(\d{1,2})", text):
        year, month = int(match[1]), int(match[2])
    elif (match := re.fullmatch(r"([a-z]{3,9})\.?,?\s+(\d{4})", text)) and match[1][:3] in MONTHS:
        month, year = MONTHS.index(match[1][:3]) + 1, int(match[2])
    else:
        return None
    return year * 12 + month if 1 <= month <= 12 else None


def months_in(experience: Experience, today: date | None = None) -> set[int]:
    """Every month of this job, counting its first and last. Empty if its dates aren't clear."""
    today = today or date.today()
    start, end = month_number(experience.start_date, today), month_number(experience.end_date, today)
    return set(range(start, end + 1)) if start and end else set()


def total_months(jobs: list[Experience], today: date | None = None) -> int:
    """Months worked across all jobs. A month spent in two jobs at once counts once."""
    return len(set().union(*(months_in(job, today) for job in jobs)))


def in_words(months: int) -> str:
    """26 gives '2 years 2 months'."""
    years, rest = divmod(months, 12)
    parts = [f"{n} {word}{'' if n == 1 else 's'}" for n, word in ((years, "year"), (rest, "month")) if n]
    return " ".join(parts) or "0 months"
