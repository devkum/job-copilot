"""
jobs/companies.py: the companies you follow. Every search also looks for jobs at these companies.

You add them on the Find jobs screen and they are saved in your own database, so no code has to change.
Each company is followed in one of two ways:
  its own job list      the app reads every open job. Works on Greenhouse, Lever and Ashby.
  through Hiring Cafe   works for any company it knows, but gives at most one job per search.
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import config
from db.settings import load_choice, save_choice
from jobs import sources
from jobs.sources import SITE_NAMES, SiteProblem

LISTS = {"greenhouse": "https://boards.greenhouse.io/", "lever": "https://jobs.lever.co/",
         "ashby": "https://jobs.ashbyhq.com/"}
CAFE = "hiringcafe/"
A_LINK = re.compile(r"https?://\S+|\b(?:[\w-]+\.)+[a-z]{2,}/\S*", re.I)


@dataclass
class Way:
    """One way to follow a company, with something to recognise it by."""
    board: str           # such as "lever/paytm", or "hiringcafe/Bolt"
    name: str
    site_name: str
    jobs: int = 0        # open jobs, if the whole list could be read
    example: str = ""    # one of its jobs, so you can see that it is the right company
    link: str = ""       # its careers page


@dataclass
class Found:
    """What the app found for one line you typed."""
    line: str
    ways: list[Way] = field(default_factory=list)      # the best one first
    problem: str = ""


# --- The list you keep -----------------------------------------------------------------

def followed() -> dict[str, str]:
    """{"lever/paytm": "Paytm", "hiringcafe/Bolt": "Bolt"}"""
    saved = load_choice("companies")
    return json.loads(saved) if saved else dict(config.COMPANIES)


def followed_with_links() -> list[dict]:
    """The same list for the screen, in alphabetical order."""
    pages = json.loads(load_choice("company_links") or "{}")
    return sorted(({"board": board, "name": name, "site_name": SITE_NAMES[board.split("/")[0]],
                    "link": pages.get(board, "") or careers_page(board)} for board, name in followed().items()),
                  key=lambda company: company["name"].lower())


def careers_page(board: str) -> str:
    site, _, code = board.partition("/")
    return LISTS[site] + code if site in LISTS else ""


def follow(wanted: list[Way]) -> None:
    companies, pages = followed(), json.loads(load_choice("company_links") or "{}")
    for way in wanted:
        site, _, code = way.board.partition("/")
        readable = way.board == CAFE + way.name or (site in LISTS and re.fullmatch(sources.NAME, code))
        if not way.name.strip() or not readable:
            raise ValueError(f"The app can't follow {way.name or 'a company without a name'}.")
        companies[way.board] = way.name
        if way.link.startswith("http"):
            pages[way.board] = way.link
    save_choice("companies", json.dumps(companies))
    save_choice("company_links", json.dumps(pages))


def unfollow(boards: list[str]) -> None:
    save_choice("companies", json.dumps({b: name for b, name in followed().items() if b not in boards}))


# --- Looking up what you typed ---------------------------------------------------------

def look_up(text: str, on_progress=None) -> list[Found]:
    """One company on each line: a name, a link, or a name and a link. Nothing is saved yet."""
    lines = list(dict.fromkeys(line.strip() for line in text.splitlines() if line.strip()))
    if not lines:
        raise ValueError("Type at least one company name or link.")
    if len(lines) > config.MAX_COMPANIES:
        raise ValueError(f"That is {len(lines)} companies and the limit is {config.MAX_COMPANIES} at a time.")
    already = followed()
    found = []
    with ThreadPoolExecutor(config.SITES_AT_ONCE) as helpers:
        for number, one in enumerate(helpers.map(lambda line: _look_up_one(line, already), lines), start=1):
            found.append(one)
            if on_progress:
                on_progress(number, len(lines))
    return found


def _look_up_one(line: str, already: dict[str, str]) -> Found:
    link = A_LINK.search(line)
    link = link[0].rstrip(".,;)") if link else ""
    if link and not link.startswith("http"):
        link = "https://" + link
    # In a row copied from a spreadsheet, the name is the first cell.
    name = next((cell for cell in (part.strip(" ,;:-") for part in A_LINK.sub("\t", line).split("\t")) if cell), "")

    ways = []
    if board := sources.board_from_link(link):
        way, problem = _own_list(board, name, link)
        if problem:
            return Found(line, problem=problem)
        ways = [way]
    else:
        name = name or _name_from_link(link)
        if not link:
            # Many companies use their own name in the address of their list, so it is worth a try.
            words = re.findall(r"[a-z0-9]+", name.lower())
            codes = dict.fromkeys(["".join(words), "-".join(words)])
            guesses = [f"{site}/{code}" for site in LISTS for code in codes if code]
            ways = [way for way, _ in (_own_list(board, name, "") for board in guesses) if way and way.jobs]
            ways.sort(key=lambda way: -way.jobs)
        ways.append(_through_hiring_cafe(name, link))
    if taken := next((way for way in ways if way.board in already), None):
        return Found(line, problem=f"You already follow {already[taken.board]}.")
    return Found(line, ways)


def _own_list(board: str, name: str, link: str) -> tuple[Way | None, str]:
    try:
        jobs = sources.company_jobs(board)      # also proves that the list exists
    except SiteProblem as problem:
        return None, str(problem)
    except (AttributeError, KeyError, TypeError, ValueError):
        return None, "The site sent something the app can't read."
    code = board.split("/")[1]
    own_name = jobs[0].company if jobs else ""
    name = name or (own_name if own_name not in ("", code) else re.sub(r"[-_.]+|%20", " ", code).title())
    return Way(board, name, SITE_NAMES[board.split("/")[0]], len(jobs), _example(jobs), link or careers_page(board)), ""


def _through_hiring_cafe(name: str, link: str) -> Way:
    try:
        jobs = sources.search_hiring_cafe("", companies=[name])
    except SiteProblem:
        jobs = []      # it can still be followed. The next search tells if there is a problem
    return Way(CAFE + name, name, SITE_NAMES["hiringcafe"], 0, _example(jobs), link)


def _example(jobs: list[sources.Listing]) -> str:
    return " in ".join(part for part in (jobs[0].title, jobs[0].location) if part) if jobs else ""


def _name_from_link(link: str) -> str:
    """https://careers.sample.com is Sample, and https://apply.workable.com/sample/ is Sample too."""
    parts = urlsplit(link)
    host = (parts.hostname or "").removeprefix("www.").split(".")
    path = [part for part in parts.path.split("/") if part]
    if host[-2:] in (["workable", "com"], ["smartrecruiters", "com"]) and path:
        name = path[0]
    elif host[-2:] == ["teamtailor", "com"]:
        name = host[0]
    else:
        name = host[-3] if len(host) > 2 and host[-2] in ("co", "com") else host[-2] if len(host) > 1 else host[0]
    return re.sub(r"[-_]+", " ", name).title()
