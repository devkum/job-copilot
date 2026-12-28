"""The one place that calls Claude: privacy, budget, bad replies."""

import pytest
from sqlalchemy import select

import config
from ai.client import AIError, ask, hide_contact_details, spent_today
from ai.shapes import BetterWording
from db.database import session_scope
from db.models import AIUsage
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


def test_every_call_is_costed_and_the_daily_limit_stops_the_next_one(monkeypatch):
    ask("improve_wording", "x", BetterWording, client=PretendClaude(GOOD))
    assert spent_today() == pytest.approx(0.007)     # 1000 x $2 + 500 x $10, per million
    monkeypatch.setattr(config, "DAILY_BUDGET_USD", 0.005)
    claude = PretendClaude(GOOD)
    with pytest.raises(AIError, match="limit"):
        ask("improve_wording", "x", BetterWording, client=claude)
    assert claude.requests == []


def test_failed_replies_are_costed_too():
    with pytest.raises(AIError):
        ask("improve_wording", "x", BetterWording, client=PretendClaude("no", "still no"))
    with session_scope() as session:
        assert [row.outcome for row in session.scalars(select(AIUsage))] == ["bad format", "bad format"]
