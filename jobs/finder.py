"""
jobs/finder.py: finds jobs for you to look through, and gets the full text of the ones you pick.

A search asks Hiring Cafe once for every title and place, and looks at every company you follow (companies.py).
Code then drops what doesn't fit or what you removed before, merges repeats and marks what you already saved.
Claude is not used, so a search is free. It only starts costing something when you save jobs, because Claude then reads each one.
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from urllib.parse import quote

from sqlalchemy import delete, select

import config
from ai.client import estimate_cost
from career.files import FileProblem
from db.database import session_scope
from db.models import REMOVED, Job, RemovedListing
from db.settings import load_choice, save_choice
from jobs import sources
from jobs.companies import CAFE, followed
from jobs.job_reader import LINK_ONLY, Post, same_link
from jobs.sources import Listing, SiteProblem


@dataclass
class Search:
    """What you are looking for. The app remembers the last one."""
    titles: list[str] = field(default_factory=lambda: list(config.SEARCH_TITLES))
    cities: list[str] = field(default_factory=lambda: list(config.CITIES))      # or any place you typed yourself
    days: int = 30
    max_years: int = 5


@dataclass
class Results:
    listings: list[Listing]      # the title has all the words you asked for
    similar: list[Listing]       # the site thought it fits, but the title is worded differently
    problems: list[str]


def last_search() -> Search:
    saved = load_choice("search")
    return Search(**json.loads(saved)) if saved else Search()


# --- Searching -------------------------------------------------------------------------

def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9+#]+", text.lower()))


def title_fits(title: str, wanted: list[str]) -> bool:
    """"Senior Product Analyst" fits "product analyst". "Product Owner" does not."""
    return any(_words(one) <= _words(title) for one in wanted)


def title_is_close(title: str, wanted: list[str]) -> bool:
    """"Senior Product Analyst" has the words side by side. "Analyst, Product Controllers" does not."""
    plain = f" {' '.join(re.findall(r'[a-z0-9+#]+', title.lower()))} "
    return any(f" {' '.join(re.findall(r'[a-z0-9+#]+', one.lower()))} " in plain for one in wanted)


def place_fits(location: str, cities: list[str]) -> bool:
    """A job that only says India could be in any of your Indian cities, so it stays in."""
    place = location.lower()
    typed = [city.lower() for city in cities if city not in config.CITIES]      # such as "berlin, germany"
    for city in typed:
        name, country = city.split(",")[0].strip(), city.split(",")[-1].strip()
        if _words(name) <= _words(place) or place.strip() == country:
            return True
    if len(typed) == len(cities):
        return False
    names = [name for city in cities if city in config.CITIES for name in config.CITIES[city]["names"]]
    if any(name in place for name in names):
        return True
    other_city = any(name in place for city in config.CITIES.values() for name in city["names"])
    return bool(re.search(r"\bindia\b", place)) and not other_city and place.count(",") < 2


def _ask_hiring_cafe(title: str, city: str, search: Search, companies: list[str] | None = None) -> list[Listing]:
    if city not in config.CITIES:
        # Hiring Cafe knows which places a job covers, even when it says "Germany or Europe", so trust its answer.
        return sources.search_hiring_cafe(title, city, search.days, search.max_years, companies)
    found = sources.search_hiring_cafe(title, config.CITIES[city]["place"], search.days, search.max_years,
                                       companies)
    return [job for job in found if place_fits(job.location, search.cities)]


def search_jobs(search: Search, on_progress=None) -> Results:
    """Ask every site, a few at a time. One site failing doesn't stop the others."""
    search.titles = [title for title in dict.fromkeys(" ".join(t.split()) for t in search.titles) if title]
    search.cities = [city for city in dict.fromkeys(" ".join(c.split()) for c in search.cities) if city]
    if not search.titles or not search.cities:
        raise SiteProblem("Enter at least one job title and one place.")
    save_choice("search", json.dumps(asdict(search)))

    questions = [(f"Hiring Cafe, {title} in {city}", _ask_hiring_cafe, (title, city, search))
                 for title in search.titles for city in search.cities]
    if len(questions) > config.MAX_SEARCHES:
        raise SiteProblem(f"That is {len(questions)} searches (titles times places) and the limit is "
                          f"{config.MAX_SEARCHES}. Pick fewer titles or places.")
    companies = followed()
    if through_cafe := [name for board, name in companies.items() if board.startswith(CAFE)]:
        # A second question for each title and place, about only these companies.
        questions += [(f"Hiring Cafe, your companies, {title} in {city}", _ask_hiring_cafe,
                       (title, city, search, through_cafe)) for title in search.titles for city in search.cities]
    questions += [(name, sources.company_jobs, (board, name))
                  for board, name in companies.items() if not board.startswith(CAFE)]

    def answer(question):
        name, ask, details = question
        try:
            return ask(*details), ""
        except SiteProblem as problem:
            return [], f"{name}: {problem}"
        except (AttributeError, KeyError, TypeError, ValueError):
            # The site changed the way it writes its answers.
            return [], f"{name}: sent something the app can't read."

    found, problems = [], []
    with ThreadPoolExecutor(config.SITES_AT_ONCE) as helpers:
        for number, (listings, problem) in enumerate(helpers.map(answer, questions), start=1):
            found += listings
            if problem:
                problems.append(problem)
            if on_progress:
                on_progress(number, len(questions))
    results = _sort_out(found, problems, search)
    _get_missing_texts(results.listings)
    return results


def _get_missing_texts(listings: list[Listing]) -> None:
    """
    Greenhouse leaves the text out of its lists, and the app needs it to see what a post says about visas. It is
    only fetched for the jobs that fit. If that fails the job is still shown, just without a note about visas.
    """
    def fetch(job: Listing) -> None:
        try:
            job.text = sources.read_job(job.site, job.board, job.job_id).text
        except (SiteProblem, AttributeError, KeyError, TypeError, ValueError):
            pass

    with ThreadPoolExecutor(config.SITES_AT_ONCE) as helpers:
        list(helpers.map(fetch, [job for job in listings if job.site == "greenhouse" and not job.text]))


def _sort_out(found: list[Listing], problems: list[str], search: Search) -> Results:
    oldest = date.today() - timedelta(days=search.days)
    unwanted = _unwanted()
    kept: dict[tuple, Listing] = {}
    # A company's own list comes first, so that copy wins over the same job on Hiring Cafe.
    for job in sorted(found, key=lambda job: job.site == "hiringcafe"):
        if job.posted and job.posted < oldest:
            continue
        # Hiring Cafe was asked for these titles and places. A company's list holds all of its jobs.
        if job.site != "hiringcafe" and not (
                title_fits(job.title, search.titles) and place_fits(job.location, search.cities)):
            continue
        if unwanted & {same_link(job.link), _describe(job)}:
            continue
        company = re.sub(r"\b(inc|ltd|limited|pvt|private)\b|\W", "", job.company.lower())
        first = kept.setdefault((company, " ".join(re.findall(r"\w+", job.title.lower()))), job)
        if first.site != job.site:
            first.copies.append(job.link)
    newest = sorted(kept.values(), key=lambda job: job.posted or date.min, reverse=True)
    fitting = [job for job in newest if title_fits(job.title, search.titles)]
    # sorted() keeps the order of equals, so each of the two groups stays newest first.
    return Results(listings=sorted(fitting, key=lambda job: not title_is_close(job.title, search.titles)),
                   similar=[job for job in newest if not title_fits(job.title, search.titles)], problems=problems)


# --- Results you don't want ------------------------------------------------------------

REASONS = ["Not relevant", "Low pay", "Not a match", "No visa sponsorship"]


def _describe(job: Listing | RemovedListing) -> str:
    """Finds a job again when it is posted a second time with a new link."""
    return " | ".join(" ".join(part.lower().split()) for part in (job.title, job.company, job.location))


def remove_listings(listings: list[Listing], reason: str) -> list[int]:
    """Leave these jobs out from now on. Returns the numbers that bring_back needs."""
    if reason not in REASONS:
        raise ValueError("Pick one of the reasons.")
    with session_scope() as session:
        removed = [RemovedListing(
            title=job.title, company=job.company, location=job.location, link=job.link, reason=reason,
            links="\n".join(same_link(link) for link in [job.link, *job.copies])) for job in listings]
        session.add_all(removed)
        session.flush()      # gives each one its number
        return [job.id for job in removed]


def bring_back(ids: list[int]) -> None:
    with session_scope() as session:
        session.execute(delete(RemovedListing).where(RemovedListing.id.in_(ids)))


def removed_listings() -> list[RemovedListing]:
    """The ones you removed last come first."""
    with session_scope() as session:
        return list(session.scalars(select(RemovedListing).order_by(RemovedListing.id.desc())))


def _unwanted() -> set[str]:
    """The links and descriptions of everything you removed."""
    removed = removed_listings()
    return {link for job in removed for link in job.links.splitlines()} | {_describe(job) for job in removed}


def saved_links() -> set[str]:
    """The links of the jobs in the tracker, so the results can say which ones you already have."""
    with session_scope() as session:
        links = session.scalars(select(Job.url).where(Job.status != REMOVED, Job.url != "")).all()
    return {same_link(link) for link in links}


def links_to_other_sites(search: Search) -> dict[str, str]:
    """Searches that open in your own browser, for sites that programs may not read or have to pay for."""
    title = search.titles[0]
    return {
        "LinkedIn": f"https://www.linkedin.com/jobs/search/?keywords={quote(title)}&location=India",
        "X": f"https://x.com/search?q={quote(f'hiring "{title}" India')}&f=live",
        "Naukri": f"https://www.naukri.com/{quote('-'.join(title.lower().split()))}-jobs",
    }


# --- Getting the full posts ------------------------------------------------------------

def get_posts(wanted: list[Listing | str], on_progress=None) -> list[Post]:
    """
    The full post for each search result or link. If one can't be read, its post has no text and says why.
    """
    names = followed()

    def read(one: Listing | str) -> Post:
        link, title = (one, one) if isinstance(one, str) else (one.link, _label(one))
        try:
            job = sources.read_link(one) if isinstance(one, str) else sources.read_job(one.site, one.board, one.job_id)
        except SiteProblem as problem:
            return Post(title=title, text="", link=link, problem=str(problem), to_paste=True)
        except (AttributeError, KeyError, TypeError, ValueError):
            return Post(title=title, text="", link=link, to_paste=True,
                        problem="The site sent something the app can't read. Open the job, copy its text and paste it.")
        job.company = names.get(f"{job.site}/{job.board}", job.company)
        # Many posts leave these out of the text itself, because the page shows them above it.
        top = "\n".join(part for part in (job.title, job.company, job.location) if part)
        return Post(title=_label(job), text=f"{top}\n\n{job.text}", link=job.link)

    posts = []
    with ThreadPoolExecutor(config.SITES_AT_ONCE) as helpers:
        for number, post in enumerate(helpers.map(read, wanted), start=1):
            posts.append(post)
            if on_progress:
                on_progress(number, len(wanted))
    return posts


def _label(job: Listing) -> str:
    return ", ".join(part for part in (job.title, job.company) if part)


def only_links(text: str) -> list[str]:
    """The links, if the text is nothing but links. Otherwise an empty list."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines or not all(LINK_ONLY.match(line) for line in lines):
        return []
    if len(lines) > config.MAX_LINKS:
        raise FileProblem(f"That is {len(lines)} links and the limit is {config.MAX_LINKS} at a time.")
    return list(dict.fromkeys(lines))


def estimate_saving(count: int) -> float:
    """Roughly what Claude costs to read this many posts: about 9,000 characters in and 2,500 tokens out for each."""
    return count * estimate_cost(9_000, 2_500)
