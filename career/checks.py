"""
career/checks.py: the fact checks that code can do with certainty.

They answer three questions about a sentence Claude wrote:
  - does it contain a number that is not in the source text?
  - does it name one of your saved skills that is not in the source text?
  - does it use any other name (a word with a capital letter) that is not in the source text?
The last one catches tools the app has never heard of. It can also flag a harmless word, so a
result here is a prompt to look, not proof that something is wrong.

Reading a job post uses them too, and so will step 3 (tailoring resumes).
"""

import re

NUMBER_WORDS = {
    "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
    "nine": "9", "ten": "10", "eleven": "11", "twelve": "12",
}  # "one" is left out: "one of the teams" is not a number claim

# A number, optionally the end of a range (50-60), optionally a unit straight after it.
NUMBER = re.compile(
    r"(\d[\d,]*(?:\.\d+)?)(?:\s*[-–—]\s*(\d[\d,]*(?:\.\d+)?))?"
    r"\s?(%|percent\b|per cent\b|x\b|k\b|m\b|mn\b|million\b|b\b|bn\b|billion\b|lakhs?\b|crores?\b|cr\b)?",
    re.IGNORECASE)
SAME_UNIT = {"percent": "%", "per cent": "%", "mn": "m", "million": "m", "bn": "b", "billion": "b",
             "lakhs": "lakh", "crores": "crore", "cr": "crore"}


def numbers_in(text: str) -> list[str]:
    """Every number in the text in one standard form: '50–60%' gives ['50%', '60%'], '$1 billion' gives ['1b']."""
    for word, digit in NUMBER_WORDS.items():
        text = re.sub(rf"\b{word}\b", digit, text, flags=re.IGNORECASE)
    found = []
    for first, second, unit in NUMBER.findall(text):
        unit = SAME_UNIT.get(unit.lower(), unit.lower())
        for number in (first, second):
            if number:
                number = number.replace(",", "")
                if "." in number:
                    number = number.rstrip("0").rstrip(".")
                if number + unit not in found:
                    found.append(number + unit)
    return found


def new_numbers(wording: str, source: str) -> list[str]:
    """Numbers in the wording that the source does not contain."""
    allowed = numbers_in(source)
    return [n for n in numbers_in(wording) if n not in allowed]


def mentions(term: str, text: str) -> bool:
    """True if the text contains the term as a whole word: 'SQL' is in 'SQL queries' but not in 'MySQL'."""
    term = " ".join(term.split())
    text = " ".join(text.split())
    return bool(term) and re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text, re.IGNORECASE) is not None


def only_if_written(value: str, text: str) -> str:
    """Keep a detail Claude reported only if the text really contains it. Otherwise return ''."""
    return value.strip() if mentions(value, text) else ""


def new_skills(wording: str, source: str, known_skills: list[str]) -> list[str]:
    """Known skills or tools named in the wording but not in the source."""
    return [s for s in known_skills if mentions(s, wording) and not mentions(s, source)]


def new_names(wording: str, source: str) -> list[str]:
    """Words with a capital letter, such as Tableau or BigQuery, that the source does not contain."""
    found = []
    for sentence in re.split(r"(?<=[.!?:])\s+", wording):
        # Skip each sentence's first word, which has a capital anyway.
        for word in re.findall(r"[^\s,;:()/]+", sentence)[1:]:
            word = word.strip(".!?'\"“”‘’").removesuffix("'s").removesuffix("’s")
            if re.search(r"[A-Z]", word) and not mentions(word, source) and word not in found:
                found.append(word)
    return found


def check_wording(wording: str, source: str, known_skills: list[str]) -> str:
    """Run all three checks. Returns a sentence describing the problem, or '' if there is none."""
    problems = []
    if numbers := new_numbers(wording, source):
        problems.append(f"Number not in your source: {', '.join(numbers)}.")
    skills = new_skills(wording, source, known_skills)
    names = [n for n in new_names(wording, source) if not any(mentions(n, s) for s in skills)]
    if skills or names:
        problems.append(f"Tool, skill or name not in your source: {', '.join(skills + names)}.")
    return " ".join(problems)
