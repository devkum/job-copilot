"""Following companies: by name, by link, one or many. The sites' answers are made up."""

import pytest

from jobs import companies, finder
from jobs.finder import Search
from tests.test_finder import cafe, cafe_job, greenhouse_job, lever_job, web    # noqa: F401 (web is a fixture)


def ways(line):
    found, = companies.look_up(line)
    return [(way.board, way.name) for way in found.ways]


def test_a_link_to_a_job_list(web):    # noqa: F811
    web["lever"] = [lever_job()]
    found, = companies.look_up("https://jobs.lever.co/sample-foods/")
    way, = found.ways
    assert (way.board, way.name, way.jobs, way.example) == ("lever/sample-foods", "Sample Foods", 1, "Data Analyst in Pune")
    companies.follow([way])
    assert companies.followed() == {"lever/sample-foods": "Sample Foods"}
    assert companies.look_up("jobs.lever.co/sample-foods")[0].problem == "You already follow Sample Foods."
    companies.unfollow(["lever/sample-foods"])
    assert companies.followed() == {}
    assert "nothing at that address" in companies.look_up("https://jobs.ashbyhq.com/gone")[0].problem


def test_a_name_is_tried_on_the_job_sites_and_can_always_be_followed_through_hiring_cafe(web):    # noqa: F811
    web["greenhouse.io/v1/boards/samplepay/"] = {"jobs": [greenhouse_job()]}
    assert ways("Sample Pay") == [("greenhouse/samplepay", "Sample Pay"), ("hiringcafe/Sample Pay", "Sample Pay")]
    assert ways("Nowhere Ltd") == [("hiringcafe/Nowhere Ltd", "Nowhere Ltd")]


@pytest.mark.parametrize("line, name, link", [
    ("Example Rides https://rides.example/careers", "Example Rides", "https://rides.example/careers"),
    ("Example Rides\tEstonia\thttps://rides.example/careers", "Example Rides", "https://rides.example/careers"),
    ("https://careers.sample.com", "Sample", "https://careers.sample.com"),
    ("https://jobs.sample.co.uk/en", "Sample", "https://jobs.sample.co.uk/en"),
    ("https://apply.workable.com/sample-bank/", "Sample Bank", "https://apply.workable.com/sample-bank/"),
])
def test_other_careers_pages_are_followed_through_hiring_cafe(web, line, name, link):    # noqa: F811
    assert ways(line) == [(f"hiringcafe/{name}", name)]
    companies.follow(companies.look_up(line)[0].ways)
    assert companies.followed_with_links() == [
        {"board": f"hiringcafe/{name}", "name": name, "site_name": "Hiring Cafe", "link": link}]


def test_a_search_asks_hiring_cafe_about_the_companies_you_follow(web):    # noqa: F811
    def answer(params):
        if "company_names" not in params["arguments"]:
            return "No jobs matched that search."
        assert params["arguments"]["company_names"] == ["Example Rides"]
        other = cafe_job(company="Other Rides", link="https://hiringcafe.com/job/x-bcdefghij1234567")
        return cafe(cafe_job(company="Example Rides OU"), other)(params)

    web["hiringcafe"] = answer
    companies.follow([companies.Way("hiringcafe/Example Rides", "Example Rides", "Hiring Cafe")])
    assert [job.company for job in finder.search_jobs(Search(["Data analyst"], ["Pune"])).listings] == ["Example Rides OU"]


def test_what_cannot_be_followed(web):    # noqa: F811
    for board, name in (("hiringcafe/A", "B"), ("lever/../x", "X"), ("other/x", "X"), ("hiringcafe/", "")):
        with pytest.raises(ValueError):
            companies.follow([companies.Way(board, name, "")])
    for text in (" ", "\n".join(str(number) for number in range(101))):
        with pytest.raises(ValueError):
            companies.look_up(text)
