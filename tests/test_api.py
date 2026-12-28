"""The server between the screens and the Python code: the right data comes out, and only this app may use it."""

import time

import pytest
from fastapi.testclient import TestClient

from api import tasks
from api.server import app
from career import store
from jobs import job_reader, job_store, matching
from tests.conftest import PretendClaude
from tests.test_finder import CAFE_LINK, cafe, cafe_job, web    # noqa: F401 (web is a fixture)
from tests.test_jobs import POST, reading
from tests.test_matching import add_fact, label, make_job, match


@pytest.fixture
def screen():
    """Asks the server for things the way the screens do."""
    tasks._tasks.clear()
    with TestClient(app, base_url="http://localhost") as client:
        yield client


def finished(screen, reply):
    """Wait for a task, as the screens do."""
    assert reply.status_code == 200, reply.text
    return wait_for(screen, reply.json()["kind"])


def wait_for(screen, kind):
    for _ in range(200):
        task = screen.get(f"/api/tasks/{kind}").json()
        if not task["running"]:
            return task
        time.sleep(0.02)
    raise AssertionError("The task never finished.")


def matched_job():
    add_fact("Built SQL reports.", ["SQL"])
    job_id = make_job(("SQL", "must", ["SQL"]), ("Python", "nice", ["Python"]))
    match(job_id, label("R1", "strong", "F-001"), label("R2", "gap"))
    return job_id


# --- Who may use it ------------------------------------------------------------------------------

def test_other_websites_can_not_use_the_app(screen):
    fact = {"wording": "Planted by another website."}
    assert screen.post("/api/facts", json=fact, headers={"Origin": "https://evil.example"}).status_code == 403
    assert screen.post("/api/facts", json=fact, headers={"Origin": "null"}).status_code == 403
    assert screen.get("/api/career", headers={"Host": "evil.example"}).status_code == 403
    assert store.list_facts() == []
    assert screen.post("/api/facts", json=fact, headers={"Origin": "http://localhost"}).status_code == 200


# --- What the screens get --------------------------------------------------------------------------

def test_every_screen_opens_with_an_empty_database(screen):
    for address in ("menu", "today", "tasks", "answers", "costs", "career", "resume", "find", "jobs", "apply-kit"):
        assert screen.get(f"/api/{address}").status_code == 200, address
    assert screen.get("/api/backup").content[:2] == b"PK"      # how every zip file starts


def test_a_job_from_match_to_application(screen):
    job_id = matched_job()
    row, = screen.get("/api/jobs").json()["jobs"]
    assert (row["fit"], row["levels"]) == (75, [["must", "strong"], ["nice", "gap"]])
    job = screen.get(f"/api/jobs/{job_id}").json()
    assert job["fit"]["percent"] == 75 and job["to_match"] == 0
    assert job["requirements"][0]["evidence"] == ["F-001  Built SQL reports."]

    refused = screen.post(f"/api/jobs/{job_id}/stage", json={"stage": "interview"})
    assert refused.status_code == 400 and refused.json() == {"problem": "Record that you applied first."}

    screen.post(f"/api/jobs/{job_id}/applied", data={"applied_on": "2026-01-05"}, files={"file": ("cv é.txt", b"my resume")})
    store.set_fact_status([1], "removed")
    job = screen.get(f"/api/jobs/{job_id}").json()
    assert job["applied_on"] == "2026-01-05" and job["applied_fit"] == job["fit"]["percent"] == 75
    assert job["requirements"][0]["evidence"] == ["F-001  Built SQL reports."]
    assert screen.get("/api/jobs").json()["jobs"][0]["levels"] == row["levels"]
    assert screen.get(f"/api/jobs/{job_id}/sent-resume").content == b"my resume"

    screen.post(f"/api/jobs/{job_id}/not-applied")
    assert screen.get(f"/api/jobs/{job_id}").json()["stage"] == "saved"
    screen.post(f"/api/jobs/{job_id}/remove")
    assert screen.get(f"/api/jobs/{job_id}").status_code == 400
    assert screen.get("/api/jobs").json()["removed"][0]["id"] == job_id


def test_problems_come_back_as_one_readable_sentence(screen):
    assert "Write the fact first" in screen.post("/api/facts", json={"wording": " "}).json()["problem"]
    assert "wording" in screen.post("/api/facts", json={}).json()["problem"]
    assert "more than zero" in screen.post("/api/limit", json={"dollars": 0}).json()["problem"]


def test_facts_can_be_added_edited_and_approved(screen):
    fact = {"wording": "Built a report in SQL.", "skills": ["SQL"], "category": "project"}
    assert screen.post("/api/facts", json=fact).json() == {"code": "F-001"}
    screen.post("/api/facts/1", json=fact | {"wording": "Built two reports in SQL."})
    screen.post("/api/facts/status", json={"ids": [1], "status": "draft"})
    shown, = screen.get("/api/career").json()["facts"]
    assert (shown["wording"], shown["status"], shown["skills"]) == ("Built two reports in SQL.", "draft", ["SQL"])
    assert shown["original_wording"] == "Built a report in SQL."


# --- Tasks -----------------------------------------------------------------------------------------

def test_a_task_keeps_its_result_until_it_is_dropped(screen):
    tasks.start("sum", "Adding", lambda _task: 2 + 2)
    assert wait_for(screen, "sum")["result"] == 4 and screen.get("/api/tasks").json()["sum"]["result"] == 4
    screen.post("/api/tasks/sum/forget")
    assert screen.get("/api/tasks").json() == {}


def test_the_same_task_can_not_run_twice_at_once(screen):
    wait = [True]

    def slow(_task):
        while wait[0]:
            time.sleep(0.01)
    tasks.start("match", "Matching", slow)
    try:
        reply = screen.post("/api/jobs/match", json={"ids": []})
        assert reply.status_code == 400 and "still running" in reply.json()["problem"]
    finally:
        wait[0] = False


def test_a_failed_task_says_why(screen, monkeypatch):
    task = finished(screen, screen.post("/api/jobs/read", json={"text": "Too short"}))
    assert "too short" in task["problem"] and task["result"] is None

    job_id = make_job(("SQL", "must", ["SQL"]))

    def broken(*_args, **_options):
        raise KeyError("a mistake in the code")
    monkeypatch.setattr(matching, "match_job", broken)
    task = finished(screen, screen.post(f"/api/jobs/{job_id}/match", json={}))
    assert task["problem"].startswith("Something went wrong") and "KeyError" not in task["problem"]


def test_from_a_search_to_the_tracker(screen, web, monkeypatch):    # noqa: F811
    """Search, tick, save. Then the same job is marked as saved."""
    detail = "# " + cafe_job() + "\n## Full description\n" + POST
    web["hiringcafe"] = lambda params: detail if params["name"] == "get_job_details" else cafe(cafe_job())(params)
    real_add = job_reader.add_job
    monkeypatch.setattr(job_reader, "add_job", lambda text, link, client=None: real_add(
        text, link, client=PretendClaude(reading())))

    wanted = {"titles": ["Data analyst"], "cities": ["Pune"], "days": 30, "max_years": 5}
    found = finished(screen, screen.post("/api/find/search", json=wanted))["result"]
    listing, = found["listings"]
    assert listing["same_link"] not in screen.get("/api/find").json()["saved_links"]

    saved = finished(screen, screen.post("/api/find/save", json={"listings": [listing]}))["result"]
    assert saved == {"saved": 1, "left": []}
    job, = job_store.list_jobs()
    assert job.title == "Data Analyst" and job.url.startswith(CAFE_LINK) and "Strong SQL is required." in job.text
    assert listing["same_link"] in screen.get("/api/find").json()["saved_links"]


def test_removing_a_result_and_bringing_it_back(screen, web):    # noqa: F811
    web["hiringcafe"] = cafe(cafe_job().replace("SQL &amp; Excel.", "SQL. We cannot sponsor visas."))
    wanted = {"titles": ["Data analyst"], "cities": ["Pune"], "days": 30, "max_years": 5}
    listing, = finished(screen, screen.post("/api/find/search", json=wanted))["result"]["listings"]
    assert listing["visa"] == {"says": "no", "sentence": "We cannot sponsor visas."}

    assert screen.post("/api/find/remove", json={"listings": [listing], "reason": "Bored"}).status_code == 400
    screen.post("/api/find/remove", json={"listings": [listing], "reason": "No visa sponsorship"})
    removed, = screen.get("/api/find").json()["removed"]
    assert removed["same_link"] == listing["same_link"] and removed["reason"] == "No visa sponsorship"
    assert finished(screen, screen.post("/api/find/search", json=wanted))["result"]["listings"] == []

    screen.post("/api/find/bring-back", json={"ids": [removed["id"]]})
    assert screen.get("/api/find").json()["removed"] == []
