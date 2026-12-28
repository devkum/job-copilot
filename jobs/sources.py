"""
jobs/sources.py: reads job posts from the websites that offer them to programs.

  Hiring Cafe             a search engine over many companies' career pages. It has an official, free search for AI tools.
  Greenhouse, Lever, Ashby   services that run companies' career pages. Each company has a public list of its open jobs.

None of them needs an account or a password, and Claude is not involved, so everything here is free.
LinkedIn and X are left out on purpose: LinkedIn's terms forbid programs that read its pages, and X charges for it.

Every site describes a job in its own way. This file turns all of them into the same Listing.
"""

import html
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from urllib.parse import parse_qs, urlsplit

import requests

import config

HIRING_CAFE = "https://hiringcafe.com/api/mcp"
SITE_NAMES = {"hiringcafe": "Hiring Cafe", "greenhouse": "Greenhouse", "lever": "Lever", "ashby": "Ashby"}


class SiteProblem(Exception):
    """A website didn't give what we asked for. The message is written for the person using the app."""


@dataclass
class Listing:
    """One job on one website, before you decide whether to save it."""
    site: str
    job_id: str
    title: str
    company: str
    link: str
    location: str = ""
    posted: date | None = None
    summary: str = ""
    text: str = ""       # the full post, if the site sent it along with the list
    board: str = ""      # which company's list it came from, for the sites that work that way
    pay: str = ""        # as the site shows it. Most posts leave it out
    copies: list[str] = field(default_factory=list)      # links to the same job on other sites


def _get(url: str, method: str = "GET", **options):
    """Ask a website for data and return it as Python lists and dictionaries."""
    site = urlsplit(url).netloc
    try:
        reply = requests.request(method, url, timeout=config.SITE_TIMEOUT, **options)
    except requests.RequestException as problem:
        raise SiteProblem(f"Could not reach {site}. Check your internet connection and try again.") from problem
    if reply.status_code == 404:
        raise SiteProblem(f"{site} has nothing at that address. The job may have been taken down.")
    if reply.status_code == 429:
        raise SiteProblem(f"{site} asks us to slow down. Wait a few minutes, then search again.")
    if not reply.ok:
        raise SiteProblem(f"{site} is not answering properly right now (code {reply.status_code}). Try again later.")
    try:
        return reply.json()
    except ValueError as problem:
        raise SiteProblem(f"{site} sent something the app can't read. Try again later.") from problem


def web_text(page: str) -> str:
    """The text of a piece of a web page, with one line for each paragraph and bullet."""
    page = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", page)
    page = re.sub(r"(?i)<br\s*/?>|</?(p|div|li|ul|ol|h[1-6]|tr|table|section)\b[^>]*>", "\n", page)
    page = html.unescape(re.sub(r"<[^>]+>", "", page))
    lines = [" ".join(line.split()) for line in page.splitlines()]
    return "\n".join(line for line in lines if line)


def _day(written: str) -> date | None:
    try:
        return datetime.fromisoformat(written).date()
    except (TypeError, ValueError):
        return None


# --- Hiring Cafe -----------------------------------------------------------------------

def _ask_hiring_cafe(tool: str, **details) -> str:
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": details}}
    reply = _get(HIRING_CAFE, "POST", json=message, headers={"Accept": "application/json, text/event-stream"})
    result = reply.get("result") or {}
    text = "\n".join(part.get("text", "") for part in result.get("content", []))
    if result.get("isError") or not text:
        raise SiteProblem(f"Hiring Cafe: {text or 'no answer. Try again later.'}")
    return text


def _hiring_cafe_listing(block: str) -> Listing | None:
    """Read one job from Hiring Cafe's answer: a title with a link, the company, then a line for each detail."""
    top = re.search(r"\[(.+)\]\((https://hiringcafe\.com/job/\S+)\)\s*\n\*\*(.+?)\*\*", block)
    details = dict(re.findall(r"^- \*\*(.+?):\*\* (.+)$", block, re.MULTILINE))
    if not top or "Job ID" not in details:
        return None
    after = block.split(f"**Job ID:** {details['Job ID']}", 1)[1]
    return Listing(site="hiringcafe", job_id=details["Job ID"], title=html.unescape(top[1]), link=top[2],
                   company=html.unescape(top[3]), location=html.unescape(details.get("Location", "")),
                   posted=_day(details.get("Posted", "")), pay=html.unescape(details.get("Compensation", "")),
                   summary=html.unescape(after.strip().removesuffix("---").strip()))


def search_hiring_cafe(words: str, place: str = "", days: int | None = None, max_years: int | None = None,
                       companies: list[str] | None = None) -> list[Listing]:
    """Up to 25 jobs, one per company. place has to be written as "Pune, Maharashtra, India"."""
    asked = {"search": words, "location": place, "posted_within_days": days, "max_years_experience": max_years,
             "company_names": companies, "limit": 25}
    asked = {name: value for name, value in asked.items() if value not in ("", None)}
    text = _ask_hiring_cafe("search_jobs", **asked)
    if text.startswith("Could not find a place"):
        raise SiteProblem(f"Hiring Cafe doesn't know the place {place}.")
    found = [listing for block in text.split("\n### ")[1:] if (listing := _hiring_cafe_listing(block))]
    if companies:
        # Hiring Cafe also gives companies with a similar name, so only those that start with yours are kept.
        wanted = tuple(f"{plain_words(name)} " for name in companies)
        found = [job for job in found if f"{plain_words(job.company)} ".startswith(wanted)]
    return found


def plain_words(text: str) -> str:
    """"Booking.com B.V." becomes "booking com b v"."""
    return " ".join(re.findall(r"\w+", text.lower()))


def _hiring_cafe_job(job_id: str) -> Listing:
    answer = _ask_hiring_cafe("get_job_details", job_id=job_id)
    listing = _hiring_cafe_listing(answer)
    if listing is None or "## Full description" not in answer:
        raise SiteProblem("Hiring Cafe sent something the app can't read.")
    # Only the employer's own words are kept. The summary above them was written by Hiring Cafe.
    listing.text = web_text(answer.split("## Full description", 1)[1])
    return listing


# --- Companies' own job lists ----------------------------------------------------------

def _greenhouse_listing(board: str, job: dict) -> Listing:
    return Listing(site="greenhouse", board=board, job_id=str(job["id"]), title=job["title"].strip(),
                   company=job.get("company_name") or board, link=job["absolute_url"],
                   location=(job.get("location") or {}).get("name") or "", posted=_day(job.get("first_published")),
                   # Greenhouse packs the page twice, so it is unpacked once here and once in web_text.
                   text=web_text(html.unescape(job.get("content") or "")))


def _lever_listing(board: str, job: dict) -> Listing:
    details = job.get("categories") or {}
    places = details.get("allLocations") or [details.get("location") or ""]
    parts = [job.get("descriptionPlain") or ""]
    parts += [f"{part.get('text', '')}\n{web_text(part.get('content', ''))}" for part in job.get("lists") or []]
    parts.append(job.get("additionalPlain") or "")
    posted = job.get("createdAt")
    return Listing(site="lever", board=board, job_id=job["id"], title=job["text"].strip(), company=board,
                   link=job["hostedUrl"], location="; ".join(places),
                   posted=datetime.fromtimestamp(posted / 1000).date() if posted else None, text="\n".join(parts))


def _ashby_listing(board: str, job: dict) -> Listing:
    places = [job.get("location") or "", *(p.get("location") or "" for p in job.get("secondaryLocations") or [])]
    return Listing(site="ashby", board=board, job_id=job["id"], title=job["title"].strip(), company=board,
                   link=job["jobUrl"], location="; ".join(p for p in places if p), posted=_day(job.get("publishedAt")),
                   text=job.get("descriptionPlain") or "",
                   pay=(job.get("compensation") or {}).get("compensationTierSummary") or "")


def company_jobs(board: str, name: str = "") -> list[Listing]:
    """Every open job of one company. board is the site and the company's name there, such as "lever/paytm"."""
    site, company = board.split("/")
    if site == "greenhouse":
        jobs = _get(f"https://boards-api.greenhouse.io/v1/boards/{company}/jobs").get("jobs", [])
        found = [_greenhouse_listing(company, job) for job in jobs]
    elif site == "lever":
        found = [_lever_listing(company, job) for job in _get(f"https://api.lever.co/v0/postings/{company}?mode=json")]
    elif site == "ashby":
        jobs = _get(f"https://api.ashbyhq.com/posting-api/job-board/{company}?includeCompensation=true").get("jobs", [])
        found = [_ashby_listing(company, job) for job in jobs if job.get("isListed", True)]
    else:
        raise ValueError(f"Unknown site: {site}")
    for listing in found:
        listing.company = name or listing.company
    return found


# --- One job, from its link ------------------------------------------------------------

NAME = r"[A-Za-z0-9_.%-]+"
JOB_LINKS = {
    "hiringcafe": re.compile(rf"^(?:www\.)?(?:hiringcafe\.com|hiring\.cafe)/job/()(?:{NAME}-)?([a-z0-9]{{10,}})$"),
    "greenhouse": re.compile(rf"^(?:job-)?boards\.greenhouse\.io/({NAME})/jobs/(\d+)$"),
    "lever": re.compile(rf"^jobs\.lever\.co/({NAME})/([0-9a-f-]{{36}})(?:/apply)?$"),
    "ashby": re.compile(rf"^jobs\.ashbyhq\.com/({NAME})/([0-9a-f-]{{36}})(?:/application)?$"),
}
BOARD_LINKS = {
    "greenhouse": re.compile(rf"^(?:job-)?boards\.greenhouse\.io/({NAME})(?:/|$)"),
    "lever": re.compile(rf"^jobs\.lever\.co/({NAME})(?:/|$)"),
    "ashby": re.compile(rf"^jobs\.ashbyhq\.com/({NAME})(?:/|$)"),
}


def _address(link: str) -> str:
    """The link without https:// and without anything after a question mark."""
    parts = urlsplit(link.strip())
    return parts.netloc.lower() + parts.path.rstrip("/")


def board_from_link(link: str) -> str:
    """The company list a careers link belongs to, such as "greenhouse/stripe", or "" if it is on another site."""
    for site, pattern in BOARD_LINKS.items():
        if found := pattern.match(_address(link)):
            company = found[1]
            if company == "embed":      # a Greenhouse list shown inside the company's own website
                company = parse_qs(urlsplit(link).query).get("for", [""])[0]
            return f"{site}/{company}" if re.fullmatch(NAME, company) else ""
    return ""


def read_link(link: str) -> Listing:
    """The full job post behind a link, from one of the sites above."""
    for site, pattern in JOB_LINKS.items():
        if found := pattern.match(_address(link)):
            return read_job(site, *found.groups())
    host = urlsplit(link.strip()).netloc.removeprefix("www.") or "That"
    raise SiteProblem(f"{host} is not a site the app can read. Open the job, copy its text and paste it.")


def read_job(site: str, board: str, job_id: str) -> Listing:
    """One job with its full text. board is only used by the sites where each company has its own list."""
    if site == "hiringcafe":
        listing = _hiring_cafe_job(job_id)
    elif site == "greenhouse":
        listing = _greenhouse_listing(board, _get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{job_id}"))
    elif site == "lever":
        listing = _lever_listing(board, _get(f"https://api.lever.co/v0/postings/{board}/{job_id}?mode=json"))
    else:
        # Ashby has no address for a single job, so it is picked from the company's list.
        listing = next((job for job in company_jobs(f"ashby/{board}") if job.job_id == job_id), None)
        if listing is None:
            raise SiteProblem("That job is no longer on the company's list.")
    if not listing.text.strip():
        raise SiteProblem("The site gave no text for this job. Open it and paste the text instead.")
    return listing
