"""Shared test helpers: a temporary database and a pretend Claude."""

import io
from types import SimpleNamespace

import docx
import pytest

import config
from db import database


@pytest.fixture(autouse=True)
def private_test_folder(tmp_path, monkeypatch):
    """Every test gets its own empty database, so tests can never touch your real data."""
    monkeypatch.setattr(config, "DATABASE_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-never-used")
    database.connect(tmp_path / "test.db")


class PretendClaude:
    """Gives back prepared replies in order and remembers what it was sent."""

    def __init__(self, *replies, stop_reason="end_turn"):
        self.replies = list(replies)
        self.stop_reason = stop_reason
        self.requests = []
        self.usage = dict(input_tokens=1000, output_tokens=500)
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **request):
        self.requests.append(request)
        reply = self.replies.pop(0)
        text = reply if isinstance(reply, str) else reply.model_dump_json()
        return SimpleNamespace(
            stop_reason=self.stop_reason, model=request["model"],
            content=[SimpleNamespace(type="text", text=text)],
            usage=SimpleNamespace(**self.usage))

    def sent(self, number: int = 0) -> str:
        """Everything one request asked Claude to work on, as one text."""
        return "\n".join(part["text"] for part in self.requests[number]["messages"][0]["content"])


# A made-up person, not anyone's real resume.
SAMPLE_LINES = [
    "Asha Example",                                                               # 1
    "asha@example.com   +91 98765 43210   linkedin.com/in/asha-example",          # 2
    "Skills",                                                                     # 3
    "Data: SQL, Python, Tableau",                                                 # 4
    "Experience",                                                                 # 5
    "Data Analyst (Acme Foods)   Pune, India 03/2022 - 04/2024",                  # 6
    "Reporting",                                                                  # 7
    "Built a sales dashboard in SQL that cut weekly reporting from 5 hours to 1.",  # 8
    "Pricing: a two-year programme",                                              # 9
    "Supported the pricing team with Python scripts.",                            # 10
    "Trained three new analysts.",                                                # 11
]


@pytest.fixture
def sample_docx() -> bytes:
    document = docx.Document()
    for line in SAMPLE_LINES:
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
