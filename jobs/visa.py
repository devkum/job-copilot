"""
jobs/visa.py: finds what a job post says about visa sponsorship.

This is a plain word search and not Claude, so it is free. It reads one sentence at a time and always returns the
sentence itself, because only you can judge it. Most posts say nothing about visas. That means "unknown", not "no".
"""

import re
from dataclasses import dataclass

NO, RIGHT_TO_WORK, YES = "no", "right to work", "yes"

WORTH_READING = re.compile(r"visa|sponsor|right to work|authori[sz]ed to work", re.I)
# Other kinds of sponsor, such as "executive sponsorship" or "sponsored events".
OTHER_SPONSORS = re.compile(
    r"\b(?:executive|event|conference|bin|bank|technical|brand|c-suite|sports?|marketing|strategic|project)\W+"
    r"sponsor\w*|\bsponsorships\b|\bsponsored\b|\bsponsor (?:banks?|events?)\b", re.I)

NOT = r"(?:unable|cannot|not|no longer|never|\w+n't)\b"
# Up to 60 characters, but not past "we can": "If you do not have a visa, we can offer sponsorship" is a yes.
GAP = r"(?:(?!\bwe (?:can|will|do|may|offer|provide|also)\b(?! not)).){0,60}"
SAYS_NO = re.compile(
    rf"\b{NOT}{GAP}\b(?:sponsorship|sponsor|visa support)\b"                        # cannot offer sponsorship
    rf"|\b(?:sponsorship|visa support)\b.{{0,40}}\b{NOT}.{{0,20}}\b(?:offered|available|provided|supported|possible)"
    r"|\bno (?:visa |work |immigration )*(?:sponsorship|support)\b"
    rf"|\bwithout\b{GAP}\b(?:sponsorship|visa support)\b", re.I)                       # work here without sponsorship
SAYS_YES = re.compile(
    r"\b(?:offer|offers|offering|provide|provides|providing|include|includes)\b.{0,50}\b(?:visa|sponsorship)\b"
    r"|\b(?:can|able to|will|do|we|happy to)\b.{0,20}\bsponsor\b.{0,30}\bvisas?\b"
    r"|\bvisa (?:sponsorship|support|assistance)\b"
    r"|\bsponsorship\b.{0,20}\b(?:available|offered|provided)\b", re.I)
NEEDS_RIGHT = re.compile(r"\b(?:right to work|authori[sz]ed to work) in\b", re.I)


@dataclass
class VisaNote:
    says: str        # no, right to work, or yes
    sentence: str    # the post's own words


def visa_note(text: str) -> VisaNote | None:
    """The most important thing the post says about visas, or None if it says nothing the app recognises."""
    found = {}
    for sentence in re.split(r"\n|(?<=[.!?;])\s+", text):
        if not WORTH_READING.search(sentence):
            continue
        plain = OTHER_SPONSORS.sub(" ", sentence.replace("’", "'"))
        if SAYS_NO.search(plain):
            says = NO
        elif SAYS_YES.search(plain) and not plain.rstrip().endswith("?"):
            says = YES
        elif NEEDS_RIGHT.search(plain):
            says = RIGHT_TO_WORK
        else:
            continue
        found.setdefault(says, VisaNote(says, sentence.strip(" -•*\t")[:300]))
    # A refusal comes first, because it is what you would want to know before applying.
    return found.get(NO) or found.get(YES) or found.get(RIGHT_TO_WORK)
