"""
db/settings.py: the choices you make inside the app, which last after a restart.

config.py holds the starting values. Once you change one in the app, the saved choice is used instead.
"""

import config
from db.database import session_scope
from db.models import Setting


def _get(name: str) -> str:
    with session_scope() as session:
        saved = session.get(Setting, name)
        return saved.value if saved else ""


def _save(name: str, value: str) -> None:
    with session_scope() as session:
        session.merge(Setting(name=name, value=value))


def current_model() -> str:
    model = _get("model")
    # A model that has since been taken off the list is ignored.
    return model if model in config.PRICES else config.DEFAULT_MODEL


def choose_model(model: str) -> None:
    if model not in config.PRICES:
        raise ValueError("Pick one of the models in the list.")
    _save("model", model)


def daily_limit() -> float:
    return float(_get("daily_limit") or config.DAILY_BUDGET_USD)


def set_daily_limit(dollars: float) -> None:
    if dollars <= 0:
        raise ValueError("The daily limit must be more than zero.")
    _save("daily_limit", str(dollars))
