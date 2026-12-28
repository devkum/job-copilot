"""
ai/client.py: the ONE place that talks to Claude.

Every AI step calls ask(), so these rules hold everywhere:
  1. Email addresses and phone numbers are removed before anything is sent.
  2. No call is made once today's budget is used up.
  3. Claude must reply in an exact shape (a Pydantic class). If it doesn't, we ask once more.
  4. Every call's cost is saved, but never the text that was sent or received.
  5. Text that is the same from one call to the next goes first and is cached, so Claude rereads it cheaply.

Claude never touches the database. It only returns a proposal, and our own code decides what to save.
"""

import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import TypeVar

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select

import config
from db.database import session_scope
from db.models import AIUsage
from db.settings import current_model, daily_limit

Reply = TypeVar("Reply", bound=BaseModel)


class AIError(Exception):
    """Something went wrong with Claude. The message is written for the person using the app."""


class AIUnavailable(AIError):
    """Claude can't be used at all right now, so there is no point in trying the next job either."""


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

def cost_of(model: str, input_tokens: int, output_tokens: int, cache_read: int = 0, cache_write: int = 0) -> float:
    """input_tokens is everything Claude read. cache_read and cache_write are the parts of it that were cached."""
    # A model missing from the price list is charged at the dearest listed price, so the limit still works.
    price = config.PRICES.get(model) or max(config.PRICES.values(), key=lambda p: p["output"])
    full_price = input_tokens - cache_read - cache_write
    return (full_price * price["input"] + cache_read * price["cached"]
            + cache_write * price["input"] * config.CACHE_WRITE + output_tokens * price["output"]) / 1_000_000


def estimate_cost(characters: int, output_tokens: int) -> float:
    """A rough price for a call before it is made. A token is taken as 3 characters, which errs on the high side."""
    return cost_of(current_model(), characters // 3, output_tokens)


def spent_today() -> float:
    midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    with session_scope() as session:
        return session.scalar(select(func.sum(AIUsage.cost_usd)).where(AIUsage.created_at >= midnight)) or 0.0


def _save_usage(step: str, response, outcome: str, job_id: int | None) -> int:
    usage = response.usage
    written = getattr(usage, "cache_creation_input_tokens", None) or 0
    read = getattr(usage, "cache_read_input_tokens", None) or 0
    total = usage.input_tokens + written + read
    with session_scope() as session:
        row = AIUsage(step=step, model=response.model, input_tokens=total, output_tokens=usage.output_tokens,
                      cache_read_tokens=read, cache_write_tokens=written, outcome=outcome, job_id=job_id,
                      cost_usd=cost_of(response.model, total, usage.output_tokens, read, written))
        session.add(row)
        session.flush()
        return row.id


@dataclass
class StepCost:
    """One row of the Costs page."""
    step: str
    model: str
    calls: int
    cost: float
    read_tokens: int        # everything Claude read
    cached_tokens: int      # the part it reread at the lower price
    saved: float            # what caching saved, after paying to store the text


def costs_since(start: datetime) -> list[StepCost]:
    with session_scope() as session:
        rows = session.execute(
            select(AIUsage.step, AIUsage.model, func.count(), func.sum(AIUsage.cost_usd),
                   func.sum(AIUsage.input_tokens), func.sum(AIUsage.cache_read_tokens),
                   func.sum(AIUsage.cache_write_tokens), func.sum(AIUsage.output_tokens))
            .where(AIUsage.created_at >= start).group_by(AIUsage.step, AIUsage.model)).all()
    return [StepCost(step, model, calls, cost, read, cached,
                     saved=cost_of(model, read, out) - cost_of(model, read, out, cached, written))
            for step, model, calls, cost, read, cached, written, out in rows]


def give_to_job(usage_ids: list[int], job_id: int) -> None:
    """Put these costs on a job that was only created after Claude had replied."""
    with session_scope() as session:
        for usage_id in usage_ids:
            session.get(AIUsage, usage_id).job_id = job_id


def dollars(amount: float) -> str:
    """Small amounts need more decimals: $0.0021, but $1.25. The backslash stops Streamlit reading $ as maths."""
    return f"\\${amount:.2f}" if amount >= 0.1 or amount == 0 else f"\\${max(amount, 0.0001):.4f}"


# --- Calling Claude ------------------------------------------------------------------

def has_api_key() -> bool:
    load_dotenv(config.PROJECT_ROOT / ".env")
    return os.environ.get("ANTHROPIC_API_KEY", "").strip() not in ("", "your-key-here")


def load_prompt(name: str) -> str:
    """Prompts are plain text files in ai/prompts, so you can read and edit them like documents."""
    return (config.PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")


def ask(step: str, text: str, reply_shape: type[Reply], client=None, find_problem=None, *,
        shared: str = "", cache: bool = False, job_id: int | None = None, usage_ids: list[int] | None = None) -> Reply:
    """
    Send one request to Claude and return its reply as a reply_shape object.

    step         names the prompt file in ai/prompts, and labels the cost record
    text         the material Claude should work on
    client       tests pass a pretend one here, so they never call the real API
    find_problem an optional extra check. It gets the reply and returns what is wrong, or '' if it is fine
    shared       material that stays the same from call to call, such as your facts. It is sent before the text
    cache        ask the API to remember the instructions and shared material for 5 minutes. Worth it when more
                 calls of the same kind are likely, because rereading costs a tenth of the price or less
    job_id       the job this is for, so its cost can be shown
    usage_ids    a list that receives the ID of each cost record, for a job that has no ID yet
    """
    if client is None:
        if not has_api_key():
            raise AIUnavailable("No Claude API key found. Copy .env.example to .env and put your key in it.")
        client = anthropic.Anthropic()

    model = current_model()
    limit = daily_limit()
    instructions = load_prompt(step)
    shared = hide_contact_details(shared)
    material = hide_contact_details(text)
    problem = ""

    def record(outcome: str) -> None:
        usage_id = _save_usage(step, response, outcome, job_id)
        if usage_ids is not None:
            usage_ids.append(usage_id)

    for _attempt in range(config.FORMAT_RETRIES + 1):
        spent = spent_today()
        if spent >= limit:
            raise AIUnavailable(f"Today's Claude limit is used up (${spent:.2f} of ${limit:.2f}). "
                                "It resets at midnight. You can raise it on the Costs page.")
        message = material if not problem else (
            f"{material}\n\nYour previous reply could not be used: {problem}\nPlease reply again in the required format.")
        response = _send(client, model, instructions, shared, message, reply_shape, cache)

        if response.stop_reason == "refusal":
            record("refused")
            raise AIError("Claude declined this request. Nothing was saved.")
        if response.stop_reason != "end_turn":
            record(response.stop_reason or "unknown")
            problem = "it was cut short. Be more concise." if response.stop_reason == "max_tokens" else "wrong format."
            continue
        try:
            reply_text = [block.text for block in response.content if block.type == "text"][-1]
            reply = reply_shape.model_validate_json(reply_text)
        except (IndexError, ValidationError) as error:
            record("bad format")
            # List only which fields were wrong, not the content.
            problem = ("empty reply." if isinstance(error, IndexError) else
                       "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()[:5]))
            continue
        problem = find_problem(reply) if find_problem else ""
        if problem:
            record("incomplete")
            continue
        record("ok")
        return reply

    raise AIError("Claude's reply could not be used, even after asking again. Nothing was saved. Please try once more.")


def _send(client, model: str, instructions: str, shared: str, message: str, reply_shape: type[BaseModel], cache: bool):
    """Make the actual API call and turn technical errors into plain sentences."""
    # The API reads the instructions first, then the shared material, then the message. A cache mark means
    # "remember everything up to here", so it goes on the last part that will be the same next time.
    system = {"type": "text", "text": instructions}
    content = [{"type": "text", "text": shared}] if shared else []
    if cache:
        (content[0] if shared else system)["cache_control"] = {"type": "ephemeral"}
    content.append({"type": "text", "text": message})

    options = {}
    if "haiku" not in model:
        # If the model wrongly declines a harmless request, the API retries it on another model.
        # (Haiku has no such option.)
        options = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    try:
        return client.beta.messages.create(
            model=model,
            max_tokens=config.MAX_REPLY_TOKENS,
            system=[system],
            messages=[{"role": "user", "content": content}],
            output_config={
                "effort": config.EFFORT,
                "format": {"type": "json_schema", "schema": anthropic.transform_schema(reply_shape)},
            },
            **options,
        )
    except anthropic.AuthenticationError:
        raise AIUnavailable("Claude rejected the API key. Check the key in your .env file.")
    except anthropic.PermissionDeniedError:
        raise AIUnavailable("This API key is not allowed to use the chosen model. Check your Claude Console account.")
    except anthropic.RateLimitError:
        raise AIUnavailable("Too many requests right now. Wait a minute and try again.")
    except anthropic.APIConnectionError:
        raise AIUnavailable("Could not reach Claude. Check your internet connection.")
    except anthropic.APIStatusError as error:
        if "credit balance" in str(error).lower():
            raise AIUnavailable("Your Claude API credit is too low. Add credit in the Claude Console, under Billing.")
        raise AIError(f"Claude returned an error ({error.status_code}): {error.message}")
