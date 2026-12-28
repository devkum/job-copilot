"""Finding jobs on other sites. The sites' answers here are made up, so no test uses the internet."""

import html
from datetime import date, timedelta

import pytest
import requests

import config
from jobs import finder, sources
from jobs.finder import Search
from jobs.sources import SiteProblem

TODAY = date.today()
ID = "0a1b2c3d-0000-4000-8000-00000000000"      # a job ID on Lever and Ashby, once a digit is added
CAFE_LINK = "https://hiringcafe.com/job/data-analyst-example-mart-abcdefghij123456"
PLACES = ["Bengaluru", "Pune"]


def cafe_job(title="Data Analyst", company="Example Mart", place="Pune, Maharashtra, India", link=CAFE_LINK, days_ago=1):
    return (f"[{title}]({link}?utm_source=x)\n**{company}**\n- **Location:** {place}\n"
            f"- **Posted:** {TODAY - timedelta(days=days_ago)}\n- **Job ID:** {link.rsplit('-', 1)[1]}\n\n"
            "SQL &amp; Excel.\n\n---\n")


def greenhouse_job(number=1, title="Product Analyst", place="Bangalore, India", days_ago=2):
    return {"id": number, "title": title, "company_name": "Sample Pay", "location": {"name": place},
            "absolute_url": f"https://samplepay.example/careers?gh_jid={number}",
            "first_published": f"{TODAY - timedelta(days=days_ago)}T10:00:00-05:00",
            "content": html.escape("<div><p>Know SQL &amp; Python.</p><ul><li>Build <b>dashboards</b></li></ul></div>")}


def lever_job(number=1, title="Data Analyst", place="Pune"):
    return {"id": f"{ID}{number}", "text": title, "categories": {"location": place, "allLocations": [place]},
            "createdAt": 1000 * int((TODAY - date(1970, 1, 1)).days * 86400), "descriptionPlain": "About the role",
            "lists": [{"text": "You need", "content": "<li>SQL</li><li>Excel</li>"}], "additionalPlain": "Benefits",
            "hostedUrl": f"https://jobs.lever.co/sample/{ID}{number}"}


@pytest.fixture
def web(monkeypatch):
    """A pretend internet: {part of an address: answer}. An answer can be data, or a number for an error code."""
    answers, asked = {}, []

    def request(method, url, timeout, json=None, headers=None):
        asked.append((url, json))
        found = next((answer for part, answer in answers.items() if part in url), 404)
        reply = requests.Response()
        reply.status_code = found if isinstance(found, int) else 200
        if callable(found):
            text = found(json["params"])
            found = {"result": {"content": [{"type": "text", "text": text}]}}
        reply.json = lambda: found
        return reply

    monkeypatch.setattr(requests, "request", request)
    monkeypatch.setattr(config, "COMPANIES", {})
    answers["asked"] = asked
    return answers


def cafe(*jobs):
    return lambda params: "## results\n\n### " + "\n### ".join(jobs) if jobs else "No jobs matched that search."


def test_a_search_covers_every_title_city_and_company(web, monkeypatch):
    monkeypatch.setattr(config, "COMPANIES", {"greenhouse/samplepay": "Sample Pay", "lever/sample": "Sample Co"})
    web |= {"hiringcafe": cafe(cafe_job()), "greenhouse": {"jobs": [greenhouse_job()]}, "lever": [lever_job()]}
    results = finder.search_jobs(Search(["Data analyst", "Product analyst"], PLACES))
    assert {(j.title, j.company) for j in results.listings} == {
        ("Data Analyst", "Example Mart"), ("Product Analyst", "Sample Pay"), ("Data Analyst", "Sample Co")}
    searches = [body["params"]["arguments"] for url, body in web["asked"] if body]
    assert len(searches) == 4 and searches[0]["location"].endswith("Karnataka, India")
    assert results.problems == [] and finder.last_search().cities == PLACES


def test_jobs_that_do_not_fit_are_left_out(web, monkeypatch):
    monkeypatch.setattr(config, "COMPANIES", {"greenhouse/samplepay": "Sample Pay"})
    web["hiringcafe"] = cafe(cafe_job(title="Product Owner"))
    web["greenhouse"] = {"jobs": [
        greenhouse_job(1), greenhouse_job(2, title="Engineer"), greenhouse_job(3, place="Dublin, Ireland"),
        greenhouse_job(4, place="Mumbai, India"), greenhouse_job(5, days_ago=99),
        greenhouse_job(6, title="Senior Product Analyst", place="India")]}
    results = finder.search_jobs(Search(["Product analyst"], PLACES))
    assert [j.job_id for j in results.listings] == ["1", "6"]
    # Hiring Cafe's own idea of what is similar is kept apart, not thrown away.
    assert [j.title for j in results.similar] == ["Product Owner"]


def test_the_closest_titles_come_first(web):
    web["hiringcafe"] = cafe(*(cafe_job(title=title, company=title, link=f"{CAFE_LINK[:-1]}{n}", days_ago=n)
                               for n, title in enumerate(["Analyst, Product Control", "Product Analyst II"])))
    assert [j.title for j in finder.search_jobs(Search(["Product analyst"], ["Pune"])).listings] == [
        "Product Analyst II", "Analyst, Product Control"]


def test_the_same_job_on_two_sites_is_shown_once_with_the_companys_own_link(web, monkeypatch):
    monkeypatch.setattr(config, "COMPANIES", {"greenhouse/samplepay": "Sample Pay"})
    web["hiringcafe"] = cafe(cafe_job(title="Product Analyst", company="Sample Pay, Inc."))
    web["greenhouse"] = {"jobs": [greenhouse_job()]}
    listings = finder.search_jobs(Search(["Product analyst"], PLACES)).listings
    assert [j.site for j in listings] == ["greenhouse"]


@pytest.mark.parametrize("answer, message", [(500, "code 500"), (429, "slow down"), ({"jobs": [{"id": 1}]}, "can't read")])
def test_one_broken_site_does_not_stop_the_others(web, monkeypatch, answer, message):
    monkeypatch.setattr(config, "COMPANIES", {"greenhouse/samplepay": "Sample Pay"})
    web |= {"hiringcafe": cafe(cafe_job()), "greenhouse": answer}
    results = finder.search_jobs(Search(["Data analyst"], ["Pune"]))
    assert len(results.listings) == 1 and message in results.problems[0]


def test_too_many_searches_or_none_are_refused_before_asking(web):
    for search in (Search([str(n) for n in range(20)], PLACES), Search([" "], PLACES), Search(["Analyst"], [])):
        with pytest.raises(SiteProblem):
            finder.search_jobs(search)
    assert web["asked"] == []


def test_links_give_the_full_text_in_the_employers_words(web):
    detail = "# " + cafe_job() + "\n## Requirements summary\nWritten by the site\n\n## Full description\nKnow SQL well.\n\n- Excel"
    web |= {"hiringcafe": lambda params: detail, "greenhouse": greenhouse_job(), "lever": lever_job(),
            "ashby": {"jobs": [{"id": f"{ID}7", "title": "Analyst", "location": "Pune", "descriptionPlain": "Know R.",
                                "jobUrl": f"https://jobs.ashbyhq.com/sample/{ID}7"}]}}
    links = [CAFE_LINK + "?utm_source=x", "https://job-boards.greenhouse.io/samplepay/jobs/1?gh_src=abc",
             f"https://jobs.lever.co/sample/{ID}1/apply", f"https://jobs.ashbyhq.com/sample/{ID}7"]
    cafe_post, greenhouse, lever, ashby = finder.get_posts(finder.only_links("\n".join(links)))
    assert cafe_post.text.endswith("Know SQL well.\n- Excel") and "Written by the site" not in cafe_post.text
    assert greenhouse.text == "Product Analyst\nSample Pay\nBangalore, India\n\nKnow SQL & Python.\nBuild dashboards"
    assert lever.text.endswith("About the role\nYou need\nSQL\nExcel\nBenefits")
    assert ashby.text.endswith("Know R.")


@pytest.mark.parametrize("link", [
    "https://www.linkedin.com/jobs/view/1", "https://x.com/a/status/1", "https://example.com/job/1",
    "https://jobs.lever.co.example.com/sample/" + ID + "1", "https://evil.example/jobs.lever.co/sample/" + ID + "1"])
def test_other_sites_are_never_opened(web, link):
    post, = finder.get_posts([link])
    assert post.to_paste and not post.text and "paste it" in post.problem and web["asked"] == []


def test_a_job_that_is_gone_says_so(web):
    post, = finder.get_posts([f"https://jobs.lever.co/sample/{ID}1"])
    assert "taken down" in post.problem and post.to_paste


def test_links_to_a_companys_job_list():
    assert sources.board_from_link("https://boards.greenhouse.io/embed/job_board?for=samplepay") == "greenhouse/samplepay"
    assert sources.board_from_link("https://jobs.lever.co/") == sources.board_from_link("https://example.com/careers") == ""


def test_places_you_typed_yourself(web, monkeypatch):
    monkeypatch.setattr(config, "COMPANIES", {"greenhouse/samplepay": "Sample Pay"})
    web["hiringcafe"] = cafe(cafe_job())
    web["greenhouse"] = {"jobs": [
        greenhouse_job(1, place="Berlin, Germany"), greenhouse_job(2, title="Senior Product Analyst", place="Germany"),
        greenhouse_job(3, title="Product Analyst II", place="Munich, Germany")]}
    results = finder.search_jobs(Search(["Product analyst", "Data analyst"], ["  Berlin,  Germany"]))
    assert {j.job_id for j in results.listings if j.site == "greenhouse"} == {"1", "2"}
    # Hiring Cafe is asked for the place as you typed it, and its answer is trusted.
    assert web["asked"][0][1]["params"]["arguments"]["location"] == "Berlin, Germany"
    assert any(j.site == "hiringcafe" for j in results.listings)
    assert finder.last_search().cities == ["Berlin, Germany"]
    assert finder.place_fits("Remote - Europe", ["Remote"]) and not finder.place_fits("Pune, India", ["Remote"])
    assert finder.place_fits("Pune, India", ["Pune", "Singapore"]) and not finder.place_fits("Oslo", ["Pune", "Singapore"])


def test_removed_jobs_stay_out_of_later_searches(web, monkeypatch):
    """Not even as the copy on another site, or posted again with a new link."""
    monkeypatch.setattr(config, "COMPANIES", {"greenhouse/samplepay": "Sample Pay"})
    web["hiringcafe"] = cafe(cafe_job(title="Product Analyst", company="Sample Pay"))
    web["greenhouse"] = {"jobs": [greenhouse_job()]}
    search = Search(["Product analyst"], PLACES)

    ids = finder.remove_listings(finder.search_jobs(search).listings, "Low pay")
    assert finder.search_jobs(search).listings == []
    web["greenhouse"] = {"jobs": []}
    assert finder.search_jobs(search).listings == []
    web["greenhouse"] = {"jobs": [greenhouse_job(number=2)]}
    assert finder.search_jobs(search).listings == []

    # The same title in another city is a different job.
    web["greenhouse"] = {"jobs": [greenhouse_job(number=3, place="Pune, India")]}
    assert [job.location for job in finder.search_jobs(search).listings] == ["Pune, India"]
    finder.bring_back(ids)
    assert finder.removed_listings() == [] and len(finder.search_jobs(search).listings) == 1


def test_pay_is_shown_when_the_site_gives_it(web):
    web["hiringcafe"] = cafe(cafe_job().replace("- **Posted", "- **Compensation:** ₹20,00,000/yr\n- **Posted"))
    assert finder.search_jobs(Search(["Data analyst"], ["Pune"])).listings[0].pay == "₹20,00,000/yr"
