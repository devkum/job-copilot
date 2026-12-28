"""The one place that calls Claude: privacy, budget, bad replies."""

from datetime import datetime

import pytest
from sqlalchemy import select

import config
from ai.client import AIError, ask, costs_since, estimate_cost, hide_contact_details, spent_today
from ai.shapes import BetterWording
from db.database import session_scope
from db.models import AIUsage
from db.settings import choose_model, current_model, daily_limit, set_daily_limit
from tests.conftest import PretendClaude

GOOD = BetterWording(wording="Built a report.")


@pytest.mark.parametrize("text", ["+91-9876543210", "98765 43210", "(020) 1234 56789"])
def test_phone_numbers_are_hidden(text):
    assert hide_contact_details(f"Call {text} now") == "Call [phone removed] now"


@pytest.mark.parametrize("text", ["07/2025 - 05/2026", "2016 - 2018 2022", "$1,000,000,000 by 2030", "2011 - 2016"])
def test_dates_and_amounts_are_not_mistaken_for_phone_numbers(text):
    assert hide_contact_details(text) == text


def test_contact_details_never_reach_claude():
    claude = PretendClaude(GOOD)
    ask("improve_wording", "asha@example.com +91 98765 43210 built a report", BetterWording, client=claude)
    sent = str(claude.requests[0]["messages"])
    assert "asha@" not in sent and "98765" not in sent and "built a report" in sent


def test_an_unusable_reply_is_asked_for_again_then_gives_up():
    assert ask("improve_wording", "x", BetterWording, client=PretendClaude("not json", GOOD)) == GOOD
    with pytest.raises(AIError):
        ask("improve_wording", "x", BetterWording, client=PretendClaude("no", "still no"))


def test_a_cut_short_reply_is_not_used():
    with pytest.raises(AIError):
        ask("improve_wording", "x", BetterWording, client=PretendClaude(GOOD, GOOD, stop_reason="max_tokens"))


def test_every_call_is_costed_and_the_daily_limit_stops_the_next_one():
    choose_model("claude-sonnet-5-6")
    ask("improve_wording", "x", BetterWording, client=PretendClaude(GOOD))
    assert spent_today() == pytest.approx(0.007)     # 1000 x $2 + 500 x $10, per million
    set_daily_limit(0.005)
    claude = PretendClaude(GOOD)
    with pytest.raises(AIError, match="limit"):
        ask("improve_wording", "x", BetterWording, client=claude)
    assert claude.requests == []


def test_failed_replies_are_costed_too():
    with pytest.raises(AIError):
        ask("improve_wording", "x", BetterWording, client=PretendClaude("no", "still no"))
    with session_scope() as session:
        assert [row.outcome for row in session.scalars(select(AIUsage))] == ["bad format", "bad format"]


def test_haiku_is_the_default_and_the_choice_of_model_lasts():
    claude = PretendClaude(GOOD, GOOD)
    ask("improve_wording", "x", BetterWording, client=claude)
    choose_model("claude-opus-5-6")
    ask("improve_wording", "x", BetterWording, client=claude)
    assert [r["model"] for r in claude.requests] == ["claude-haiku-5-5", "claude-opus-5-6"]
    # Haiku has no fallback option, and the API refuses the request if it is sent one.
    assert ["fallbacks" in r for r in claude.requests] == [False, True]
    with pytest.raises(ValueError):
        choose_model("claude-typo")
    assert current_model() == "claude-opus-5-6" and daily_limit() == config.DAILY_BUDGET_USD


def test_the_part_that_stays_the_same_goes_first_and_is_marked_for_caching():
    claude = PretendClaude(GOOD, GOOD, GOOD)
    ask("improve_wording", "this job", BetterWording, client=claude, shared="my facts, me@example.com", cache=True)
    ask("improve_wording", "this job", BetterWording, client=claude, cache=True)
    ask("improve_wording", "this job", BetterWording, client=claude)
    shared, job = claude.requests[0]["messages"][0]["content"]
    assert shared == {"type": "text", "text": "my facts, [email removed]", "cache_control": {"type": "ephemeral"}}
    assert job == {"type": "text", "text": "this job"}
    # With nothing shared, the instructions are the part that repeats.
    assert ["cache_control" in r["system"][0] for r in claude.requests] == [False, True, False]


def test_cached_text_is_costed_at_its_own_price():
    claude = PretendClaude(GOOD)
    claude.usage = dict(input_tokens=1000, output_tokens=0, cache_read_input_tokens=10_000,
                        cache_creation_input_tokens=2000)
    ask("improve_wording", "x", BetterWording, client=claude, job_id=7)
    # 1000 at $0.10, 10,000 at $0.01 and 2000 at $0.125, per million
    assert spent_today() == pytest.approx(0.00045)
    [row] = costs_since(datetime(2020, 1, 1))
    assert (row.read_tokens, row.cached_tokens) == (13_000, 10_000) and row.saved == pytest.approx(0.00085)
    with session_scope() as session:
        assert session.scalar(select(AIUsage.job_id)) == 7


def test_an_estimate_uses_the_chosen_model():
    cheap = estimate_cost(30_000, 1000)
    choose_model("claude-sonnet-5-6")
    assert estimate_cost(30_000, 1000) == pytest.approx(20 * cheap)
