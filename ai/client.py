"""
ai/client.py: the ONE place that talks to Claude.

Every AI step calls ask(), so these rules hold everywhere:
  1. Email addresses and phone numbers are removed before anything is sent.
  2. No call is made once today's budget is used up.
  3. Claude must reply in an exact shape (a Pydantic class). If it doesn't, we ask once more.
  4. Every call's cost is saved, but never the text that was sent or received.

Claude never touches the database. It only returns a proposal, and our own code decides what to save.
"""

import os
import re
from datetime import datetime
from typing import TypeVar

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select

import config
from db.database import session_scope
from db.models import AIUsage

Reply = TypeVar("Reply", bound=BaseModel)


class AIError(Exception):
    """Something went wrong with Claude. The message is written for the person using the app."""


# --- Privacy -------------------------------------------------------------------------

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# 10 to 15 digits, possibly with a + in front and spaces, dots, dashes or brackets between them.
PHONE = re.compile(r"(?<![\w/])\+?\(?\d(?:[ .()\-]{0,2}\d){9,14}(?![\w/])")
YEAR_RANGE = re.compile(r"^(?:(?:19|20)\d\d[ \-]*)+$")


def hide_contact_details(text: str) -> str:
    """Replace email addresses and phone numbers with a placeholder."""
    text = EMAIL.sub("[email removed]", text)
    # "2016 - 2018 2022" is ten or more digits too, but it is a run of years, not a phone number.
    return PHONE.sub(lambda m: m.group() if YEAR_RANGE.match(m.group()) else "[phone removed]", text)


# --- Cost ----------------------------------------------------------------------------

def cost_of(model: str, input_tokens: int, output_tokens: int) -> float:
    # A model missing from the price list is charged at the dearest listed price, so the limit still works.
    price = config.PRICES.get(model) or max(config.PRICES.values(), key=lambda p: p["output"])
    return (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000


def spent_today() -> float:
    midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    with session_scope() as session:
        return session.scalar(select(func.sum(AIUsage.cost_usd)).where(AIUsage.created_at >= midnight)) or 0.0


def _save_usage(step: str, response, outcome: str) -> None:
    usage = response.usage
    input_tokens = (usage.input_tokens + (getattr(usage, "cache_creation_input_tokens", None) or 0)
                    + (getattr(usage, "cache_read_input_tokens", None) or 0))
    with session_scope() as session:
        session.add(AIUsage(step=step, model=response.model, input_tokens=input_tokens,
                            output_tokens=usage.output_tokens, outcome=outcome,
                            cost_usd=cost_of(response.model, input_tokens, usage.output_tokens)))


# --- Calling Claude ------------------------------------------------------------------

def has_api_key() -> bool:
    load_dotenv(config.PROJECT_ROOT / ".env")
    return os.environ.get("ANTHROPIC_API_KEY", "").strip() not in ("", "your-key-here")


def load_prompt(name: str) -> str:
    """Prompts are plain text files in ai/prompts, so you can read and edit them like documents."""
    return (config.PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")


def ask(step: str, text: str, reply_shape: type[Reply], client=None, find_problem=None) -> Reply:
    """
    Send one request to Claude and return its reply as a reply_shape object.

    step         names the prompt file in ai/prompts, and labels the cost record
    text         the material Claude should work on
    client       tests pass a pretend one here, so they never call the real API
    find_problem an optional extra check. It gets the reply and returns what is wrong, or '' if it is fine
    """
    if client is None:
        if not has_api_key():
            raise AIError("No Claude API key found. Copy .env.example to .env and put your key in it.")
        client = anthropic.Anthropic()

    instructions = load_prompt(step)
    material = hide_contact_details(text)
    problem = ""

    for _attempt in range(config.FORMAT_RETRIES + 1):
        spent = spent_today()
        if spent >= config.DAILY_BUDGET_USD:
            raise AIError(f"Today's Claude limit is used up (${spent:.2f} of ${config.DAILY_BUDGET_USD:.2f}). "
                          "It resets at midnight. To raise it, change DAILY_BUDGET_USD in config.py.")
        message = material if not problem else (
            f"{material}\n\nYour previous reply could not be used: {problem}\nPlease reply again in the required format.")
        response = _send(client, instructions, message, reply_shape)

        if response.stop_reason == "refusal":
            _save_usage(step, response, "refused")
            raise AIError("Claude declined this request. Nothing was saved.")
        if response.stop_reason != "end_turn":
            _save_usage(step, response, response.stop_reason or "unknown")
            problem = "it was cut short. Be more concise." if response.stop_reason == "max_tokens" else "wrong format."
            continue
        try:
            reply_text = [block.text for block in response.content if block.type == "text"][-1]
            reply = reply_shape.model_validate_json(reply_text)
        except (IndexError, ValidationError) as error:
            _save_usage(step, response, "bad format")
            # List only which fields were wrong, not the content.
            problem = ("empty reply." if isinstance(error, IndexError) else
                       "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()[:5]))
            continue
        problem = find_problem(reply) if find_problem else ""
        if problem:
            _save_usage(step, response, "incomplete")
            continue
        _save_usage(step, response, "ok")
        return reply

    raise AIError("Claude's reply could not be used, even after asking again. Nothing was saved. Please try once more.")


def _send(client, instructions: str, message: str, reply_shape: type[BaseModel]):
    """Make the actual API call and turn technical errors into plain sentences."""
    options = {}
    if "haiku" not in config.MODEL:
        # If the model wrongly declines a harmless request, the API retries it on another model.
        # (Haiku has no such option.)
        options = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    try:
        return client.beta.messages.create(
            model=config.MODEL,
            max_tokens=config.MAX_REPLY_TOKENS,
            system=instructions,
            messages=[{"role": "user", "content": message}],
            output_config={
                "effort": config.EFFORT,
                "format": {"type": "json_schema", "schema": anthropic.transform_schema(reply_shape)},
            },
            **options,
        )
    except anthropic.AuthenticationError:
        raise AIError("Claude rejected the API key. Check the key in your .env file.")
    except anthropic.PermissionDeniedError:
        raise AIError("This API key is not allowed to use the chosen model. Check your Claude Console account.")
    except anthropic.RateLimitError:
        raise AIError("Too many requests right now. Wait a minute and try again.")
    except anthropic.APIConnectionError:
        raise AIError("Could not reach Claude. Check your internet connection.")
    except anthropic.APIStatusError as error:
        if "credit balance" in str(error).lower():
            raise AIError("Your Claude API credit is too low. Add credit in the Claude Console, under Billing.")
        raise AIError(f"Claude returned an error ({error.status_code}): {error.message}")
